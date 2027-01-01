"""Disegni idraulici condivisi da DOCX e PDF con sola libreria standard."""

from binascii import crc32
from struct import pack
from typing import Any, Dict, List, Optional, Sequence, Tuple
from zlib import compress

from geometry import CrossSection, Point

Figure = Dict[str, Any]
Primitive = Dict[str, Any]

DARK = "172033"
BLUE = "0284C7"
ORANGE = "C2410C"
MUTED = "526175"
GRID = "E5EAF0"
TRACE = "7CC4E8"

FONT = {
    " ": ("00000",) * 7,
    "A": ("01110", "10001", "10001", "11111", "10001", "10001", "10001"),
    "B": ("11110", "10001", "10001", "11110", "10001", "10001", "11110"),
    "C": ("01111", "10000", "10000", "10000", "10000", "10000", "01111"),
    "D": ("11110", "10001", "10001", "10001", "10001", "10001", "11110"),
    "E": ("11111", "10000", "10000", "11110", "10000", "10000", "11111"),
    "F": ("11111", "10000", "10000", "11110", "10000", "10000", "10000"),
    "G": ("01111", "10000", "10000", "10111", "10001", "10001", "01111"),
    "H": ("10001", "10001", "10001", "11111", "10001", "10001", "10001"),
    "I": ("11111", "00100", "00100", "00100", "00100", "00100", "11111"),
    "J": ("00111", "00010", "00010", "00010", "10010", "10010", "01100"),
    "K": ("10001", "10010", "10100", "11000", "10100", "10010", "10001"),
    "L": ("10000", "10000", "10000", "10000", "10000", "10000", "11111"),
    "M": ("10001", "11011", "10101", "10101", "10001", "10001", "10001"),
    "N": ("10001", "11001", "10101", "10011", "10001", "10001", "10001"),
    "O": ("01110", "10001", "10001", "10001", "10001", "10001", "01110"),
    "P": ("11110", "10001", "10001", "11110", "10000", "10000", "10000"),
    "Q": ("01110", "10001", "10001", "10001", "10101", "10010", "01101"),
    "R": ("11110", "10001", "10001", "11110", "10100", "10010", "10001"),
    "S": ("01111", "10000", "10000", "01110", "00001", "00001", "11110"),
    "T": ("11111", "00100", "00100", "00100", "00100", "00100", "00100"),
    "U": ("10001", "10001", "10001", "10001", "10001", "10001", "01110"),
    "V": ("10001", "10001", "10001", "10001", "10001", "01010", "00100"),
    "W": ("10001", "10001", "10001", "10101", "10101", "10101", "01010"),
    "X": ("10001", "10001", "01010", "00100", "01010", "10001", "10001"),
    "Y": ("10001", "10001", "01010", "00100", "00100", "00100", "00100"),
    "Z": ("11111", "00001", "00010", "00100", "01000", "10000", "11111"),
    "0": ("01110", "10001", "10011", "10101", "11001", "10001", "01110"),
    "1": ("00100", "01100", "00100", "00100", "00100", "00100", "01110"),
    "2": ("01110", "10001", "00001", "00010", "00100", "01000", "11111"),
    "3": ("11110", "00001", "00001", "01110", "00001", "00001", "11110"),
    "4": ("00010", "00110", "01010", "10010", "11111", "00010", "00010"),
    "5": ("11111", "10000", "10000", "11110", "00001", "00001", "11110"),
    "6": ("01110", "10000", "10000", "11110", "10001", "10001", "01110"),
    "7": ("11111", "00001", "00010", "00100", "01000", "01000", "01000"),
    "8": ("01110", "10001", "10001", "01110", "10001", "10001", "01110"),
    "9": ("01110", "10001", "10001", "01111", "00001", "00001", "01110"),
    ".": ("00000", "00000", "00000", "00000", "00000", "00110", "00110"),
    ",": ("00000", "00000", "00000", "00000", "00110", "00100", "01000"),
    "-": ("00000", "00000", "00000", "11111", "00000", "00000", "00000"),
    "_": ("00000", "00000", "00000", "00000", "00000", "00000", "11111"),
    ":": ("00000", "00110", "00110", "00000", "00110", "00110", "00000"),
    ";": ("00000", "00110", "00110", "00000", "00110", "00100", "01000"),
    "/": ("00001", "00001", "00010", "00100", "01000", "10000", "10000"),
    "(": ("00010", "00100", "01000", "01000", "01000", "00100", "00010"),
    ")": ("01000", "00100", "00010", "00010", "00010", "00100", "01000"),
    "=": ("00000", "00000", "11111", "00000", "11111", "00000", "00000"),
    "+": ("00000", "00100", "00100", "11111", "00100", "00100", "00000"),
    "<": ("00010", "00100", "01000", "10000", "01000", "00100", "00010"),
    ">": ("01000", "00100", "00010", "00001", "00010", "00100", "01000"),
    "?": ("01110", "10001", "00001", "00010", "00100", "00000", "00100"),
}


def color_rgb(color: str) -> Tuple[float, float, float]:
    value = color.lstrip("#")
    return tuple(int(value[index:index + 2], 16) / 255.0 for index in (0, 2, 4))


def _line(
    points: Sequence[Tuple[float, float]],
    color: str = DARK,
    width: float = 1.0,
) -> Primitive:
    return {
        "kind": "line",
        "points": [(float(x), float(y)) for x, y in points],
        "color": color,
        "width": float(width),
    }


def _text(
    x: float,
    y: float,
    text: str,
    size: int = 10,
    color: str = MUTED,
    align: str = "left",
    bold: bool = False,
) -> Primitive:
    return {
        "kind": "text",
        "x": float(x),
        "y": float(y),
        "text": text,
        "size": size,
        "color": color,
        "align": align,
        "bold": bold,
    }


def _figure(title: str, height: int = 560) -> Figure:
    return {
        "width": 1000,
        "height": height,
        "title": title,
        "primitives": [_text(500, 30, title, 20, DARK, "center", True)],
    }


def _metric(value: Any) -> str:
    return f"{float(value):.3f}"


def _axis(value: float, digits: int) -> str:
    if abs(value) < 0.5 * 10.0 ** (-digits):
        value = 0.0
    return f"{value:.{digits}f}"


def _expanded(minimum: float, maximum: float) -> Tuple[float, float]:
    if maximum - minimum >= 1e-9:
        return minimum, maximum
    return minimum - 0.5, maximum + 0.5


def _add_axes(
    figure: Figure,
    min_x: float,
    max_x: float,
    min_z: float,
    max_z: float,
    x_label: str,
    z_label: str,
    x_digits: int = 3,
    top: int = 90,
    reverse_x: bool = False,
) -> Tuple[Any, Any]:
    min_x, max_x = _expanded(min_x, max_x)
    min_z, max_z = _expanded(min_z, max_z)
    left = 80.0
    right = 960.0
    bottom = float(figure["height"] - 90)
    top = float(top)

    def x_pixel(value: float) -> float:
        if reverse_x:
            return left + (max_x - value) * (right - left) / (max_x - min_x)
        return left + (value - min_x) * (right - left) / (max_x - min_x)

    def y_pixel(value: float) -> float:
        return bottom - (value - min_z) * (bottom - top) / (max_z - min_z)

    for index in range(6):
        fraction = index / 5.0
        x_value = min_x + (max_x - min_x) * fraction
        z_value = min_z + (max_z - min_z) * fraction
        x = x_pixel(x_value)
        y = y_pixel(z_value)
        figure["primitives"].extend(
            [
                _line([(x, top), (x, bottom)], GRID, 1),
                _line([(left, y), (right, y)], GRID, 1),
                _text(x, bottom + 35, _axis(x_value, x_digits), 10, MUTED, "center"),
                _text(left - 10, y + 3, _axis(z_value, 3), 10, MUTED, "right"),
            ]
        )
    figure["primitives"].extend(
        [
            _line([(left, top), (left, bottom), (right, bottom)], MUTED, 1),
            _text(right, figure["height"] - 20, x_label, 10, MUTED, "right"),
            _text(10, top - 20, z_label, 10, MUTED),
        ]
    )
    return x_pixel, y_pixel


def _vertical_double_arrow(
    figure: Figure,
    x: float,
    y_top: float,
    y_bottom: float,
) -> None:
    figure["primitives"].append(_line([(x, y_top), (x, y_bottom)], ORANGE, 2))
    figure["primitives"].extend(
        [
            _line([(x, y_top), (x - 6, y_top + 10)], ORANGE, 2),
            _line([(x, y_top), (x + 6, y_top + 10)], ORANGE, 2),
            _line([(x, y_bottom), (x - 6, y_bottom - 10)], ORANGE, 2),
            _line([(x, y_bottom), (x + 6, y_bottom - 10)], ORANGE, 2),
        ]
    )


def _flow_arrow(figure: Figure, left: float, right: float, y: float) -> None:
    figure["primitives"].extend(
        [
            _line([(left, y), (right, y)], MUTED, 2),
            _line([(right, y), (right - 12, y - 6)], MUTED, 2),
            _line([(right, y), (right - 12, y + 6)], MUTED, 2),
        ]
    )


def _cross_section_figure(
    state: Dict[str, Any],
    points: Sequence[Point],
) -> Figure:
    chainage = float(state["chainage"])
    level = float(state["water_level"])
    section = CrossSection([(float(x), float(z)) for x, z in points])
    geometry = section.geometry(level)
    figure = _figure(f"SEZIONE - PROGRESSIVA {_metric(chainage)} M")
    xs = [float(point[0]) for point in section.points]
    zs = [float(point[1]) for point in section.points]
    x_pixel, y_pixel = _add_axes(
        figure,
        min(xs),
        max(xs),
        min(min(zs), level),
        max(max(zs), level),
        "X (M)",
        "Z (M S.L.M.)",
    )
    terrain = [(x_pixel(x), y_pixel(z)) for x, z in section.points]
    figure["primitives"].append(_line(terrain, DARK, 3))
    for x, y in terrain:
        figure["primitives"].extend(
            [
                _line([(x - 4, y - 4), (x + 4, y + 4)], ORANGE, 2),
                _line([(x - 4, y + 4), (x + 4, y - 4)], ORANGE, 2),
            ]
        )
    for start, end in geometry.surface_spans:
        figure["primitives"].append(
            _line([(x_pixel(start), y_pixel(level)), (x_pixel(end), y_pixel(level))], BLUE, 4)
        )
    bed_points = [point for point in section.points if point[1] == section.bed_level]
    bed_x = sum(float(point[0]) for point in bed_points) / len(bed_points)
    arrow_x = x_pixel(bed_x)
    water_y = y_pixel(level)
    bed_y = y_pixel(section.bed_level)
    _vertical_double_arrow(figure, arrow_x, water_y, bed_y)
    label_x = arrow_x + 20 if arrow_x < 700 else arrow_x - 20
    alignment = "left" if arrow_x < 700 else "right"
    label_y = (water_y + bed_y) / 2.0 - 8.0
    figure["primitives"].extend(
        [
            _text(960, 62, f"PELO LIBERO H = {_metric(level)} M S.L.M.", 10, BLUE, "right"),
            _text(
                label_x,
                label_y,
                f"H-Z_FONDO = {_metric(level - section.bed_level)} M",
                10,
                ORANGE,
                alignment,
                True,
            ),
        ]
    )
    return figure


def _longitudinal_figure(states: Sequence[Dict[str, Any]]) -> Figure:
    ordered = sorted(states, key=lambda state: float(state["chainage"]), reverse=True)
    figure = _figure("PROFILO LONGITUDINALE - DA MONTE A VALLE")
    chainages = [float(state["chainage"]) for state in ordered]
    elevations = [
        float(state[field])
        for state in ordered
        for field in ("bed_level", "water_level")
    ]
    x_pixel, y_pixel = _add_axes(
        figure,
        min(chainages),
        max(chainages),
        min(elevations),
        max(elevations),
        "PROGRESSIVA X (M)",
        "QUOTA Z (M S.L.M.)",
        3,
        105,
        reverse_x=True,
    )
    for state in ordered:
        x = x_pixel(float(state["chainage"]))
        figure["primitives"].append(
            _line(
                [
                    (x, y_pixel(float(state["bed_level"]))),
                    (x, y_pixel(float(state["water_level"]))),
                ],
                TRACE,
                1,
            )
        )
    for field, color, width in (("bed_level", DARK, 3), ("water_level", BLUE, 4)):
        points = [
            (x_pixel(float(state["chainage"])), y_pixel(float(state[field])))
            for state in ordered
        ]
        figure["primitives"].append(_line(points, color, width))
    figure["primitives"].extend(
        [
            _text(80, 75, "MONTE", 10, MUTED),
            _text(960, 75, "VALLE", 10, MUTED, "right"),
            _text(500, 58, "SENSO DEL MOTO", 10, MUTED, "center"),
        ]
    )
    _flow_arrow(figure, 400, 600, 78)
    return figure


def _trace_figures(states: Sequence[Dict[str, Any]]) -> List[Figure]:
    ordered = sorted(states, key=lambda state: float(state["chainage"]), reverse=True)
    figures: List[Figure] = []
    chunk_size = 8
    for start in range(0, len(ordered), chunk_size):
        chunk = ordered[start:start + chunk_size]
        end = start + len(chunk)
        figure = _figure(
            f"TRACCIATO E PROGRESSIVE - SEZIONI {start + 1}-{end}",
            320,
        )
        chainages = [float(state["chainage"]) for state in chunk]
        minimum = min(chainages)
        maximum = max(chainages)
        for index, state in enumerate(chunk):
            chainage = float(state["chainage"])
            if maximum - minimum < 1e-9:
                x = 500.0
            else:
                x = 920.0 - (chainage - minimum) * 840.0 / (maximum - minimum)
            label_y = 115 if index % 2 == 0 else 255
            figure["primitives"].extend(
                [
                    _line([(x, 135), (x, 205)], BLUE, 2),
                    _line([(x - 8, 145), (x + 8, 125)], DARK, 2),
                    _line([(x, 135 if label_y < 200 else 205), (x, label_y + 5)], TRACE, 1),
                    _text(x, label_y, f"PROG. {_metric(chainage)} M", 10, DARK, "center"),
                ]
            )
        figure["primitives"].extend(
            [
                _line([(80, 170), (920, 170)], DARK, 3),
                _text(80, 80, "MONTE", 10, MUTED),
                _text(920, 80, "VALLE", 10, MUTED, "right"),
                _text(500, 295, "SEZIONI ORDINATE DA MONTE A VALLE", 10, MUTED, "center"),
            ]
        )
        _flow_arrow(figure, 400, 600, 82)
        figures.append(figure)
    return figures


def build_hydraulic_drawings(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]] = None,
) -> List[Figure]:
    """Prepara sezioni, profilo longitudinale e tracce da monte a valle."""
    states = result.get("profile") or []
    if not states:
        raise ValueError("Calcola il profilo prima di generare i disegni")
    if result["profile_mode"] == "variable":
        metadata = {
            float(section["chainage"]): section
            for section in result.get("input_sections", [])
        }

        def points_for(state: Dict[str, Any]) -> Sequence[Point]:
            chainage = float(state["chainage"])
            if chainage not in metadata:
                raise ValueError(f"Geometria mancante per la progressiva {chainage:g}")
            return metadata[chainage]["points"]

    else:
        base_points = prismatic_points or result.get("points")
        if not base_points:
            raise ValueError("Servono i punti della sezione prismatica per i disegni")
        bed_slope = float(result.get("bed_slope", 0.0))

        def points_for(state: Dict[str, Any]) -> Sequence[Point]:
            shift = bed_slope * float(state["chainage"])
            return [(float(x), float(z) + shift) for x, z in base_points]

    ordered = sorted(states, key=lambda state: float(state["chainage"]), reverse=True)
    figures = [
        _cross_section_figure(state, points_for(state))
        for state in ordered
    ]
    figures.append(_longitudinal_figure(states))
    figures.extend(_trace_figures(states))
    return figures


def figure_text(figure: Figure) -> str:
    return "\n".join(
        primitive["text"]
        for primitive in figure["primitives"]
        if primitive["kind"] == "text"
    )


def _pixel(
    pixels: bytearray,
    width: int,
    height: int,
    x: int,
    y: int,
    color: Tuple[int, int, int],
) -> None:
    if 0 <= x < width and 0 <= y < height:
        offset = (y * width + x) * 3
        pixels[offset:offset + 3] = bytes(color)


def _rectangle(
    pixels: bytearray,
    width: int,
    height: int,
    x: int,
    y: int,
    rectangle_width: int,
    rectangle_height: int,
    color: Tuple[int, int, int],
) -> None:
    for row in range(y, y + rectangle_height):
        for column in range(x, x + rectangle_width):
            _pixel(pixels, width, height, column, row, color)


def _draw_line(
    pixels: bytearray,
    width: int,
    height: int,
    primitive: Primitive,
) -> None:
    color = tuple(round(channel * 255) for channel in color_rgb(primitive["color"]))
    thickness = max(1, int(round(primitive["width"])))
    radius = thickness // 2
    points = primitive["points"]
    for first, second in zip(points, points[1:]):
        x0 = int(round(first[0]))
        y0 = int(round(first[1]))
        x1 = int(round(second[0]))
        y1 = int(round(second[1]))
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        error = dx + dy
        while True:
            for offset_x in range(-radius, radius + 1):
                for offset_y in range(-radius, radius + 1):
                    _pixel(pixels, width, height, x0 + offset_x, y0 + offset_y, color)
            if x0 == x1 and y0 == y1:
                break
            doubled = 2 * error
            if doubled >= dy:
                error += dy
                x0 += sx
            if doubled <= dx:
                error += dx
                y0 += sy


def _draw_text(
    pixels: bytearray,
    width: int,
    height: int,
    primitive: Primitive,
) -> None:
    size = int(primitive["size"])
    scale = size // 10
    if scale < 1 or size != scale * 10:
        raise ValueError("La dimensione del testo deve essere un multiplo di 10")
    text = str(primitive["text"]).upper()
    text_width = len(text) * 6 * scale
    x = float(primitive["x"])
    if primitive["align"] == "center":
        x -= text_width / 2.0
    elif primitive["align"] == "right":
        x -= text_width
    cursor = int(round(x))
    top = int(round(float(primitive["y"]))) - 7 * scale
    color = tuple(round(channel * 255) for channel in color_rgb(primitive["color"]))
    for character in text:
        glyph = FONT.get(character, FONT["?"])
        for row, pattern in enumerate(glyph):
            for column, bit in enumerate(pattern):
                if bit == "1":
                    _rectangle(
                        pixels,
                        width,
                        height,
                        cursor + column * scale,
                        top + row * scale,
                        scale,
                        scale,
                        color,
                    )
        cursor += 6 * scale


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return (
        pack(">I", len(data))
        + kind
        + data
        + pack(">I", crc32(kind + data) & 0xFFFFFFFF)
    )


def render_png(figure: Figure) -> bytes:
    """Rasterizza una figura in un PNG RGB senza librerie esterne."""
    width = int(figure["width"])
    height = int(figure["height"])
    pixels = bytearray(b"\xFF") * (width * height * 3)
    for primitive in figure["primitives"]:
        if primitive["kind"] == "line":
            _draw_line(pixels, width, height, primitive)
        elif primitive["kind"] == "text":
            _draw_text(pixels, width, height, primitive)
    stride = width * 3
    raw = bytearray()
    for row in range(height):
        raw.append(0)
        raw.extend(pixels[row * stride:(row + 1) * stride])
    header = pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )
