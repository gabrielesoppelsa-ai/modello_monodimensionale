import unittest
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from maschera import calculate_profile, calculate_variable_profile
from report import create_profile_docx


POINTS_TEXT = "-5.5, 3.0\n0.0, 0.0\n5.5, 0.0\n9.5, 3.0"
STRICKLER_TEXT = "28.57142857142857\n40\n28.57142857142857"
VARIABLE_SECTIONS_TEXT = (
    "1000 | -5.0,3.5; 0.0,0.5; 5.0,0.5; 8.5,3.5 | 30,35,30\n"
    "500 | -5.5,3.25; 0.0,0.25; 5.5,0.25; 9.5,3.25 | "
    "28.57142857142857,40,28.57142857142857\n"
    "0 | -5.5,3.0; 0.0,0.0; 5.5,0.0; 9.5,3.0 | "
    "28.57142857142857,40,28.57142857142857"
)
NAMESPACES = {
    "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
}


def variable_result():
    return calculate_variable_profile(
        VARIABLE_SECTIONS_TEXT,
        "strickler",
        "10",
        "2.5",
        "1.0",
    )


def prismatic_result():
    return calculate_profile(
        POINTS_TEXT,
        STRICKLER_TEXT,
        "10",
        "2.5",
        "1000",
        "20",
        "0.0005",
        "1.0",
        "strickler",
    )


def read_document(data):
    archive = ZipFile(BytesIO(data))
    assert archive.testzip() is None
    for name in archive.namelist():
        if name.endswith(".xml") or name.endswith(".rels"):
            ElementTree.fromstring(archive.read(name))
    return archive, ElementTree.fromstring(archive.read("word/document.xml"))


def cell_text(cell):
    return "".join(cell.itertext())


def result_rows(root):
    tables = root.findall(".//w:tbl", NAMESPACES)
    rows = tables[-1].findall("w:tr", NAMESPACES)
    return [
        [cell_text(cell) for cell in row.findall("w:tc", NAMESPACES)]
        for row in rows
    ]


class TestReportDocx(unittest.TestCase):
    def test_docx_variabile_valido_e_ordinato_da_monte_a_valle(self):
        archive, root = read_document(create_profile_docx(variable_result()))
        names = set(archive.namelist())
        self.assertTrue(
            {
                "[Content_Types].xml",
                "_rels/.rels",
                "word/document.xml",
                "word/_rels/document.xml.rels",
                "word/styles.xml",
            }.issubset(names)
        )
        media = sorted(name for name in names if name.startswith("word/media/"))
        self.assertEqual(len(media), 5)
        for name in media:
            self.assertTrue(archive.read(name).startswith(b"\x89PNG\r\n\x1a\n"))
        document = archive.read("word/document.xml")
        self.assertEqual(document.count(b"<w:drawing>"), 5)
        relationships = archive.read("word/_rels/document.xml.rels")
        self.assertEqual(relationships.count(b"/image"), 5)
        rows = result_rows(root)
        self.assertEqual(
            [row[0] for row in rows[1:]],
            ["1000.000", "500.000", "0.000"],
        )
        self.assertEqual(rows[1][2], "2.637")
        self.assertEqual(rows[1][3], "2.137")
        self.assertEqual(rows[1][5], "0.149467")
        self.assertEqual(rows[1][7], "31.740644652")
        text = "".join(root.itertext())
        self.assertIn("Relazione di calcolo idraulico", text)
        self.assertIn("Sezioni variabili lungo il canale", text)
        self.assertIn("Metodo Standard Step", text)
        self.assertIn("Einstein–Banks", text)
        self.assertIn("Progressiva (m)", text)
        self.assertIn("Velocità (m/s)", text)
        self.assertIn("Froude (adim.)", text)
        self.assertIn("S_f (adim.)", text)
        self.assertIn("K_s,eq (m^(1/3)/s)", text)
        self.assertIn("Punto (adim.)", text)
        self.assertIn("10.000", text)
        archive.close()

    def test_docx_prismatico_contiene_geometria_e_pendenza(self):
        result = prismatic_result()
        data = create_profile_docx(result)
        archive, root = read_document(data)
        text = "".join(root.itertext())
        self.assertIn("Canale prismatico", text)
        self.assertIn("Pendenza del fondo i₀", text)
        self.assertIn("0.000500000", text)
        self.assertIn("-5.500", text)
        self.assertIn("28.571428571", text)
        self.assertIn("10.000", text)
        self.assertIn("1000.000", text)
        self.assertIn("adim.", text)
        rows = result_rows(root)
        self.assertEqual(rows[1][0], "1000.000")
        self.assertEqual(rows[1][2], "2.628")
        self.assertEqual(rows[-1][0], "0.000")
        archive.close()

    def test_docx_rifiuta_un_profilo_non_calcolato(self):
        with self.assertRaises(ValueError):
            create_profile_docx({})


if __name__ == "__main__":
    unittest.main(verbosity=2)
