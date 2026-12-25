"""Reads an uploaded file into chunks: pieces of text that keep their page and section
heading, ready to embed, search and cite (D-033).

    PDF (pdfplumber), Word (python-docx), Markdown or plain text
        → blocks: every heading, paragraph and table row, in reading order
        → chunks: the text under one heading, cut when it gets longer than ~400 tokens

No AI models run here, so it works on a small server. A PDF only stores letters at positions
on a page; it doesn't say what is a heading, a paragraph or a table. `read_pdf` works that out
with simple rules (letter size, bold, drawn lines), so an unusual layout may be read less well
than with an AI layout model like Docling, which we used before.
"""

import io
import logging
import re
import unicodedata
from collections import Counter
from itertools import pairwise
from typing import NamedTuple

import docx
import pdfplumber
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn

from app.core.errors import AppError

logger = logging.getLogger("documind")
# Many PDFs have small font defects; pdfplumber's parser would log a warning for each of them.
logging.getLogger("pdfminer").setLevel(logging.ERROR)

# The embedding model and the reranker read at most 512 tokens and ignore the rest. The
# reranker's 512 also hold the question and the heading, so a chunk stays well below that.
MAX_CHUNK_TOKENS = 400
# Counts tokens without loading a tokenizer: one per 7 letters of a word, one per 2 digits, one
# per other sign. Checked on 696 real chunks: 400 counted tokens were at most 463 real ones.
TOKEN = re.compile(r"[^\W\d_]{1,7}|\d{1,2}|[^\w\s]|_")
# In letters. A longer "heading" is a whole paragraph that was only made larger or bold.
MAX_HEADING_LENGTH = 150

BOLD_FONT = re.compile(r"bold|black|heavy|cmbx|sfbx|medi$", re.IGNORECASE)  # the last three: LaTeX fonts
CODE_FONT = re.compile(r"mono|courier|consol|menlo|code", re.IGNORECASE)
# "•", "-", "3.", "b)", "(iv)". Only the letters a-h: a line can also start with the end of "O(log n)".
LIST_MARKER = re.compile(r"([•●○▪■◦‣➢✓*–\-\ue000-\uf8ff]|\(?(\d{1,3}|[a-hA-H]|[ivx]{1,4})[.)])\s")
# The line before and after a block of code in Markdown. "```npm install```" is not one.
CODE_FENCE = re.compile(r"\s*(```[^`]*$|~~~)")


class Block(NamedTuple):
    """One heading, paragraph or table row."""

    text: str
    page: int | None = None  # only PDFs have pages
    level: int = 0  # 0 = text; 1, 2, 3... = heading, 1 is the highest


def read_file(file_bytes: bytes, file_type: str, max_pages: int) -> tuple[int | None, list[dict]]:
    """(page count of a PDF, chunks with `heading`, `content` and `page_number`).
    CPU-heavy: call it from a thread, never directly in async code."""
    page_count = None
    try:
        if file_type == "pdf":
            page_count, blocks = read_pdf(file_bytes, max_pages)
        elif file_type == "docx":
            blocks = read_docx(file_bytes)
        else:  # .md, and .txt too: plain text is valid Markdown
            blocks = read_markdown(file_bytes.decode("utf-8-sig"))
    except AppError:
        raise
    except Exception:
        # The PDF and Word libraries raise many kinds of errors on damaged files.
        logger.exception("Could not read a %s file", file_type)
        raise AppError(422, "This file couldn't be read. It may be damaged.") from None
    return page_count, make_chunks(blocks)


# ---------- PDF ----------


def read_pdf(file_bytes: bytes, max_pages: int) -> tuple[int, list[Block]]:
    """(page count, blocks). The rules:
    - Text has the size most letters of the document have. A short paragraph that is larger, or
      completely bold, is a heading. All headings get level 1: guessing which one belongs under
      which from their sizes was often wrong, and a wrong section made search worse.
    - Lines with the usual distance between them form one paragraph.
    - A line at the same place on most pages is a page header, a footer or a logo: left out.
    - Text that isn't horizontal is left out: nearly always a watermark or a chart label."""
    lines: list[dict] = []
    with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
        page_count = len(pdf.pages)
        if page_count > max_pages:
            raise AppError(422, f"PDFs can have at most {max_pages} pages")
        for page in pdf.pages:
            lines += read_page_lines(page)
            page.close()  # frees the page's memory

    text_lines = [line for line in lines if "words" in line]
    letters_per_size: Counter[float] = Counter()
    for line in text_lines:
        letters_per_size[line["size"]] += len(line["text"])
    body_size = max(letters_per_size, key=letters_per_size.__getitem__, default=0)
    # In a document that is mostly bold, bold says nothing about headings.
    bold_letters = sum(len(line["text"]) for line in text_lines if line["bold"])
    bold_is_rare = bold_letters < 0.3 * letters_per_size.total()

    pages_per_place = Counter(place for _, place in {(line["page"], line["place"]) for line in text_lines})
    repeated = {place for place, pages in pages_per_place.items() if pages > max(page_count / 2, 2)}

    # Distances are measured in letter sizes. The usual one differs per document (single or
    # double spacing); a clearly larger one starts a new paragraph.
    gaps: Counter[float] = Counter()
    for previous, line in pairwise(text_lines):
        gap = (line["top"] - previous["bottom"]) / line["size"]
        if previous["page"] == line["page"] and 0 <= gap < 2:
            gaps[round(gap, 1)] += len(line["text"])
    usual_gap = gaps.most_common(1)[0][0] if gaps else 0

    paragraphs: list[list[dict]] = []  # each a list of lines, or one table
    seen_places = set()
    for line in lines:
        if line.get("place") in repeated:
            # In the middle of the page it can also be the column names of a table without
            # drawn lines, so there the first one is kept.
            if line["at_edge"] or line["place"] in seen_places:
                continue
            seen_places.add(line["place"])
        previous = paragraphs[-1][-1] if paragraphs else {}
        if (
            "words" in line
            and "words" in previous
            and line["page"] == previous["page"]
            and line["is_code"] == previous["is_code"]
            and (line["bold"] == previous["bold"] or line["is_code"])  # code can have bold keywords
            and abs(line["size"] - previous["size"]) < 0.6
            and -0.3 <= (line["top"] - previous["bottom"]) / line["size"] <= usual_gap + 0.3
        ):
            paragraphs[-1].append(line)
        else:
            paragraphs.append([line])

    vocabulary = {word for line in text_lines for word in re.findall(r"\w+", line["text"].lower())}
    blocks: list[Block] = []
    header: list = []  # column names of the last table
    table_page = None  # its page, while nothing else has come after it
    for paragraph in paragraphs:
        first = paragraph[0]
        if "rows" in first:
            rows = first["rows"]
            # A table that goes on at the top of the next page keeps its column names.
            if table_page != first["page"] - 1 or len(rows[0]) != len(header):
                header = rows[0]
            blocks += [Block(text, first["page"]) for text in describe_rows(header, rows)]
            table_page = first["page"]
            continue
        table_page = None
        text = join_lines(paragraph, vocabulary)
        stands_out = first["size"] > 1.12 * body_size or (
            first["bold"] and bold_is_rare and not text.endswith((".", ",", ";"))
        )
        could_be_heading = len(text) <= MAX_HEADING_LENGTH and re.search(r"[^\W\d_]{2}", text)
        if stands_out and could_be_heading and not first["is_code"]:
            blocks.append(Block(" ".join(text.split()), first["page"], level=1))
        else:
            blocks.append(Block(text, first["page"]))
    return page_count, blocks


def read_page_lines(page: pdfplumber.page.Page) -> list[dict]:
    """The lines of one page in reading order, with what `read_pdf` needs to know about each.
    A table is one entry with its `rows`, at the place of its first word."""
    # Only letters that can be seen (hidden ones can have size 0) and are horizontal: in the
    # matrix that places a letter, a turned one has b != 0.
    page = page.filter(
        lambda obj: (
            obj["object_type"] != "char"
            or (obj["size"] > 0.5 and abs(obj["matrix"][1]) < 0.1 * abs(obj["matrix"][0]))
        )
    )
    words = page.extract_words(
        use_text_flow=True,  # the order the file stores them in: it follows columns
        x_tolerance_ratio=0.15,  # a gap of 15% of the letter size separates two words
        extra_attrs=["fontname", "size"],
    )
    for table in page.find_tables():  # tables whose cells are drawn with lines
        left, top, right, bottom = table.bbox
        inside = [
            word
            for word in words
            if "table" not in word
            and left <= (word["x0"] + word["x1"]) / 2 <= right
            and top <= (word["top"] + word["bottom"]) / 2 <= bottom
        ]
        rows = table.extract(x_tolerance_ratio=0.15)
        cells = ["".join((cell or "").split()) for row in rows for cell in row]
        letters_inside = sum(len(word["text"]) for word in inside)
        # Frames and coloured boxes also look like cells. A real table has several rows and
        # columns, most cells filled, and holds every word exactly once. Anything else is read
        # as normal lines, so no text is lost or repeated.
        if (
            len(rows) > 1
            and len(rows[0]) > 1
            and sum(map(bool, cells)) >= 0.7 * len(cells)
            and 0.97 * letters_inside <= sum(map(len, cells)) <= 1.03 * letters_inside
        ):
            entry = {"page": page.page_number, "rows": rows}
            for word in inside:
                word["table"] = entry

    lines: list[dict] = []
    for word in words:
        if "table" in word:
            if not any(line is word["table"] for line in lines):
                lines.append(word["table"])
            continue
        if lines and "words" in lines[-1]:
            last = lines[-1]["words"][-1]
            overlap = min(word["bottom"], last["bottom"]) - max(word["top"], last["top"])
            smaller_height = min(word["bottom"] - word["top"], last["bottom"] - last["top"])
            # Same height on the page (a ² only partly) and to the right: the same line.
            if overlap > 0.5 * smaller_height and word["x0"] > last["x1"] - 2:
                lines[-1]["words"].append(word)
                continue
        lines.append({"page": page.page_number, "words": [word]})

    for line in lines:
        if "rows" in line:
            continue
        words = line["words"]
        text = words[0]["text"]
        for previous, word in pairwise(words):
            # A new font or size also starts a new "word", but without a gap: "Hel" + "lo".
            if word["x0"] - previous["x1"] > 0.1 * word["size"]:
                text += " "
            # Smaller and raised is a power: 2 to the n becomes 2^n, not 2n. Not the "th" of 25th.
            elif (
                word["size"] < 0.85 * previous["size"]
                and previous["bottom"] - word["bottom"] > 0.2 * previous["size"]
                and not re.fullmatch(r"[^\W\d_]{2,}", word["text"])
            ):
                text += "^"
            text += word["text"]
        longest = max(words, key=lambda word: len(word["text"]))
        line |= {
            "text": text,
            "size": round(longest["size"], 1),
            # Only words with letters: the number in front of a bold title is often not bold.
            "bold": all(BOLD_FONT.search(w["fontname"]) for w in words if re.search(r"[^\W\d_]", w["text"])),
            "is_code": all(CODE_FONT.search(word["fontname"]) for word in words),
            "top": words[0]["top"],
            "bottom": words[0]["bottom"],
            "at_edge": words[0]["bottom"] < 0.08 * page.height or words[0]["top"] > 0.92 * page.height,
            # Numbers left out: a page number changes, the rest of a page header doesn't.
            "place": (re.sub(r"\d+", "#", text), round(words[0]["top"])),
        }
    return lines


def join_lines(lines: list[dict], vocabulary: set[str]) -> str:
    """One paragraph from its lines. A PDF doesn't say why a line ended: because the page was
    full (join with a space) or on purpose, as in lists and code (keep the line break)."""
    left_edge = min(line["words"][0]["x0"] for line in lines)
    right_edge = max(line["words"][-1]["x1"] for line in lines)
    text = lines[0]["text"]
    for previous, line in pairwise(lines):
        first_word = line["words"][0]
        width_needed = first_word["x1"] - first_word["x0"] + line["size"]
        word_would_have_fit = previous["words"][-1]["x1"] + width_needed < right_edge
        broken_word = re.search(r"(\w+)-$", previous["text"])
        rest = re.match(r"\w+", line["text"])
        if line["is_code"]:
            # In code fonts every letter is about 0.6 of its size wide: rebuild the indentation.
            text += "\n" + " " * round((first_word["x0"] - left_edge) / (0.6 * line["size"])) + line["text"]
        elif LIST_MARKER.match(line["text"]) or word_would_have_fit:
            text += "\n" + line["text"]
        elif broken_word and rest:
            # "transfor-" + "mation" is one word if the document also writes it without the
            # hyphen; in "Bellman-" + "Ford" the hyphen belongs to the word.
            if (broken_word[1] + rest[0]).lower() in vocabulary:
                text = text[:-1]
            text += line["text"]
        else:
            text += " " + line["text"]
    return text


# ---------- Word, Markdown, plain text ----------


def read_docx(file_bytes: bytes) -> list[Block]:
    """Headings are paragraphs with a heading style, or short paragraphs that are completely
    bold. Works on the file's XML instead of python-docx's `paragraphs`, which leave out text
    in form fields, tracked insertions and text boxes."""
    document = docx.Document(io.BytesIO(file_bytes))
    body = document.element.body
    # A text box is stored twice, the second time for old Word versions: drop that copy.
    for copy in list(body.iter("{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback")):
        copy.getparent().remove(copy)

    heading_levels: dict[str, int] = {}  # style id → level
    for style in document.styles:
        base = style if style.type == WD_STYLE_TYPE.PARAGRAPH else None
        # A custom style can be based on "Heading 1", also through other styles. Not endlessly:
        # in a damaged file two styles can be based on each other.
        for _ in range(20):
            if base is None:
                break
            if name := re.match(r"Title$|Heading (\d)", base.name or ""):
                heading_levels[style.style_id] = 1 + int(name[1] or 0)
                break
            base = base.base_style

    text_tags = {qn("w:t"), qn("m:t")}  # normal text and equations
    signs = {
        qn("w:p"): "\n",
        qn("w:br"): "\n",
        qn("w:cr"): "\n",
        qn("w:tab"): " ",
        qn("w:noBreakHyphen"): "-",
        # Equations: a/b, x^2, x_1.
        qn("m:den"): "/",
        qn("m:sup"): "^",
        qn("m:sub"): "_",
    }

    def get_text(element) -> str:
        texts = (node.text if node.tag in text_tags else signs.get(node.tag) for node in element.iter())
        text = re.sub(r"[ \t]+", " ", "".join(text or "" for text in texts))
        return re.sub(r" ?\n\s*", "\n", text).strip()

    # Rows and cells of a table can be inside a form field too.
    rows_path = "./w:tr | ./w:sdt/w:sdtContent/w:tr"
    cells_path = "./w:tc | ./w:sdt/w:sdtContent/w:tc"

    def find_texts(parent):
        """The paragraphs and tables in reading order, also those inside form fields. A table
        with one row or one column is a frame around normal text: what is inside counts."""
        for element in parent:
            is_table = False
            if element.tag == qn("w:tbl"):
                cells_per_row = [len(row.xpath(cells_path)) for row in element.xpath(rows_path)]
                is_table = len(cells_per_row) > 1 and max(cells_per_row) > 1
            if is_table or element.tag == qn("w:p"):
                yield element
            else:
                yield from find_texts(element)

    blocks: list[Block] = []
    for element in find_texts(body):
        if element.tag == qn("w:tbl"):
            rows = []
            for row in element.xpath(rows_path):
                cells: list[str | None] = []
                for cell in row.xpath(cells_path):
                    continues_above = cell.xpath("./w:tcPr/w:vMerge[not(@w:val='restart')]")
                    columns = int((cell.xpath("./w:tcPr/w:gridSpan/@w:val") or [1])[0])
                    cells += [None if continues_above else get_text(cell)] + [""] * (columns - 1)
                if cells:
                    rows.append(cells)
            blocks += [Block(text) for text in describe_rows(rows[0], rows)]
            continue
        text = get_text(element)
        style_id = (element.xpath("./w:pPr/w:pStyle/@w:val") or [None])[0]
        level = heading_levels.get(style_id, 0)
        runs = element.xpath(".//w:r[w:t]")
        is_bold = runs and all(run.xpath("./w:rPr/w:b[not(@w:val='0' or @w:val='false')]") for run in runs)
        if not level and is_bold and not text.endswith((".", ",", ";")):
            level = 10  # below every real heading (Heading 9 is level 10 too)
        if text and not level and element.xpath("./w:pPr/w:numPr"):
            text = f"- {text}"  # Word draws the bullet or number itself; it isn't in the text
        blocks.append(Block(" ".join(text.split()) if level else text, level=level))
    return blocks


def read_markdown(text: str) -> list[Block]:
    """Headings are "# Title" lines and titles underlined with === or ---. A blank line ends a
    paragraph, except inside a ``` code block, which stays as it is."""
    blocks: list[Block] = []
    paragraph: list[str] = []
    in_code = False

    def end_paragraph() -> None:
        # A table is recognised by the |---|---| line under its column names.
        lines_under = (
            i for i, line in enumerate(paragraph) if re.fullmatch(r"(?=.*-)(?=.*\|)[\s|:-]+", line)
        )
        ruler = next(lines_under, 0)
        if 0 < ruler < len(paragraph) - 1 and not CODE_FENCE.match(paragraph[0]):
            table = [paragraph[ruler - 1], *paragraph[ruler + 1 :]]
            rows = [re.split(r"(?<!\\)\|", re.sub(r"^\s*\||\|\s*$", "", row)) for row in table]
            blocks.extend(Block(line) for line in paragraph[: ruler - 1])
            blocks.extend(Block(row) for row in describe_rows(rows[0], rows))
        elif paragraph:
            blocks.append(Block("\n".join(paragraph)))
        paragraph.clear()

    for line in text.splitlines():
        if CODE_FENCE.match(line):
            if not in_code:
                end_paragraph()
            paragraph.append(line)
            if in_code:
                end_paragraph()
            in_code = not in_code
        elif in_code:
            paragraph.append(line)
        elif re.match(r" {0,3}#{1,6}\s+\S", line):
            end_paragraph()
            marks, *title = line.split()
            if len(title) > 1 and not title[-1].strip("#"):
                title.pop()  # "## Title ##" is allowed too; the "#" of "C#" is not a mark
            blocks.append(Block(" ".join(title), level=len(marks)))
        elif ruler := re.fullmatch(r"\s*([-=*_])(\s*\1){2,}\s*", line):
            # Under a single line it marks a title; anywhere else it is only a drawn line.
            if len(paragraph) == 1 and ruler[1] in "=-":
                blocks.append(Block(paragraph.pop(), level=1 if ruler[1] == "=" else 2))
            end_paragraph()
        elif line.strip():
            paragraph.append(line.rstrip())
        else:
            end_paragraph()
    end_paragraph()
    return blocks


def describe_rows(header: list, rows: list[list]) -> list[str]:
    """Table rows as text that can be understood alone, because a long table is cut into several
    chunks: "Topology Ring: Layout = one closed loop; Strengths = no central server".
    With two columns it is just "SMTP: 25": such tables often have no column names."""
    texts = []
    name = ""
    for row in rows:
        cells = [" ".join((cell or "").split()) for cell in row]
        # None = this cell is merged with the one above, so it has the same value.
        name = name if row[0] is None else cells[0]
        if len(header) == 2:
            texts.append(": ".join(cell for cell in [name, *cells[1:]] if cell))
        elif row != header:
            columns = [" ".join((column or "").split()) for column in header]
            columns += [""] * (len(cells) - len(columns))  # a row can be longer than the header
            values = [f"{c} = {v}" if c else v for c, v in zip(columns[1:], cells[1:], strict=False) if v]
            label = f"{columns[0]} {name}".strip()
            texts.append(": ".join(part for part in [label, "; ".join(values)] if part))
    return texts


# ---------- blocks → chunks ----------


def make_chunks(blocks: list[Block]) -> list[dict]:
    """Collects the text under each heading and cuts it into chunks of at most
    MAX_CHUNK_TOKENS. A chunk never mixes two sections, so its heading is always right."""
    sections: list[tuple[str | None, list[Block]]] = []  # (heading path, its text)
    path: list[Block] = []  # the headings above the current block, highest first
    without_text: list[Block] = []  # headings that have had no text under them yet
    for block in blocks:
        # Remove what can't be shown or stored: letters of fonts that don't say which letter they
        # are ("(cid:12)"), control characters (Postgres refuses \x00), halves of a broken emoji.
        text = re.sub(r"\(cid:\d+\)|[\x00-\x08\x0b-\x1f\x7f\xad\u200b\ufeff\ud800-\udfff]", "", block.text)
        # Symbol fonts store their bullets as private characters, which show as empty boxes.
        text = re.sub(r"[\ue000-\uf8ff]", "•", text).replace("\xa0", " ").strip()
        text = re.sub(r"([.·_]\s?){6,}", "... ", text)  # dotted lines of a table of contents
        # Equations store letters as separate symbols that search can't match: 𝐥𝐨𝐠 → log.
        text = re.sub(r"[\U0001d400-\U0001d7ff]+", lambda m: unicodedata.normalize("NFKC", m[0]), text)
        if not text:
            continue
        block = block._replace(text=text)
        if block.level and len(text) <= MAX_HEADING_LENGTH:
            path = [heading for heading in path if heading.level < block.level] + [block]
            without_text.append(block)
            continue
        if without_text or not sections:
            # The first text under a new heading. Headings before it that never got any text
            # of their own are kept as text, so nothing in the document gets lost.
            unused = [heading for heading in without_text if heading not in path]
            sections.append((" > ".join(heading.text for heading in path) or None, unused))
            without_text = []
        sections[-1][1].append(block)
    if without_text:
        sections.append((None, without_text))

    chunks: list[dict] = []
    for heading, section in sections:
        tokens_in_chunk = MAX_CHUNK_TOKENS  # "full": the first text starts a new chunk
        for block in section:
            for piece in split_text(block.text):
                tokens = len(TOKEN.findall(piece))
                if tokens_in_chunk + tokens > MAX_CHUNK_TOKENS:
                    chunks.append({"heading": heading, "content": piece, "page_number": block.page})
                    tokens_in_chunk = tokens
                else:
                    chunks[-1]["content"] += f"\n{piece}"
                    tokens_in_chunk += tokens
    return chunks


def split_text(text: str) -> list[str]:
    """Cuts a text that is too long in two, near its middle, until every piece fits. Best place
    first: the end of a line, else of a sentence, else of a word, else anywhere."""
    if len(TOKEN.findall(text)) <= MAX_CHUNK_TOKENS:
        return [text] if text.strip() else []
    middle = len(text) // 2
    for mark in ("\n", ". ", " ", ""):
        position = text.find(mark, middle, middle + len(text) // 4)
        if position != -1:
            break
    cut = position + len(mark)
    return split_text(text[:cut].rstrip()) + split_text(text[cut:].lstrip(" \n"))
