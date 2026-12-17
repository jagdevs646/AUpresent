"""Bounded academic imports and scoped report rendering."""

import base64, csv, io, zipfile
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, Field
from fastapi import Response
from openpyxl import Workbook, load_workbook
from reportlab.pdfgen.canvas import Canvas
from .core import require, HTTPException


class Upload(BaseModel):
    format: Literal["csv", "xlsx"]
    data: str = Field(max_length=62000)
    commit: bool = False


class Export(BaseModel):
    ids: list[UUID] = Field(max_length=300)
    format: Literal["csv", "xlsx", "pdf"]


def read_upload(b):
    try:
        raw = base64.b64decode(b.data, validate=True)
        if b.format == "csv":
            rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), strict=True))
        else:
            with zipfile.ZipFile(io.BytesIO(raw)) as f:
                require(
                    sum(i.file_size for i in f.infolist()) <= 2000000,
                    "Workbook is too large",
                    422,
                )
            wb = load_workbook(io.BytesIO(raw), read_only=True, keep_links=False)
            try:
                sheet = wb.active
                require((sheet.max_column or 0) <= 3, "Expected three columns", 422)
                rows = list(sheet.iter_rows(values_only=True, max_row=202, max_col=3))
                while rows and not any(rows[-1]):
                    rows.pop()
            finally:
                wb.close()
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(422, "Invalid file. Use UTF-8 CSV or Excel XLSX.")
    require(
        2 <= len(rows) <= 201 and list(rows[0]) == ["identifier", "name", "role"],
        "Expected 1 to 200 rows with headers identifier,name,role",
        422,
    )
    return rows[1:]


def validate(rows, existing):
    errors = []
    clean = []
    for index, row in enumerate(rows, 2):
        if len(row) != 3 or not all(
            isinstance(s, str)
            and 2 <= len(s.strip()) <= 100
            and s.strip()[0] not in "=+-@"
            and s.strip().isprintable()
            for s in row
        ):
            errors.append(
                [
                    index,
                    "Provide three text fields, each 2 to 100 characters. Keep IDs as text.",
                ]
            )
            continue
        identifier, name, role = [s.strip() for s in row]
        if identifier in existing:
            errors.append([index, "Duplicate ID"])
        elif role not in ["faculty", "student"]:
            errors.append([index, "Role must be student or faculty"])
        else:
            clean.append([identifier, name, role])
        existing.add(identifier)
    return clean, errors


def render(rows, fmt):
    def safe(v):
        text = str(v)
        return "'" + text if text.lstrip().startswith(("=", "-", "+", "@")) else text

    values = [["Subject", "Date (UTC)", "Status", "Attended", "Total"]] + [
        [
            safe(s["subject"]),
            s["started"].isoformat()[:16].replace("T", " "),
            s["status"] or s["state"],
            s["attended"],
            s["total"],
        ]
        for s in rows
    ]
    buf = io.BytesIO()
    if fmt == "xlsx":
        wb = Workbook()
        for row in values:
            wb.active.append(row)
        for col, width in zip("ABCDE", [42, 24, 26, 14, 14]):
            wb.active.column_dimensions[col].width = width
        wb.save(buf)
        mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "pdf":
        pdf = Canvas(buf, pagesize=(720, 540))
        for offset in range(0, len(rows) or 1, 21):
            pdf.setFont("Helvetica-Bold", 18)
            pdf.drawString(36, 500, "Rollcall    /    Attendance report")
            for i, row in enumerate([values[0]] + values[1 + offset : 22 + offset]):
                pdf.setFont("Helvetica" if i else "Helvetica-Bold", 10)
                for x, val in zip([36, 279, 406, 550, 640], row):
                    pdf.drawString(x, 465 - 20 * i, str(val)[:38])
            pdf.showPage()
        pdf.save()
        mime = "application/pdf"
    else:
        content = io.StringIO()
        csv.writer(content).writerows(values)
        buf.write(content.getvalue().encode("utf-8-sig"))
        mime = "text/csv"
    return Response(
        buf.getvalue(),
        media_type=mime,
        headers={"Content-Disposition": f'attachment; filename="attendance.{fmt}"'},
    )
