import io

from docx import Document as WordDocument
from openpyxl import Workbook

from app.services.extraction import extract_sections, make_chunks, validate_upload


def test_rejects_mismatched_document_signatures():
    try:
        validate_upload("report.pdf", b"this is not a PDF")
    except ValueError as error:
        assert "PDF signature" in str(error)
    else:
        raise AssertionError("A plain-text upload must not pass PDF signature validation.")


def test_extracts_csv_rows_with_source_locations():
    sections = extract_sections("costs.csv", b"category,amount\nrecruiting,1200\n")

    assert sections == [
        ("Row 1", "category | amount"),
        ("Row 2", "recruiting | 1200"),
    ]


def test_extracts_docx_paragraphs_and_table_rows():
    document = WordDocument()
    document.add_paragraph("Quarterly hiring report")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Recruiting"
    table.cell(0, 1).text = "1200"
    buffer = io.BytesIO()
    document.save(buffer)

    sections = extract_sections("report.docx", buffer.getvalue())

    assert sections == [
        ("Paragraph 1", "Quarterly hiring report"),
        ("Table 1, row 1", "Recruiting | 1200"),
    ]


def test_extracts_xlsx_sheet_rows():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Q2"
    sheet.append(["category", "amount"])
    sheet.append(["recruiting", 1200])
    buffer = io.BytesIO()
    workbook.save(buffer)

    sections = extract_sections("costs.xlsx", buffer.getvalue())

    assert sections == [
        ("Q2, row 1", "category | amount"),
        ("Q2, row 2", "recruiting | 1200"),
    ]


def test_chunks_keep_their_source_locator_and_overlap():
    text = "Sentence with evidence. " * 90

    chunks = make_chunks([("Page 4", text)])

    assert len(chunks) > 1
    assert all(locator == "Page 4" for locator, _ in chunks)
    assert all(len(chunk) <= 1100 for _, chunk in chunks)
    assert chunks[0][1][-100:] in chunks[1][1]
