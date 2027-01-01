"""Generazione di relazioni PDF con la sola libreria standard."""

from io import BytesIO
import textwrap
from typing import Any, Dict, List, Optional, Sequence, Tuple

from drawings import color_rgb
from report import Point, build_report_blocks

PDF_CONTENT_TYPE = "application/pdf"
PAGE_WIDTH = 842.0
PAGE_HEIGHT = 595.0
MARGIN = 36.0
BOTTOM = 38.0
BODY_WIDTH = PAGE_WIDTH - 2 * MARGIN
CELL_PADDING = 3.0
STYLES = {
    "organization": (10.0, True, "center", 0.0, 2.0),
    "title": (16.0, True, "center", 0.0, 4.0),
    "subtitle": (10.0, False, "center", 0.0, 12.0),
    "heading": (11.0, True, "left", 10.0, 5.0),
    "subheading": (9.0, True, "left", 7.0, 3.0),
    "body": (8.0, False, "left", 0.0, 4.0),
    "note": (7.5, False, "left", 0.0, 5.0),
}
REPLACEMENTS = {
    "α": "alpha",
    "₀": "0",
    "₁": "1",
    "₂": "2",
    "₃": "3",
    "₄": "4",
    "₅": "5",
    "₆": "6",
    "₇": "7",
    "₈": "8",
    "₉": "9",
    "–": "-",
    "—": "-",
    "−": "-",
    "→": "->",
    "↔": "<->",
    "≤": "<=",
    "≥": ">=",
    "’": "'",
    "“": '"',
    "”": '"',
}


def _normalize(text: Any) -> str:
    normalized = str(text)
    for source, target in REPLACEMENTS.items():
        normalized = normalized.replace(source, target)
    return normalized


def _literal(text: Any) -> bytes:
    data = _normalize(text).encode("cp1252", "replace")
    data = data.replace(b"\\", b"\\\\")
    data = data.replace(b"(", b"\\(").replace(b")", b"\\)")
    return data.replace(b"\r", b" ").replace(b"\n", b" ")


def _text_command(text: Any, x: float, y: float, size: float, bold: bool) -> bytes:
    font = "F2" if bold else "F1"
    header = (
        f"BT /{font} {size:.2f} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm ("
    ).encode("ascii")
    return header + _literal(text) + b") Tj ET"


def _wrap(text: Any, width: float, size: float) -> List[str]:
    normalized = _normalize(text)
    characters = max(1, int(width / (size * 0.6)))
    lines = textwrap.wrap(
        normalized,
        width=characters,
        break_long_words=True,
        break_on_hyphens=False,
    )
    return lines or [""]


def _stream_object(stream: bytes) -> bytes:
    return (
        f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
        + stream
        + b"\nendstream"
    )


def _serialize(pages: Sequence[Sequence[bytes]]) -> bytes:
    objects: Dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: b"",
        3: (
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier "
            b"/Encoding /WinAnsiEncoding >>"
        ),
        4: (
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier-Bold "
            b"/Encoding /WinAnsiEncoding >>"
        ),
    }
    page_ids: List[int] = []
    for commands in pages:
        page_id = len(objects) + 1
        content_id = page_id + 1
        page_ids.append(page_id)
        stream = b"\n".join(commands)
        objects[page_id] = (
            "<< /Type /Page /Parent 2 0 R "
            f"/MediaBox [0 0 {PAGE_WIDTH:.0f} {PAGE_HEIGHT:.0f}] "
            "/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> "
            f"/Contents {content_id} 0 R >>"
        ).encode("ascii")
        objects[content_id] = _stream_object(stream)
    kids = " ".join(f"{page_id} 0 R" for page_id in page_ids)
    objects[2] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>"
    ).encode("ascii")

    output = BytesIO()
    output.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for object_id in range(1, len(objects) + 1):
        offsets.append(output.tell())
        output.write(f"{object_id} 0 obj\n".encode("ascii"))
        output.write(objects[object_id])
        output.write(b"\nendobj\n")
    xref_offset = output.tell()
    output.write(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    output.write(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        output.write(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.write(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("ascii")
    )
    return output.getvalue()


class _PDFBuilder:
    def __init__(self) -> None:
        self.pages: List[List[bytes]] = []
        self.commands: List[bytes] = []
        self.y = PAGE_HEIGHT - MARGIN

    def _new_page(self) -> None:
        if self.commands:
            self.pages.append(self.commands)
        self.commands = []
        self.y = PAGE_HEIGHT - MARGIN

    def _ensure_space(self, height: float) -> None:
        if self.y - height < BOTTOM:
            self._new_page()

    def _add_text(self, text: Any, x: float, y: float, size: float, bold: bool) -> None:
        self.commands.append(_text_command(text, x, y, size, bold))

    def add_paragraph(self, text: str, style: str) -> None:
        size, bold, alignment, before, after = STYLES[style]
        leading = size * 1.25
        lines = _wrap(text, BODY_WIDTH, size)
        required = before + leading * (2 if style in ("heading", "subheading") else 1)
        self._ensure_space(required)
        self.y -= before
        for line in lines:
            self._ensure_space(leading)
            line_width = len(_normalize(line)) * size * 0.6
            x = MARGIN
            if alignment == "center":
                x += (BODY_WIDTH - line_width) / 2
            self._add_text(line, x, self.y - size, size, bold)
            self.y -= leading
        self.y -= after

    def _row_layout(
        self,
        row: Sequence[Any],
        widths: Sequence[float],
        size: float,
    ) -> Tuple[List[List[str]], float, float]:
        leading = size * 1.2
        cells = [
            _wrap(value, width - 2 * CELL_PADDING, size)
            for value, width in zip(row, widths)
        ]
        height = max(len(cell) for cell in cells) * leading + 2 * CELL_PADDING
        return cells, height, leading

    def _draw_row(
        self,
        layout: Tuple[List[List[str]], float, float],
        widths: Sequence[float],
        size: float,
        header: bool,
    ) -> None:
        cells, height, leading = layout
        top = self.y
        bottom = top - height
        if header:
            self.commands.append(
                (
                    f"q 0.85 0.92 0.97 rg {MARGIN:.2f} {bottom:.2f} "
                    f"{sum(widths):.2f} {height:.2f} re f Q"
                ).encode("ascii")
            )
        x = MARGIN
        for lines, width in zip(cells, widths):
            self.commands.append(
                (
                    f"0.65 0.73 0.82 RG 0.40 w {x:.2f} {bottom:.2f} "
                    f"{width:.2f} {height:.2f} re S"
                ).encode("ascii")
            )
            for index, line in enumerate(lines):
                baseline = top - CELL_PADDING - size - index * leading
                self._add_text(line, x + CELL_PADDING, baseline, size, header)
            x += width
        self.y = bottom

    def add_table(self, rows: Sequence[Sequence[Any]], weights: Sequence[int]) -> None:
        if not rows:
            return
        size = 6.4 if len(rows[0]) >= 8 else 7.5
        total = sum(weights)
        widths = [BODY_WIDTH * weight / total for weight in weights]
        header = self._row_layout(rows[0], widths, size)
        first_height = header[1]
        if len(rows) > 1:
            first_height += self._row_layout(rows[1], widths, size)[1]
        self._ensure_space(first_height)
        self._draw_row(header, widths, size, True)
        for row in rows[1:]:
            layout = self._row_layout(row, widths, size)
            if self.y - layout[1] < BOTTOM:
                self._new_page()
                self._draw_row(header, widths, size, True)
            self._draw_row(layout, widths, size, False)
        self.y -= 8.0

    def add_drawing(self, figure: Dict[str, Any]) -> None:
        scale = BODY_WIDTH / float(figure["width"])
        height = float(figure["height"]) * scale
        self._ensure_space(height + 8.0)
        top = self.y
        for primitive in figure["primitives"]:
            red, green, blue = color_rgb(primitive["color"])
            if primitive["kind"] == "line":
                self.commands.append(
                    (
                        f"q {red:.4f} {green:.4f} {blue:.4f} RG "
                        f"{primitive['width'] * scale:.2f} w"
                    ).encode("ascii")
                )
                for index, point in enumerate(primitive["points"]):
                    x = MARGIN + float(point[0]) * scale
                    y = top - float(point[1]) * scale
                    operator = "m" if index == 0 else "l"
                    self.commands.append(f"{x:.2f} {y:.2f} {operator}".encode("ascii"))
                self.commands.append(b"S Q")
                continue
            text = str(primitive["text"])
            size = float(primitive["size"]) * scale
            text_width = len(_normalize(text)) * size * 0.6
            x = MARGIN + float(primitive["x"]) * scale
            if primitive["align"] == "center":
                x -= text_width / 2.0
            elif primitive["align"] == "right":
                x -= text_width
            y = top - float(primitive["y"]) * scale
            self.commands.append(
                f"q {red:.4f} {green:.4f} {blue:.4f} rg".encode("ascii")
            )
            self._add_text(text, x, y, size, bool(primitive["bold"]))
            self.commands.append(b"Q")
        self.y = top - height - 8.0

    def render(self) -> bytes:
        self._new_page()
        total = len(self.pages)
        for index, commands in enumerate(self.pages, start=1):
            footer = f"Pagina {index} di {total}"
            size = 7.0
            width = len(footer) * size * 0.6
            x = MARGIN + (BODY_WIDTH - width) / 2
            commands.append(_text_command(footer, x, 18.0, size, False))
        return _serialize(self.pages)


def create_profile_pdf(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]] = None,
) -> bytes:
    """Crea un PDF multipagina con lo stesso contenuto del DOCX."""
    builder = _PDFBuilder()
    for block in build_report_blocks(result, prismatic_points):
        if block["kind"] == "table":
            builder.add_table(block["rows"], block["widths"])
        elif block["kind"] == "drawing":
            builder.add_drawing(block["figure"])
        else:
            builder.add_paragraph(block["text"], block["style"])
    return builder.render()
