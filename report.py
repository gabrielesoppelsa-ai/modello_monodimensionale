"""Contenuto delle relazioni e generazione DOCX con sola libreria standard."""

from io import BytesIO
from typing import Any, Dict, List, Optional, Sequence
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

from drawings import build_hydraulic_drawings, render_png

DOCX_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
)
Point = Sequence[float]


def _paragraph(
    text: Any,
    bold: bool = False,
    size: int = 20,
    alignment: Optional[str] = None,
    before: int = 0,
    after: int = 120,
) -> str:
    properties = [f'<w:spacing w:before="{before}" w:after="{after}"/>']
    if alignment:
        properties.append(f'<w:jc w:val="{alignment}"/>')
    run_properties = ['<w:rFonts w:ascii="Arial" w:hAnsi="Arial"/>']
    if bold:
        run_properties.append("<w:b/>")
    run_properties.append(f'<w:sz w:val="{size}"/>')
    return (
        f"<w:p><w:pPr>{''.join(properties)}</w:pPr>"
        f"<w:r><w:rPr>{''.join(run_properties)}</w:rPr>"
        f'<w:t xml:space="preserve">{escape(str(text))}</w:t></w:r></w:p>'
    )


def _table(rows: Sequence[Sequence[Any]], widths: Sequence[int]) -> str:
    parts = [
        "<w:tbl><w:tblPr>",
        f'<w:tblW w:w="{sum(widths)}" w:type="dxa"/>',
        "<w:tblBorders>",
        '<w:top w:val="single" w:sz="4" w:color="B7C3D0"/>',
        '<w:left w:val="single" w:sz="4" w:color="B7C3D0"/>',
        '<w:bottom w:val="single" w:sz="4" w:color="B7C3D0"/>',
        '<w:right w:val="single" w:sz="4" w:color="B7C3D0"/>',
        '<w:insideH w:val="single" w:sz="4" w:color="B7C3D0"/>',
        '<w:insideV w:val="single" w:sz="4" w:color="B7C3D0"/>',
        "</w:tblBorders>",
        '<w:tblLayout w:type="fixed"/>',
        "<w:tblCellMar>",
        '<w:top w:w="80" w:type="dxa"/>',
        '<w:left w:w="80" w:type="dxa"/>',
        '<w:bottom w:w="80" w:type="dxa"/>',
        '<w:right w:w="80" w:type="dxa"/>',
        "</w:tblCellMar></w:tblPr><w:tblGrid>",
    ]
    parts.extend(f'<w:gridCol w:w="{width}"/>' for width in widths)
    parts.append("</w:tblGrid>")
    for row_index, row in enumerate(rows):
        if len(row) != len(widths):
            raise ValueError("Il numero di colonne della tabella non è valido")
        parts.append("<w:tr>")
        if row_index == 0:
            parts.append("<w:trPr><w:tblHeader/></w:trPr>")
        for value, width in zip(row, widths):
            shading = '<w:shd w:fill="D9EAF7"/>' if row_index == 0 else ""
            parts.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>'
                f"{shading}</w:tcPr>"
            )
            parts.append(_paragraph(value, bold=row_index == 0, size=18, after=0))
            parts.append("</w:tc>")
        parts.append("</w:tr>")
    parts.append("</w:tbl>")
    return "".join(parts)


def _metric(value: Any) -> str:
    return f"{float(value):.3f}"


def _number(value: Any) -> str:
    return f"{float(value):.6f}"


def _coefficient(value: Any) -> str:
    return f"{float(value):.9f}"


def _roughness(result: Dict[str, Any]) -> Sequence[str]:
    if result["roughness_system"] == "strickler":
        return "Gauckler–Strickler K_s", "m^(1/3)/s"
    return "Manning n", "s/m^(1/3)"


def _paragraph_block(text: str, style: str) -> Dict[str, Any]:
    return {"kind": "paragraph", "text": text, "style": style}


def _table_block(rows: Sequence[Sequence[Any]], widths: Sequence[int]) -> Dict[str, Any]:
    return {"kind": "table", "rows": rows, "widths": widths}


def _points_rows(points: Sequence[Point]) -> List[List[Any]]:
    rows: List[List[Any]] = [["Punto (adim.)", "Ascissa x (m)", "Quota z (m)"]]
    rows.extend(
        [str(index), _metric(point[0]), _metric(point[1])]
        for index, point in enumerate(points, start=1)
    )
    return rows


def _general_rows(result: Dict[str, Any]) -> List[List[Any]]:
    supercritical = result.get("flow_regime", "subcritical") == "supercritical"
    boundary_key = "upstream_level" if supercritical else "downstream_level"
    boundary_label = (
        "Quota del pelo libero a monte (assegnata)"
        if supercritical
        else "Quota del pelo libero a valle (assegnata)"
    )
    rows: List[List[Any]] = [
        ["Grandezza", "Valore", "Unità"],
        ["Portata Q", _metric(result["discharge"]), "m³/s"],
        [
            "Regime del profilo",
            "Supercritico" if supercritical else "Subcritico",
            "adim.",
        ],
        [
            "Direzione di calcolo",
            "Da monte a valle" if supercritical else "Da valle a monte",
            "adim.",
        ],
        [boundary_label, _metric(result[boundary_key]), "m"],
    ]
    if "downstream_chainage" in result:
        rows.extend(
            [
                [
                    "Progressiva della sezione di valle",
                    _metric(result["downstream_chainage"]),
                    "m",
                ],
                [
                    "Progressiva della sezione di monte",
                    _metric(result["upstream_chainage"]),
                    "m",
                ],
            ]
        )
    rows.extend(
        [
            ["Lunghezza del canale", _metric(result["length"]), "m"],
            ["Numero di tratti", str(result["reach_count"]), "adim."],
        ]
    )
    if "bed_slope" in result:
        rows.append(
            ["Pendenza del fondo i₀", _coefficient(result["bed_slope"]), "adim."]
        )
    rows.extend(
        [
            ["Coefficiente di energia α", _number(result["alpha"]), "adim."],
            [
                "Errore massimo sul bilancio dell'energia",
                f'{float(result["max_energy_residual"]):.3e}',
                "m",
            ],
        ]
    )
    return rows


def _result_rows(result: Dict[str, Any]) -> List[List[Any]]:
    rows: List[List[Any]] = [[
        "Progressiva (m)",
        "Fondo (m)",
        "Pelo libero (m)",
        "Profondità (m)",
        "Velocità (m/s)",
        "Froude (adim.)",
        "S_f (adim.)",
        "K_s,eq (m^(1/3)/s)",
    ]]
    for state in reversed(result["profile"]):
        rows.append([
            _metric(state["chainage"]),
            _metric(state["bed_level"]),
            _metric(state["water_level"]),
            _metric(state["depth"]),
            _metric(state["velocity"]),
            _number(state["froude"]),
            _coefficient(state["friction_slope"]),
            _coefficient(state["equivalent_strickler_k"]),
        ])
    return rows


def _input_blocks(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]],
) -> List[Dict[str, Any]]:
    roughness, unit = _roughness(result)
    blocks: List[Dict[str, Any]] = []
    if result["profile_mode"] == "variable":
        for section in reversed(result.get("input_sections", [])):
            blocks.append(
                _paragraph_block(
                    f'Progressiva {_metric(section["chainage"])} m',
                    "subheading",
                )
            )
            blocks.append(_table_block(_points_rows(section["points"]), [2500, 5000, 5000]))
            coefficients = ", ".join(
                _coefficient(value) for value in section["roughness_values"]
            )
            blocks.append(
                _paragraph_block(
                    f"Coefficienti {roughness} [{unit}]: {coefficients}",
                    "body",
                )
            )
        return blocks
    blocks.append(_paragraph_block("Sezione trasversale", "subheading"))
    blocks.append(_table_block(_points_rows(prismatic_points or []), [2500, 5000, 5000]))
    coefficients = ", ".join(
        _coefficient(value) for value in result.get("roughness_values", [])
    )
    blocks.append(
        _paragraph_block(
            f"Coefficienti {roughness} [{unit}]: {coefficients}",
            "body",
        )
    )
    return blocks


def build_report_blocks(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]] = None,
) -> List[Dict[str, Any]]:
    """Prepara lo stesso contenuto formattato per DOCX e PDF."""
    if not result.get("profile"):
        raise ValueError("Calcola il profilo prima di generare la relazione")
    if prismatic_points is None and result["profile_mode"] == "prismatic":
        prismatic_points = result.get("points")
    mode = (
        "Sezioni variabili lungo il canale"
        if result["profile_mode"] == "variable"
        else "Canale prismatico"
    )
    supercritical = result.get("flow_regime", "subcritical") == "supercritical"
    subtitle = (
        "Profilo supercritico – Metodo Standard Step"
        if supercritical
        else "Profilo di rigurgito – Metodo Standard Step"
    )
    direction_note = (
        "Il calcolo parte dal livello assegnato a monte e procede da monte "
        "verso valle; la tabella è presentata nello stesso ordine."
        if supercritical
        else "Le progressive di calcolo crescono da valle verso monte; "
        "la tabella è presentata da monte a valle solo per rappresentazione."
    )
    limits_note = (
        "Sono considerati soltanto profili supercritici con un unico livello "
        "critico. I risalti idraulici, le perdite localizzate, le opere "
        "idrauliche e le esondazioni sono esclusi; se serve una transizione "
        "attraverso il flusso critico, il calcolo si interrompe."
        if supercritical
        else "Sono considerati soltanto profili subcritici con un unico "
        "livello critico. Non sono incluse perdite localizzate, opere "
        "idrauliche ed esondazioni."
    )
    roughness, unit = _roughness(result)
    blocks = [
        _paragraph_block("Modello monodimensionale", "organization"),
        _paragraph_block("Relazione di calcolo idraulico", "title"),
        _paragraph_block(subtitle, "subtitle"),
        _paragraph_block("1. Dati generali", "heading"),
        _paragraph_block(f"Modalità: {mode}", "body"),
        _paragraph_block(f"Sistema di scabrezza: {roughness} [{unit}]", "body"),
        _table_block(_general_rows(result), [6000, 4500, 3800]),
        _paragraph_block("2. Dati inseriti", "heading"),
    ]
    blocks.extend(_input_blocks(result, prismatic_points))
    blocks.extend(
        [
            _paragraph_block("3. Risultati del profilo", "heading"),
            _paragraph_block(
                "Tabella ordinata da monte a valle. Portata, coordinate, distanze, "
                "quote e velocità sono riportate con tre cifre decimali.",
                "note",
            ),
            _table_block(
                _result_rows(result),
                [1700, 1600, 1900, 1900, 1700, 1200, 2000, 2300],
            ),
            _paragraph_block("4. Metodo e limiti", "heading"),
            _paragraph_block(
                "Il profilo è calcolato con il metodo Standard Step considerando "
                "soltanto le perdite distribuite per attrito. La scabrezza "
                "equivalente è calcolata con la formulazione di Einstein–Banks.",
                "body",
            ),
            _paragraph_block(direction_note, "body"),
            _paragraph_block(
                "Le pendenze sono grandezze adimensionali, espresse numericamente "
                "come rapporto m/m.",
                "body",
            ),
            _paragraph_block(limits_note, "body"),
            _paragraph_block(
                "Per le sezioni variabili il calcolo è effettuato soltanto "
                "nelle sezioni inserite, senza interpolazioni aggiuntive.",
                "body",
            ),
        ]
    )
    blocks.extend(
        [
            _paragraph_block("5. Disegni idraulici", "heading"),
            _paragraph_block(
                "Sezioni, profilo longitudinale e tracce sono ordinati da monte "
                "a valle, da sinistra a destra. Nei disegni delle sezioni, "
                "H-z_fondo è la profondità dal punto più basso del fondo, in metri.",
                "note",
            ),
        ]
    )
    for figure in build_hydraulic_drawings(result, prismatic_points):
        blocks.append({"kind": "drawing", "figure": figure})
    return blocks


DOCX_IMAGE_WIDTH = 8890000


def _drawing_xml(relationship_id: str, figure: Dict[str, Any], document_id: int) -> str:
    width = DOCX_IMAGE_WIDTH
    height = round(width * int(figure["height"]) / int(figure["width"]))
    title = escape(figure["title"], {'"': "&quot;"})
    return (
        '<w:p><w:pPr><w:jc w:val="center"/><w:spacing w:after="120"/></w:pPr>'
        '<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0">'
        f'<wp:extent cx="{width}" cy="{height}"/>'
        '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:docPr id="{document_id}" name="{title}"/>'
        '<wp:cNvGraphicFramePr><a:graphicFrameLocks noChangeAspect="1"/>'
        '</wp:cNvGraphicFramePr>'
        '<a:graphic><a:graphicData '
        'uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic><pic:nvPicPr>'
        f'<pic:cNvPr id="{document_id}" name="{title}"/><pic:cNvPicPr/>'
        '</pic:nvPicPr><pic:blipFill>'
        f'<a:blip r:embed="{relationship_id}"/><a:stretch><a:fillRect/></a:stretch>'
        '</pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/>'
        f'<a:ext cx="{width}" cy="{height}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr>'
        '</pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'
    )


def _document_xml(
    blocks: Sequence[Dict[str, Any]],
    relationship_by_index: Dict[int, str],
) -> bytes:
    styles = {
        "organization": {"bold": True, "size": 24, "alignment": "center"},
        "title": {"bold": True, "size": 32, "alignment": "center"},
        "subtitle": {"size": 24, "alignment": "center", "after": 240},
        "heading": {"bold": True, "size": 24, "before": 240},
        "subheading": {"bold": True, "size": 20, "before": 120},
        "body": {"size": 20},
        "note": {"size": 18},
    }
    body: List[str] = []
    for index, block in enumerate(blocks):
        if block["kind"] == "table":
            body.append(_table(block["rows"], block["widths"]))
        elif block["kind"] == "drawing":
            body.append(
                _drawing_xml(
                    relationship_by_index[index],
                    block["figure"],
                    index + 1,
                )
            )
        else:
            body.append(_paragraph(block["text"], **styles[block["style"]]))
    body.extend(
        [
            '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>',
            '<w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" '
            'w:header="360" w:footer="360" w:gutter="0"/></w:sectPr>',
        ]
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<w:body>'
        + "".join(body)
        + "</w:body></w:document>"
    )
    return xml.encode("utf-8")


def create_profile_docx(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]] = None,
) -> bytes:
    """Crea un DOCX del profilo verificato, ordinato da monte a valle."""
    blocks = build_report_blocks(result, prismatic_points)
    images: List[Dict[str, Any]] = []
    relationship_by_index: Dict[int, str] = {}
    for index, block in enumerate(blocks):
        if block["kind"] != "drawing":
            continue
        relationship_id = f"rId{len(images) + 2}"
        relationship_by_index[index] = relationship_id
        images.append(
            {
                "relationship_id": relationship_id,
                "filename": f"figure-{len(images) + 1}.png",
                "data": render_png(block["figure"]),
            }
        )
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Default Extension="png" ContentType="image/png"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""
    root_relationships = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
    image_relationships = "".join(
        f'<Relationship Id="{image["relationship_id"]}" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" '
        f'Target="media/{image["filename"]}"/>'
        for image in images
    )
    document_relationships = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships '
        'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
        'Target="styles.xml"/>'
        + image_relationships
        + '</Relationships>'
    )
    styles = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
<w:docDefaults><w:rPrDefault><w:rPr>
<w:rFonts w:ascii="Arial" w:hAnsi="Arial"/><w:sz w:val="20"/>
</w:rPr></w:rPrDefault></w:docDefaults>
<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>
</w:styles>"""
    output = BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_relationships)
        archive.writestr(
            "word/document.xml",
            _document_xml(blocks, relationship_by_index),
        )
        archive.writestr("word/_rels/document.xml.rels", document_relationships)
        archive.writestr("word/styles.xml", styles)
        for image in images:
            archive.writestr(f'word/media/{image["filename"]}', image["data"])
    return output.getvalue()
