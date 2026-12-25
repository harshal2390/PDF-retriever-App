"""The file reader: headings, paragraphs, tables, pages and chunk sizes for every file type.

The PDFs are written by hand (`make_pdf` + `write`), so each test shows what is on the page.
The last test reads a real PDF, one of the demo documents.
"""

import io
from pathlib import Path

import docx
import pytest
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls

from app.core.errors import AppError
from app.documents.reader import MAX_CHUNK_TOKENS, TOKEN, read_file

DEMO_DOCS = Path(__file__).resolve().parent.parent / "scripts" / "demo_docs"


def write(
    x: float, top: float, text: str, size: float = 10, font: str = "normal", turned: bool = False
) -> str:
    """The PDF command that writes a text `top` points below the top of a 600 x 800 page."""
    direction = "0 1 -1 0" if turned else "1 0 0 1"
    escaped = text.replace("(", r"\(").replace(")", r"\)")
    return f"BT /{font} {size} Tf {direction} {x} {800 - top} Tm ({escaped}) Tj ET\n"


def draw_table(top: float, rows: list[list[str]]) -> str:
    """Rows of 20 points high and columns of 150 wide, with lines around every cell."""
    bottom, right = top + 20 * len(rows), 50 + 150 * len(rows[0])
    lines = [(50, y, right, y) for y in range(int(top), int(bottom) + 1, 20)]
    lines += [(x, top, x, bottom) for x in range(50, right + 1, 150)]
    commands = "".join(f"{x1} {800 - y1} m {x2} {800 - y2} l S\n" for x1, y1, x2, y2 in lines)
    for r, row in enumerate(rows):
        commands += "".join(
            write(55 + 150 * c, top + 14 + 20 * r, cell) for c, cell in enumerate(row) if cell
        )
    return commands


def make_pdf(*pages: str) -> bytes:
    """A PDF file with one page per string of commands."""
    page_numbers = " ".join(f"{6 + 2 * i} 0 R" for i in range(len(pages)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{page_numbers}] /Count {len(pages)} >>",
        *(
            f"<< /Type /Font /Subtype /Type1 /BaseFont /{name} >>"
            for name in ("Helvetica", "Helvetica-Bold", "Courier")
        ),
    ]
    fonts = "<< /Font << /normal 3 0 R /bold 4 0 R /code 5 0 R >> >>"
    for i, commands in enumerate(pages):
        contents = f"/Contents {7 + 2 * i} 0 R"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Resources {fonts} {contents} >>"
        )
        objects.append(f"<< /Length {len(commands)} >>\nstream\n{commands}\nendstream")
    pdf, positions = "%PDF-1.4\n", ""
    for number, content in enumerate(objects, start=1):
        positions += f"{len(pdf):010} 00000 n \n"
        pdf += f"{number} 0 obj\n{content}\nendobj\n"
    size = len(objects) + 1
    end = f"xref\n0 {size}\n0000000000 65535 f \n{positions}trailer\n<< /Size {size} /Root 1 0 R >>\n"
    return f"{pdf}{end}startxref\n{len(pdf)}\n%%EOF".encode("latin-1")


# ---------- PDF ----------


def test_pdf_finds_headings_paragraphs_and_lists():
    page = (
        write(50, 80, "Leave policy", size=16)  # a heading because it is larger
        + write(50, 110, "Every employee gets twenty days of paid")
        + write(50, 122, "leave and can carry five of them over.")
        + write(50, 150, "Sick leave", font="bold")  # a heading because it is bold
        + write(50, 170, "1. Call your manager.")
        + write(50, 182, "2. Bring a note.")
    )

    page_count, chunks = read_file(make_pdf(page), "pdf", max_pages=5)

    assert page_count == 1
    assert chunks == [
        {
            "heading": "Leave policy",
            "content": "Every employee gets twenty days of paid leave and can carry five of them over.",
            "page_number": 1,
        },
        {"heading": "Sick leave", "content": "1. Call your manager.\n2. Bring a note.", "page_number": 1},
    ]


def test_pdf_leaves_out_page_headers_footers_watermarks_and_hidden_text():
    pages = [
        write(50, 20, "Acme handbook")
        + write(300, 400, "COPY OF USER 7", size=40, turned=True)
        + write(50, 200, text)
        + write(50, 300, "hidden", size=0)
        + write(500, 780, f"Page {number} of 4")
        for number, text in enumerate(("First text.", "Second text.", "Third text.", "Fourth text."), start=1)
    ]

    page_count, chunks = read_file(make_pdf(*pages), "pdf", max_pages=5)

    assert page_count == 4
    assert [chunk["content"] for chunk in chunks] == ["First text.\nSecond text.\nThird text.\nFourth text."]


def test_pdf_keeps_powers_code_layout_and_hyphens():
    # "Ts" raises the next letters: the n is a power, right behind the 2.
    power = "/normal 6 Tf 4 Ts (n) Tj /normal 10 Tf 0 Ts"
    page = (
        write(50, 80, "The transformation needs 2").replace("ET", f"{power} ( steps.) Tj ET")
        + write(50, 120, "Two steps are a transfor-")  # one word: it is written in one piece above
        + write(50, 132, "mation as well, unlike Bellman-")  # this hyphen belongs to the name
        + write(50, 144, "Ford, which is something else.")
        + write(50, 200, "class Sum {", font="code")
        + write(74, 212, "int add() {", font="code")
        + write(74, 224, "}", font="code")
        + write(74, 236, "int total;", font="code")
    )

    _, chunks = read_file(make_pdf(page), "pdf", max_pages=5)

    assert chunks[0]["content"].split("\n") == [
        "The transformation needs 2^n steps.",
        "Two steps are a transformation as well, unlike Bellman-Ford, which is something else.",
        "class Sum {",
        "    int add() {",
        "    }",
        "    int total;",
    ]


def test_pdf_table_rows_keep_their_column_names_on_the_next_page():
    first_page = draw_table(600, [["Topology", "Layout", "Weakness"], ["Star", "One hub", "Hub fails"]])
    second_page = draw_table(80, [["Ring", "Closed loop", "One node fails"]] * 2) + write(50, 200, "The end.")

    _, chunks = read_file(make_pdf(first_page, second_page), "pdf", max_pages=5)

    assert chunks[0]["content"].split("\n") == [
        "Topology Star: Layout = One hub; Weakness = Hub fails",
        "Topology Ring: Layout = Closed loop; Weakness = One node fails",
        "Topology Ring: Layout = Closed loop; Weakness = One node fails",
        "The end.",
    ]


def test_pdf_over_the_page_limit_is_refused():
    with pytest.raises(AppError) as error:
        read_file(make_pdf(*[write(50, 80, "Text")] * 3), "pdf", max_pages=2)

    assert error.value.detail == "PDFs can have at most 2 pages"


# ---------- Word, Markdown, plain text ----------


def test_word_file_keeps_headings_tables_and_hidden_text():
    file = docx.Document()
    file.add_heading("Leave", 1)
    file.add_heading("Sick leave", 2)
    file.add_paragraph("Call your manager.")
    # Text in a form field and a tracked insertion; a tracked deletion must not come back.
    file.element.body[-1].addprevious(
        parse_xml(
            f"<w:sdt {nsdecls('w')}><w:sdtContent><w:p><w:r><w:t>From a form.</w:t></w:r>"
            '<w:ins w:id="1" w:author="a"><w:r><w:t xml:space="preserve"> Inserted.</w:t></w:r></w:ins>'
            '<w:del w:id="2" w:author="a"><w:r><w:delText> Deleted.</w:delText></w:r></w:del>'
            "</w:p></w:sdtContent></w:sdt>"
        )
    )
    file.add_paragraph().add_run("Pay").bold = True  # used as a heading
    table = file.add_table(rows=3, cols=3)
    for row, cells in enumerate([("Grade", "Role", "Pay"), ("A", "Intern", "10"), ("", "Trainee", "20")]):
        for column, cell in enumerate(cells):
            table.cell(row, column).text = cell
    table.cell(1, 0).merge(table.cell(2, 0))
    saved = io.BytesIO()
    file.save(saved)

    page_count, chunks = read_file(saved.getvalue(), "docx", max_pages=5)

    assert page_count is None
    assert [(chunk["heading"], chunk["content"], chunk["page_number"]) for chunk in chunks] == [
        ("Leave > Sick leave", "Call your manager.\nFrom a form. Inserted.", None),
        (
            "Leave > Sick leave > Pay",
            "Grade A: Role = Intern; Pay = 10\nGrade A: Role = Trainee; Pay = 20",
            None,
        ),
    ]


def test_word_file_with_frames_equations_and_unusual_styles():
    file = docx.Document()
    odd_name, first, second = (file.styles.add_style(name, 1) for name in ("Heading 1a", "First", "Second"))
    first.base_style, second.base_style = second, first  # damaged: based on each other
    file.add_paragraph("Speed", style=odd_name)
    file.add_paragraph("How fast it goes.", style=first)
    # A table with one cell is a frame around normal text, in Word often a box for a note.
    file.add_table(rows=1, cols=1).cell(0, 0).text = "Boxed note:\nask first."
    fraction = "<m:f><m:num><m:r><m:t>d</m:t></m:r></m:num><m:den><m:r><m:t>t</m:t></m:r></m:den></m:f>"
    text = "<w:p><w:r><w:t>{}</w:t></w:r></w:p>"
    row = f"<w:tr>{f'<w:tc>{text}</w:tc>' * 3}</w:tr>"
    for xml in (
        f"<w:p {nsdecls('w', 'm')}><w:r><w:t>Top</w:t><w:noBreakHyphen/><w:t>speed is v=</w:t></w:r>"
        f"<m:oMath>{fraction}</m:oMath></w:p>",
        # The rows under the column names are in a form field; one row has no cells at all.
        f"<w:tbl {nsdecls('w')}>{row.format('Car', 'Speed', 'Year')}<w:tr/><w:sdt><w:sdtContent>"
        f"{row.format('A', '90', '1990')}{row.format('B', '120', '2020')}</w:sdtContent></w:sdt></w:tbl>",
    ):
        file.element.body[-1].addprevious(parse_xml(xml))
    saved = io.BytesIO()
    file.save(saved)

    _, chunks = read_file(saved.getvalue(), "docx", max_pages=5)

    assert [chunk["heading"] for chunk in chunks] == ["Speed"]
    assert chunks[0]["content"].split("\n") == [
        "How fast it goes.",
        "Boxed note:",
        "ask first.",
        "Top-speed is v=d/t",
        "Car A: Speed = 90; Year = 1990",
        "Car B: Speed = 120; Year = 2020",
    ]


def test_markdown_tables_code_and_underlined_titles():
    text = """Guide
=====
```python
# not a heading
def f():

    return 1
```
| Tool | Port | Note |
|------|-----:|------|
| API  | 8000 |      |
| Web  | 5173 | Vite |

## Empty section
## Limits
At most 20 MB."""

    _, chunks = read_file(text.encode(), "md", max_pages=5)

    assert [(chunk["heading"], chunk["content"]) for chunk in chunks] == [
        (
            "Guide",
            "```python\n# not a heading\ndef f():\n\n    return 1\n```\n"
            "Tool API: Port = 8000\nTool Web: Port = 5173; Note = Vite",
        ),
        # A heading with nothing under it is kept as text: nothing in the file gets lost.
        ("Guide > Limits", "Empty section\nAt most 20 MB."),
    ]


def test_markdown_headings_with_signs_and_code_on_one_line():
    long_line = "word " * 40  # far too long for a heading
    text = f"# Learn C#\n```dotnet run```\n## Next step ##\nMore.\n# {long_line}"

    _, chunks = read_file(text.encode(), "md", max_pages=5)

    assert [(chunk["heading"], chunk["content"]) for chunk in chunks] == [
        ("Learn C#", "```dotnet run```"),
        ("Learn C# > Next step", f"More.\n{long_line.strip()}"),
    ]


@pytest.mark.parametrize(
    "text",
    [
        " ".join(f"Sentence number {n} says something useful." for n in range(400)),
        "\n\n".join(f"Paragraph {n} is short." for n in range(400)),
        "1+2=3;" * 1000,  # almost every character is a token of its own
        "x" * 9000,  # nowhere to cut
    ],
)
def test_long_text_is_cut_without_losing_anything(text: str):
    _, chunks = read_file(text.encode(), "txt", max_pages=5)

    assert len(chunks) > 1
    assert all(len(TOKEN.findall(chunk["content"])) <= MAX_CHUNK_TOKENS for chunk in chunks)
    assert "".join("".join(chunk["content"].split()) for chunk in chunks) == "".join(text.split())


# ---------- a real PDF ----------


def test_demo_pdf_is_read_with_its_sections_and_code():
    file_bytes = (DEMO_DOCS / "Object-Oriented Programming.pdf").read_bytes()

    page_count, chunks = read_file(file_bytes, "pdf", max_pages=200)

    assert page_count == 6
    chunk = next(chunk for chunk in chunks if chunk["heading"] == "Virtual functions")
    assert chunk["page_number"] == 3
    assert "public:\n    virtual void print()" in chunk["content"]
    assert not any("Page 1 of 6" in chunk["content"] for chunk in chunks)
