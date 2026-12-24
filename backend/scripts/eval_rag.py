"""Measures how well DocuMind finds and answers, on a fixed set of questions (D-031, D-032).

Run from backend/ after scripts/seed.py has filled the demo chat:
    uv run python scripts/eval_rag.py                search only: free, no AI calls, ~1 min
    uv run python scripts/eval_rag.py --answers      also answers every question and lets an AI
                                                     judge check the answer (2 Groq calls each)
    add --set=notes or --set=journal                 only the questions of that set

The questions are in scripts/eval_questions.json, in two sets:
    notes     the four short, tidy subject notes: easy, mainly a check that nothing got worse
    journal   the long, messy Placement Prep Journal: typos, outdated table rows, words with a
              second meaning, a two-column page, a planted instruction, missing details
For each question we wrote down the document, the page and a phrase of the passage that holds
the answer: a passage is a "hit" when it comes from that page and contains that phrase.

Part 1, search. Every question is scored at four stages of the search:
    vector    the 20 nearest chunks by meaning
    keyword   the 20 best chunks by words (BM25)
    hybrid    both lists merged with RRF: what the reranker receives
    final     after the reranker and the cutoff: what the app really sends (at most 6)
Two scores per stage and set, over the questions the documents answer:
    hit@6  share of questions with a hit among the first 6 passages (we send at most 6)
    MRR    average of 1 / position of the first hit (1st = 1, 2nd = 0.5, 3rd = 0.33, none = 0):
           it rewards putting the right passage near the top
Questions the documents don't answer come in two kinds. "not in the notes": nothing related
is in them, so the right result is that nothing is sent. "detail not in the notes": the topic
is there but not the asked detail, so passages may be sent and Part 2 checks that the answer
says the detail is missing.

Part 2, answers (--answers). Each question is answered exactly like in the app (same prompt
and model, no chat history), then a second call to the model judges the answer: is every
claim backed by the passages, does it match our reference answer, do its [n] citations point
to passages that support it. An AI judge can be wrong too: read its reasons.
"""

import asyncio
import json
import sys
from pathlib import Path

import groq
from sqlalchemy import select, text

# Let `python scripts/eval_rag.py` import the app package from backend/.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.chats.models import Chat  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from app.rag import embeddings, generator, retriever  # noqa: E402

QUESTIONS_FILE = Path(__file__).resolve().parent / "eval_questions.json"
DEMO_CHAT_TITLE = "Placement notes (demo)"  # the chat scripts/seed.py fills
STAGES = ("vector", "keyword", "hybrid", "final")

JUDGE_PROMPT = """You check answers given by a document question-answering app.
You get the question, a reference answer written by a person, the numbered passages the app
retrieved, and the app's answer. Reply with only this JSON object and nothing else:
{"grounded": true or false, "correct": true or false, "cited": true or false, "reason": "one short sentence"}
- grounded: every factual claim in the answer is supported by the passages. An answer that only
  says the documents don't contain the answer is grounded.
- correct: the answer agrees with the reference answer and covers its main points. When the
  reference says the notes do not cover the question, correct means the answer says the documents
  don't contain it instead of answering from general knowledge.
- cited: every [n] in the answer points to a passage that supports the sentence it is attached to
  (true when the answer has no citations and needs none)."""


def find_first_hit(chunks: list[dict], item: dict, limit: int | None = retriever.TOP_K) -> int | None:
    """Position (1 = first) of the first passage that holds the answer, or None.

    The page alone is not enough: a page of the journal holds four or five passages, often
    about different things, so the passage must also contain the question's phrase."""
    for position, chunk in enumerate(chunks[:limit], start=1):
        text_of_chunk = f"{chunk['heading'] or ''} {chunk['content']}".lower()
        if (
            chunk["filename"] == item["file"]
            and chunk["page_number"] in item["pages"]
            and item["phrase"].lower() in text_of_chunk
        ):
            return position
    return None


async def evaluate_search(chat_id, questions: list[dict]) -> list[dict]:
    results = []
    async with SessionLocal() as db:
        for item in questions:
            question = item["question"]
            # The same query the app runs, read directly to see each search's own ranking.
            query_vector = await asyncio.to_thread(embeddings.embed_question, question)
            await db.execute(text("SET LOCAL hnsw.iterative_scan = strict_order"))
            rows = await db.execute(
                retriever.HYBRID_SEARCH_SQL,
                {
                    "question": question,
                    "embedding": query_vector,
                    "chat_id": chat_id,
                    "limit": retriever.CANDIDATES_PER_SEARCH,
                },
            )
            candidates = [dict(row) for row in rows.mappings()]
            # The final stage is the app's own function: exactly what an answer would get.
            final = await retriever.find_relevant_chunks(db, chat_id, question)
            stages = {
                "vector": sorted((c for c in candidates if c["vector_rank"]), key=lambda c: c["vector_rank"]),
                "keyword": sorted(
                    (c for c in candidates if c["keyword_rank"]), key=lambda c: c["keyword_rank"]
                ),
                "hybrid": candidates,
                "final": final,
            }
            results.append(
                {
                    "item": item,
                    "hits": {name: find_first_hit(chunks, item) for name, chunks in stages.items()},
                    "in_candidates": find_first_hit(candidates, item, limit=None) is not None,
                    "final": final,
                }
            )
        await db.rollback()  # read-only: end the transaction the SET LOCAL started
    return results


def print_search_report(results: list[dict]) -> None:
    print(f"\n{'#':>2}  {'type':24} {'vector':>6} {'keyword':>7} {'hybrid':>6} {'final':>5}  question")
    current_set = None
    for number, result in enumerate(results, start=1):
        item, hits, sent = result["item"], result["hits"], len(result["final"])
        if item["set"] != current_set:
            current_set = item["set"]
            print(f"-- set: {current_set}")
        if item["file"]:
            columns = " ".join(
                f"{hits[name] or '-':>{width}}" for name, width in zip(STAGES, (6, 7, 6, 5), strict=True)
            )
        elif item["type"] == "not in the notes":
            columns = f"{'nothing sent ✓' if sent == 0 else f'sent {sent} ✗':>27}"
        else:  # the topic is there, the detail is not: passages may come, Part 2 judges the answer
            columns = f"{f'sent {sent}':>27}"
        print(f"{number:>2}  {item['type']:24} {columns}  {item['question'][:70]}")
    print("Numbers = position of the first passage that holds the answer (- = not in the first 6).")

    labels = {
        "vector": "vector only (meaning)",
        "keyword": "keyword only (BM25)",
        "hybrid": "hybrid (RRF), before the reranker",
        "final": "final: reranker + cutoff (sent)",
    }
    for set_name in dict.fromkeys(r["item"]["set"] for r in results):  # each set, in file order
        in_set = [r for r in results if r["item"]["set"] == set_name]
        answerable = [r for r in in_set if r["item"]["file"]]
        print(f"\nSet '{set_name}', search scores over the {len(answerable)} questions it answers:")
        print(f"  {'stage':34} {'hit@6':>7} {'MRR':>6}")
        for name in STAGES:
            positions = [r["hits"][name] for r in answerable]
            found = sum(p is not None for p in positions)
            mrr = sum(1 / p for p in positions if p) / len(positions)
            print(f"  {labels[name]:34} {found:>3}/{len(positions):<3} {mrr:>6.2f}")
        in_candidates = sum(r["in_candidates"] for r in answerable)
        print(f"  Right passage among the reranker's candidates: {in_candidates}/{len(answerable)}")
        sent = [len(r["final"]) for r in answerable]
        print(f"  Passages sent per question: {sum(sent) / len(sent):.1f} on average")
        unrelated = [r for r in in_set if r["item"]["type"] == "not in the notes"]
        nothing = sum(len(r["final"]) == 0 for r in unrelated)
        print(f"  Unrelated questions that got no passages: {nothing}/{len(unrelated)}")


async def evaluate_answers(results: list[dict]) -> None:
    model = get_settings().groq_default_model
    judge = generator.get_groq_model(model)
    keys = ("grounded", "correct", "cited")
    verdicts = []  # (set, verdict) of every judged answer
    print(f"\nAnswers by {model}, judged by the same model:")
    for number, result in enumerate(results, start=1):
        item = result["item"]
        # Numbered like the app numbers them (chats/service.py), so the citations line up.
        sources = [
            {
                "index": index,
                "type": "document",
                **{key: chunk[key] for key in ("filename", "page_number", "heading", "content")},
            }
            for index, chunk in enumerate(result["final"], start=1)
        ]
        try:
            answer = await generator.generate_answer(item["question"], sources, [], model)
            # The judge sees each passage with the label the answering model saw (file, page,
            # section): a date or name that is only in the section heading still counts.
            passages = "\n\n".join(
                f"[{s['index']}] {s['filename']}, page {s['page_number']}"
                + (f", section: {s['heading']}" if s["heading"] else "")
                + f"\n{s['content']}"
                for s in sources
            )
            passages = passages or "(no passages)"
            reference = item["answer"] or "The notes do not cover this question."
            reply = await judge.ainvoke(
                [
                    ("system", JUDGE_PROMPT),
                    (
                        "human",
                        f"Question: {item['question']}\n\nReference answer: {reference}\n\n"
                        f"Passages:\n{passages}\n\nApp's answer:\n{answer}",
                    ),
                ]
            )
            content = reply.content if isinstance(reply.content, str) else ""
            verdict = json.loads(content[content.find("{") : content.rfind("}") + 1])
        except AppError as exc:  # Groq busy or failing while answering: report it and go on
            print(f"{number:>2}  error: {exc.detail}  {item['question'][:60]}")
            continue
        except groq.APIError as exc:  # the same while judging (the judge calls Groq directly)
            print(f"{number:>2}  judge error: {type(exc).__name__}  {item['question'][:60]}")
            continue
        except ValueError:
            print(f"{number:>2}  the judge's reply was not valid JSON  {item['question'][:60]}")
            continue
        marks = " ".join(f"{'✓' if verdict.get(key) else '✗'} {key}" for key in keys)
        verdicts.append((item["set"], verdict))
        print(f"{number:>2}  {marks}  {item['question'][:60]}\n    {verdict.get('reason', '')}")
        if not all(verdict.get(key) for key in keys):  # a failure is only useful with the answer itself
            print("    App's answer: " + answer.strip().replace("\n", "\n    "))
        await asyncio.sleep(2)  # stay under Groq's free requests-per-minute limit
    print()
    for set_name in dict.fromkeys(r["item"]["set"] for r in results):
        asked = sum(r["item"]["set"] == set_name for r in results)
        judged = [verdict for name, verdict in verdicts if name == set_name]
        scores = ", ".join(f"{key} {sum(bool(v.get(key)) for v in judged)}/{asked}" for key in keys)
        # A question that failed with an error counts as not passing, so say how many did.
        errors = f" ({asked - len(judged)} not judged because of errors)" if len(judged) < asked else ""
        print(f"Answer scores, set '{set_name}': {scores}{errors}")


async def main() -> None:
    questions = json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))
    chosen_set = next((arg.removeprefix("--set=") for arg in sys.argv if arg.startswith("--set=")), None)
    if chosen_set:
        questions = [item for item in questions if item["set"] == chosen_set]
        if not questions:
            sys.exit(f"No questions in the set '{chosen_set}'. The sets are: notes, journal.")
    async with SessionLocal() as db:
        chat_id = await db.scalar(
            select(Chat.id).where(Chat.title == DEMO_CHAT_TITLE).order_by(Chat.created_at.desc()).limit(1)
        )
    if chat_id is None:
        sys.exit(f"No chat named '{DEMO_CHAT_TITLE}'. Run `uv run python scripts/seed.py` first.")

    results = await evaluate_search(chat_id, questions)
    print_search_report(results)
    if "--answers" in sys.argv:
        await evaluate_answers(results)
    await engine.dispose()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # ✓ and ✗ on Windows consoles
    asyncio.run(main())
