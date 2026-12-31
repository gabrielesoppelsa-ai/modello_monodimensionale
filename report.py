"""Generazione di relazioni DOCX con la sola libreria standard."""

from io import BytesIO
from typing import Any, Dict, List, Optional, Sequence
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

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
    properties = [
        f'<w:spacing w:before="{before}" w:after="{after}"/>'
    ]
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
            shading = (
                '<w:shd w:fill="D9EAF7"/>' if row_index == 0 else ""
            )
            parts.append(
                f'<w:tc><w:tcPr><w:tcW w:w="{width}" w:type="dxa"/>'
                f"{shading}</w:tcPr>"
            )
            parts.append(
                _paragraph(value, bold=row_index == 0, size=18, after=0)
            )
            parts.append("</w:tc>")
        parts.append("</w:tr>")
    parts.append("</w:tbl>")
    return "".join(parts)


def _number(value: Any) -> str:
    return f"{float(value):.6f}"


def _coefficient(value: Any) -> str:
    return f"{float(value):.9f}"


def _points_table(points: Sequence[Point]) -> str:
    rows: List[List[Any]] = [["Punto", "x (m)", "z (m)"]]
    rows.extend(
        [str(index), _number(point[0]), _number(point[1])]
        for index, point in enumerate(points, start=1)
    )
    return _table(rows, [1800, 4000, 4000])


def _general_rows(result: Dict[str, Any]) -> List[List[Any]]:
    mode = (
        "Sezioni variabili lungo il canale"
        if result["profile_mode"] == "variable"
        else "Canale prismatico"
    )
    roughness = (
        "Gauckler–Strickler K_s"
        if result["roughness_system"] == "strickler"
        else "Manning n"
    )
    rows = [
        ["Parametro", "Valore"],
        ["Modalità", mode],
        ["Portata Q (m³/s)", _number(result["discharge"])],
        ["Quota pelo libero a valle (m)", _number(result["downstream_level"])],
        ["Lunghezza del canale (m)", _number(result["length"])],
        ["Numero di tratti", str(result["reach_count"])],
        ["Coefficiente di energia α", _number(result["alpha"])],
        ["Sistema di scabrezza", roughness],
        [
            "Errore massimo sul bilancio dell'energia (m)",
            f'{float(result["max_energy_residual"]):.3e}',
        ],
    ]
    if "bed_slope" in result:
        rows.insert(
            6,
            ["Pendenza del fondo i₀ (m/m)", _coefficient(result["bed_slope"])],
        )
    if "downstream_chainage" in result:
        rows.insert(
            3,
            ["Progressiva a valle (m)", _number(result["downstream_chainage"])],
        )
        rows.insert(
            4,
            ["Progressiva a monte (m)", _number(result["upstream_chainage"])],
        )
    return rows


def _input_paragraphs(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]],
) -> List[str]:
    parts = [_paragraph("2. Dati inseriti", bold=True, size=24, before=240)]
    roughness = (
        "Gauckler–Strickler K_s"
        if result["roughness_system"] == "strickler"
        else "Manning n"
    )
    if result["profile_mode"] == "variable":
        sections = reversed(result.get("input_sections", []))
        for section in sections:
            parts.append(
                _paragraph(
                    f'Progressiva {_number(section["chainage"])} m',
                    bold=True,
                    before=120,
                )
            )
            parts.append(_points_table(section["points"]))
            coefficients = ", ".join(
                _coefficient(value) for value in section["roughness_values"]
            )
            parts.append(
                _paragraph(f"Coefficienti {roughness}: {coefficients}")
            )
        return parts
    parts.append(_paragraph("Punti della sezione trasversale"))
    parts.append(_points_table(prismatic_points or []))
    coefficients = ", ".join(
        _coefficient(value) for value in result.get("roughness_values", [])
    )
    parts.append(_paragraph(f"Coefficienti {roughness}: {coefficients}"))
    return parts


def _document_xml(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]],
) -> bytes:
    body = [
        _paragraph("Modello monodimensionale", bold=True, size=24, alignment="center"),
        _paragraph(
            "Relazione di calcolo idraulico",
            bold=True,
            size=32,
            alignment="center",
        ),
        _paragraph(
            "Profilo di rigurgito – Metodo Standard Step",
            size=24,
            alignment="center",
            after=240,
        ),
        _paragraph("1. Dati generali", bold=True, size=24),
        _table(_general_rows(result), [5000, 9300]),
    ]
    body.extend(_input_paragraphs(result, prismatic_points))
    body.extend(
        [
            _paragraph("3. Risultati del profilo", bold=True, size=24, before=240),
            _paragraph(
                "La tabella è ordinata da monte a valle, come nella maschera."
            ),
        ]
    )
    rows: List[List[Any]] = [[
        "Progressiva",
        "Fondo",
        "Pelo libero",
        "Profondità",
        "Velocità",
        "Froude",
        "S_f",
        "K_s,eq",
    ]]
    for state in reversed(result["profile"]):
        rows.append([
            _number(state["chainage"]),
            _number(state["bed_level"]),
            _number(state["water_level"]),
            _number(state["depth"]),
            _number(state["velocity"]),
            _number(state["froude"]),
            _coefficient(state["friction_slope"]),
            _coefficient(state["equivalent_strickler_k"]),
        ])
    body.append(
        _table(rows, [1700, 1600, 1900, 1900, 1700, 1200, 2000, 2300])
    )
    body.extend(
        [
            _paragraph(
                "Unità: progressive e quote in m; velocità in m/s; "
                "S_f in m/m; K_s,eq in m^(1/3)/s."
            ),
            _paragraph("4. Metodo e limiti", bold=True, size=24, before=240),
            _paragraph(
                "Il profilo è calcolato con il metodo Standard Step considerando "
                "soltanto le perdite distribuite per attrito. La scabrezza "
                "equivalente è calcolata con la formulazione di Einstein–Banks."
            ),
            _paragraph(
                "Le progressive di calcolo crescono da valle verso monte; "
                "la tabella è presentata da monte a valle solo per rappresentazione."
            ),
            _paragraph(
                "Sono considerati soltanto profili subcritici con un unico "
                "livello critico. Non sono incluse perdite localizzate, opere "
                "idrauliche ed esondazioni."
            ),
            _paragraph(
                "Per le sezioni variabili il calcolo è effettuato soltanto "
                "nelle sezioni inserite, senza interpolazioni aggiuntive."
            ),
            '<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/>',
            '<w:pgMar w:top="720" w:right="720" w:bottom="720" w:left="720" '
            'w:header="360" w:footer="360" w:gutter="0"/></w:sectPr>',
        ]
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/'
        'wordprocessingml/2006/main"><w:body>'
        + "".join(body)
        + "</w:body></w:document>"
    )
    return xml.encode("utf-8")


def create_profile_docx(
    result: Dict[str, Any],
    prismatic_points: Optional[Sequence[Point]] = None,
) -> bytes:
    """Crea un DOCX del profilo verificato, ordinato da monte a valle."""
    if not result.get("profile"):
        raise ValueError("Calcola il profilo prima di generare la relazione")
    content_types = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""
    root_relationships = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""
    document_relationships = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>
</Relationships>"""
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
        archive.writestr("word/document.xml", _document_xml(result, prismatic_points))
        archive.writestr("word/_rels/document.xml.rels", document_relationships)
        archive.writestr("word/styles.xml", styles)
    return output.getvalue()
