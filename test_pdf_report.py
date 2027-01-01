import re
import unittest

from maschera import parse_points
from pdf_report import create_profile_pdf
from report import build_report_blocks
from test_report import POINTS_TEXT, prismatic_result, variable_result


def pdf_streams(data):
    streams = []
    position = 0
    while True:
        position = data.find(b"stream\n", position)
        if position < 0:
            return streams
        header_start = data.rfind(b"<<", 0, position)
        header = data[header_start:position]
        length = int(header.split(b"/Length ")[1].split()[0])
        start = position + len(b"stream\n")
        end = start + length
        if data[end:end + len(b"\nendstream")] != b"\nendstream":
            raise AssertionError("Terminatore del flusso PDF non valido")
        streams.append(data[start:end])
        position = end + len(b"\nendstream")


def validate_pdf(data):
    if not data.startswith(b"%PDF-1.4\n") or not data.endswith(b"%%EOF\n"):
        raise AssertionError("Intestazione o finale PDF non valido")
    startxref = data.rfind(b"startxref\n")
    if startxref < 0:
        raise AssertionError("startxref mancante")
    xref_offset = int(data[startxref + len(b"startxref\n"):].splitlines()[0])
    if data[xref_offset:xref_offset + 4] != b"xref":
        raise AssertionError("Offset xref non valido")
    lines = data[xref_offset:].splitlines()
    count = int(lines[1].split()[1])
    entries = lines[2:2 + count]
    if len(entries) != count:
        raise AssertionError("Numero di voci xref non valido")
    for object_id in range(1, count):
        offset = int(entries[object_id][:10])
        expected = f"{object_id} 0 obj\n".encode("ascii")
        if not data[offset:].startswith(expected):
            raise AssertionError(f"Offset dell'oggetto {object_id} non valido")
    streams = pdf_streams(data)
    page_count = len(re.findall(rb"/Type /Page\b", data))
    if len(streams) != page_count:
        raise AssertionError("Numero di flussi e pagine non coerente")
    return streams, page_count


def stream_text(stream):
    return (
        stream.decode("cp1252")
        .replace(r"\(", "(")
        .replace(r"\)", ")")
    )


class TestReportPdf(unittest.TestCase):
    def test_pdf_variabile_valido_con_valori_e_unita(self):
        data = create_profile_pdf(variable_result())
        streams, page_count = validate_pdf(data)
        self.assertGreaterEqual(page_count, 2)
        text = "\n".join(stream_text(stream) for stream in streams)
        self.assertIn("Relazione di calcolo idraulico", text)
        self.assertIn("Sezioni variabili lungo il canale", text)
        self.assertIn("10.000", text)
        self.assertIn("1000.000", text)
        self.assertIn("2.637", text)
        self.assertIn("2.137", text)
        self.assertIn("0.583", text)
        self.assertIn("0.149467", text)
        self.assertIn("31.740644652", text)
        self.assertIn("Velocit", text)
        self.assertIn("m/s", text)
        self.assertIn("Froude (adim.)", text)
        self.assertIn("S_f (adim.)", text)
        self.assertIn("Punto (adim.)", text)
        self.assertIn("m^", text)
        self.assertIn(f"Pagina 1 di {page_count}", text)
        self.assertIn(f"Pagina {page_count} di {page_count}", text)

    def test_pdf_prismatico_multipagina_ripetizione_intestazioni(self):
        result = prismatic_result()
        data = create_profile_pdf(result, parse_points(POINTS_TEXT))
        streams, page_count = validate_pdf(data)
        self.assertGreaterEqual(page_count, 2)
        text = "\n".join(stream_text(stream) for stream in streams)
        self.assertIn("Canale prismatico", text)
        self.assertIn("2.628", text)
        self.assertIn("2.128", text)
        self.assertIn("0.530", text)
        self.assertIn("-5.500", text)
        self.assertIn("0.000500000", text)
        result_header = "Progressiva (m)"
        self.assertGreaterEqual(text.count(result_header), 2)
        blocks = build_report_blocks(result, parse_points(POINTS_TEXT))
        result_table = [block for block in blocks if block["kind"] == "table"][-1]
        self.assertEqual(len(result_table["rows"]), 22)
        self.assertEqual(result_table["rows"][1][0], "1000.000")
        self.assertEqual(result_table["rows"][-1][0], "0.000")

    def test_pdf_contiene_disegni_idraulici(self):
        data = create_profile_pdf(variable_result())
        streams, page_count = validate_pdf(data)
        text = "\n".join(stream_text(stream) for stream in streams)
        self.assertGreaterEqual(page_count, 6)
        self.assertIn("SEZIONE - PROGRESSIVA 1000.000 M", text)
        self.assertIn("SEZIONE - PROGRESSIVA 500.000 M", text)
        self.assertIn("SEZIONE - PROGRESSIVA 0.000 M", text)
        self.assertIn("PELO LIBERO H = 2.637 M S.L.M.", text)
        self.assertIn("H-Z_FONDO = 2.137 M", text)
        self.assertIn("PROFILO LONGITUDINALE - DA MONTE A VALLE", text)
        self.assertIn("TRACCIATO E PROGRESSIVE", text)
        self.assertIn("PROG. 1000.000 M", text)
        self.assertIn("PROG. 500.000 M", text)
        self.assertIn("PROG. 0.000 M", text)

    def test_pdf_rifiuta_un_profilo_non_calcolato(self):
        with self.assertRaises(ValueError):
            create_profile_pdf({})


if __name__ == "__main__":
    unittest.main(verbosity=2)
