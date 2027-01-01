import http.client
import json
import math
import threading
import unittest
from io import BytesIO
from xml.etree import ElementTree
from zipfile import ZipFile

from maschera import (
    calculate,
    calculate_flow,
    calculate_profile,
    calculate_variable_profile,
    create_server,
    parse_manning_values,
    parse_points,
    parse_reach_count,
    parse_strickler_values,
    parse_variable_sections,
)


POINTS_TEXT = "-5.5, 3.0\n0.0, 0.0\n5.5, 0.0\n9.5, 3.0"
MANNING_TEXT = "0.035\n0.025\n0.035"
STRICKLER_TEXT = "28.57142857142857\n40\n28.57142857142857"
FRICTION_SLOPE = "0.0005"
PROFILE_PAYLOAD = {
    "points_text": POINTS_TEXT,
    "manning_text": MANNING_TEXT,
    "discharge": "10",
    "downstream_level": "2.5",
    "length": "1000",
    "reach_count": "20",
    "bed_slope": "0.0005",
    "alpha": "1.0",
}
VARIABLE_SECTIONS_TEXT = (
    "1000 | -5.0,3.5; 0.0,0.5; 5.0,0.5; 8.5,3.5 | 30,35,30\n"
    "500 | -5.5,3.25; 0.0,0.25; 5.5,0.25; 9.5,3.25 | "
    "28.57142857142857,40,28.57142857142857\n"
    "0 | -5.5,3.0; 0.0,0.0; 5.5,0.0; 9.5,3.0 | "
    "28.57142857142857,40,28.57142857142857"
)
VARIABLE_PAYLOAD = {
    "profile_mode": "variable",
    "sections_text": VARIABLE_SECTIONS_TEXT,
    "roughness_system": "strickler",
    "discharge": "10",
    "downstream_level": "2.5",
    "alpha": "1.0",
}
SUPERCRITICAL_PROFILE_PAYLOAD = dict(
    PROFILE_PAYLOAD,
    flow_regime="supercritical",
    upstream_level="25.5",
    bed_slope="0.025",
)
SUPERCRITICAL_VARIABLE_SECTIONS_TEXT = (
    "1000 | -5.5,28.0; 0.0,25.0; 5.5,25.0; 9.5,28.0 | "
    "28.57142857142857,40,28.57142857142857\n"
    "500 | -5.5,15.5; 0.0,12.5; 5.5,12.5; 9.5,15.5 | "
    "28.57142857142857,40,28.57142857142857\n"
    "0 | -5.5,3.0; 0.0,0.0; 5.5,0.0; 9.5,3.0 | "
    "28.57142857142857,40,28.57142857142857"
)
SUPERCRITICAL_VARIABLE_PAYLOAD = {
    "profile_mode": "variable",
    "sections_text": SUPERCRITICAL_VARIABLE_SECTIONS_TEXT,
    "roughness_system": "strickler",
    "flow_regime": "supercritical",
    "discharge": "10",
    "upstream_level": "25.5",
    "alpha": "1.0",
}


def profile_from_payload(payload):
    roughness_text = (
        payload["roughness_text"]
        if "roughness_text" in payload
        else payload["manning_text"]
    )
    return calculate_profile(
        payload["points_text"],
        roughness_text,
        payload["discharge"],
        payload["downstream_level"],
        payload["length"],
        payload["reach_count"],
        payload["bed_slope"],
        payload["alpha"],
        payload.get("roughness_system", "manning"),
        flow_regime=payload.get("flow_regime", "subcritical"),
        upstream_level_value=payload.get("upstream_level"),
    )


def variable_profile_from_payload(payload):
    return calculate_variable_profile(
        payload["sections_text"],
        payload.get("roughness_system", "strickler"),
        payload["discharge"],
        payload.get("downstream_level"),
        payload["alpha"],
        flow_regime=payload.get("flow_regime", "subcritical"),
        upstream_level_value=payload.get("upstream_level"),
    )


class TestInputMaschera(unittest.TestCase):
    def test_parse_points_accetta_parentesi_e_righe_vuote(self):
        points = parse_points("(-5.5, 3.0)\n\n(0.0; 0.0)\n5.5 0.0\n9.5, 3.0")
        self.assertEqual(points, [(-5.5, 3.0), (0.0, 0.0), (5.5, 0.0), (9.5, 3.0)])

    def test_parse_points_rifiuta_input_non_validi(self):
        for text in ("", "1, 2, 3", "a, 2", "1, nan", "1"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_points(text)

    def test_calculate_usa_i_dati_dell_utente(self):
        result = calculate(POINTS_TEXT, "2.0")
        self.assertAlmostEqual(result["area"], 17.333333333333336)
        self.assertAlmostEqual(result["wet_perimeter"], 13.009988028713888)
        self.assertAlmostEqual(result["hydraulic_radius"], 1.3323097065944676)
        self.assertAlmostEqual(result["top_width"], 11.833333333333332)
        self.assertEqual(len(result["surface_spans"]), 1)
        self.assertAlmostEqual(result["surface_spans"][0][0], -3.666666666666667)
        self.assertAlmostEqual(result["surface_spans"][0][1], 8.166666666666666)

    def test_calculate_gestisce_sezione_asciutta(self):
        result = calculate(POINTS_TEXT, -0.5)
        self.assertTrue(result["is_dry"])
        self.assertEqual(result["area"], 0.0)
        self.assertEqual(result["surface_spans"], [])

    def test_calculate_rifiuta_livello_oltre_la_sezione(self):
        with self.assertRaises(ValueError):
            calculate(POINTS_TEXT, 3.5)

    def test_parse_manning_values(self):
        self.assertEqual(parse_manning_values("0.035, 0.025; 0.035"), [0.035, 0.025, 0.035])
        for text in ("", "0.035, -0.025", "0.035, nan", "0.035, abc"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_manning_values(text)

    def test_parse_strickler_values(self):
        self.assertEqual(
            parse_strickler_values("28.57142857142857, 40; 28.57142857142857"),
            [28.57142857142857, 40.0, 28.57142857142857],
        )
        for text in ("", "40, 0", "40, -20", "40, nan", "40, abc"):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_strickler_values(text)

    def test_calculate_flow_einstein_banks(self):
        result = calculate_flow(POINTS_TEXT, "2.5", MANNING_TEXT, FRICTION_SLOPE)
        perimeters = result["portion_perimeters"]
        manning_values = [0.035, 0.025, 0.035]
        expected_n = math.sqrt(
            sum(p * n**2 for p, n in zip(perimeters, manning_values))
            / result["wet_perimeter"]
        )
        expected_q = (
            result["area"]
            / expected_n
            * result["hydraulic_radius"] ** (2.0 / 3.0)
            * math.sqrt(0.0005)
        )
        self.assertAlmostEqual(result["equivalent_manning_n"], expected_n)
        self.assertAlmostEqual(result["discharge"], expected_q)
        self.assertAlmostEqual(result["discharge"], 22.72331399326511)
        self.assertAlmostEqual(result["velocity"], expected_q / result["area"])
        self.assertAlmostEqual(result["conveyance"], expected_q / math.sqrt(0.0005))

    def test_calculate_flow_strickler(self):
        result = calculate_flow(
            POINTS_TEXT,
            "2.5",
            STRICKLER_TEXT,
            FRICTION_SLOPE,
            "strickler",
        )
        self.assertEqual(result["roughness_system"], "strickler")
        self.assertEqual(result["roughness_values"][0], 28.57142857142857)
        self.assertAlmostEqual(result["discharge"], 22.72331399326511)
        self.assertAlmostEqual(result["equivalent_manning_n"], 0.031675500133112815)
        self.assertAlmostEqual(result["equivalent_strickler_k"], 31.570140828009336)
        self.assertAlmostEqual(
            result["equivalent_strickler_k"],
            1.0 / result["equivalent_manning_n"],
        )

    def test_calculate_flow_sezione_asciutta(self):
        result = calculate_flow(POINTS_TEXT, "-0.5", MANNING_TEXT, FRICTION_SLOPE)
        self.assertTrue(result["is_dry"])
        self.assertIsNone(result["equivalent_manning_n"])
        self.assertIsNone(result["equivalent_strickler_k"])
        self.assertEqual(result["discharge"], 0.0)
        self.assertEqual(result["velocity"], 0.0)
        self.assertEqual(result["conveyance"], 0.0)

    def test_calculate_flow_input_non_validi(self):
        with self.assertRaises(ValueError):
            calculate_flow(POINTS_TEXT, "2.5", "0.035, 0.025", FRICTION_SLOPE)
        with self.assertRaises(ValueError):
            calculate_flow(POINTS_TEXT, "2.5", MANNING_TEXT, "-0.0005")
        with self.assertRaises(ValueError):
            calculate_flow(POINTS_TEXT, "2.5", "0.035, 0, 0.035", FRICTION_SLOPE)
        with self.assertRaises(ValueError):
            calculate_flow(POINTS_TEXT, "2.5", MANNING_TEXT, FRICTION_SLOPE, "invalid")

    def test_parse_reach_count(self):
        self.assertEqual(parse_reach_count("20"), 20)
        self.assertEqual(parse_reach_count("20.0"), 20)
        for value in ("0", "101", "2.5", "nan", "abc"):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    parse_reach_count(value)

    def test_calculate_profile_esempio(self):
        result = profile_from_payload(PROFILE_PAYLOAD)
        self.assertEqual(len(result["profile"]), 21)
        self.assertAlmostEqual(result["profile"][-1]["water_level"], 2.627760622470376)
        self.assertAlmostEqual(result["profile"][-1]["depth"], 2.127760622470376)
        self.assertLess(result["max_energy_residual"], 1e-6)

    def test_calculate_profile_strickler(self):
        payload = dict(
            PROFILE_PAYLOAD,
            manning_text=STRICKLER_TEXT,
            roughness_system="strickler",
        )
        result = profile_from_payload(payload)
        self.assertEqual(result["roughness_system"], "strickler")
        self.assertEqual(result["roughness_values"][1], 40.0)
        self.assertAlmostEqual(result["profile"][-1]["water_level"], 2.627760622470376)
        self.assertAlmostEqual(
            result["profile"][-1]["equivalent_strickler_k"],
            1.0 / result["profile"][-1]["equivalent_manning_n"],
        )

    def test_calculate_profile_supercritico_da_monte_a_valle(self):
        result = profile_from_payload(SUPERCRITICAL_PROFILE_PAYLOAD)
        self.assertEqual(result["flow_regime"], "supercritical")
        self.assertEqual(result["upstream_level"], 25.5)
        self.assertNotIn("downstream_level", result)
        self.assertEqual(result["profile"][-1]["chainage"], 1000.0)
        self.assertEqual(result["profile"][-1]["water_level"], 25.5)
        self.assertAlmostEqual(result["profile"][-1]["depth"], 0.5)
        self.assertAlmostEqual(result["profile"][0]["water_level"], 0.4968248804305567)
        self.assertTrue(all(state["froude"] > 1.0 for state in result["profile"]))
        self.assertLess(result["max_energy_residual"], 1e-7)

    def test_parse_variable_sections(self):
        sections, metadata = parse_variable_sections(
            VARIABLE_SECTIONS_TEXT,
            "strickler",
        )
        self.assertEqual([section.chainage for section in sections], [0.0, 500.0, 1000.0])
        self.assertAlmostEqual(sections[-1].manning_values[0], 1.0 / 30.0)
        self.assertEqual(metadata[0]["roughness_values"][1], 40.0)
        self.assertEqual(metadata[-1]["points"][0], [-5.0, 3.5])

    def test_calculate_variable_profile(self):
        result = variable_profile_from_payload(VARIABLE_PAYLOAD)
        self.assertEqual(result["profile_mode"], "variable")
        self.assertEqual(result["reach_count"], 2)
        self.assertEqual(result["length"], 1000.0)
        self.assertEqual(len(result["input_sections"]), 3)
        self.assertEqual(len(result["profile"]), 3)
        upstream = result["profile"][-1]
        self.assertAlmostEqual(upstream["water_level"], 2.6365245537002817)
        self.assertAlmostEqual(upstream["depth"], 2.1365245537002817)
        self.assertAlmostEqual(upstream["froude"], 0.14946663417895537)
        self.assertAlmostEqual(upstream["equivalent_strickler_k"], 31.740644651937018)
        self.assertLess(result["max_energy_residual"], 1e-6)

    def test_calculate_variable_profile_supercritico(self):
        result = variable_profile_from_payload(SUPERCRITICAL_VARIABLE_PAYLOAD)
        self.assertEqual(result["flow_regime"], "supercritical")
        self.assertEqual(result["upstream_level"], 25.5)
        self.assertEqual(
            [state["chainage"] for state in result["profile"]],
            [0.0, 500.0, 1000.0],
        )
        self.assertEqual(result["profile"][-1]["water_level"], 25.5)
        self.assertAlmostEqual(result["profile"][0]["water_level"], 0.49959977219237744)
        self.assertTrue(all(state["froude"] > 1.0 for state in result["profile"]))
        self.assertLess(result["max_energy_residual"], 1e-7)

    def test_variable_sections_input_non_validi(self):
        rows = VARIABLE_SECTIONS_TEXT.splitlines()
        cases = (
            rows[2],
            rows[0] + " | extra\n" + rows[1],
            rows[2] + "\n" + rows[2],
            rows[2].rsplit("|", 1)[0] + "| 30\n" + rows[1],
            "0 | 0,0; 1,0 | 30\n" + rows[1],
        )
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    parse_variable_sections(text, "strickler")
        with self.assertRaises(ValueError):
            parse_variable_sections(VARIABLE_SECTIONS_TEXT, "invalid")

    def test_calculate_profile_input_non_validi(self):
        for overrides in (
            {"discharge": "0"},
            {"alpha": "0"},
            {"reach_count": "2.5"},
            {"downstream_level": "0.1"},
            {"manning_text": "0.035, 0.025"},
            {"flow_regime": "invalid"},
            {"flow_regime": "supercritical"},
        ):
            with self.subTest(overrides=overrides):
                payload = dict(PROFILE_PAYLOAD, **overrides)
                with self.assertRaises(ValueError):
                    profile_from_payload(payload)


class TestServerMaschera(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server(0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def request(self, method, path, payload=None, headers=None):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        body = None if payload is None else json.dumps(payload).encode("utf-8")
        request_headers = dict(headers or {})
        if body is not None:
            request_headers.setdefault("Content-Type", "application/json")
        connection.request(method, path, body=body, headers=request_headers)
        response = connection.getresponse()
        response_body = response.read()
        result = (response.status, dict(response.getheaders()), response_body)
        connection.close()
        return result

    def test_server_ascolta_solo_su_loopback(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_pagina_e_risorse_statiche(self):
        for path, marker in (
            ("/", b"form-calcolo"),
            ("/", b"form-profilo"),
            ("/", b"roughness_system"),
            ("/", b"profile_mode"),
            ("/", b"profile_regime"),
            ("/", b"profile_upstream_level"),
            ("/", "Pendenza del tratto i₀ (m/m)".encode("utf-8")),
            ("/", b"calculation_mode"),
            ("/", b"reference-panel"),
            ("/", b"profile-panel"),
            ("/", b"section_count"),
            ("/", b"sections-editor"),
            ("/", b"sections_text"),
            ("/", b"sections-file"),
            ("/", b"import-status"),
            ("/", b"esempio-sezioni.csv"),
            ("/", b"esempio-sezioni.txt"),
            ("/", b"m s.l.m."),
            ("/esempio-sezioni.csv", b"progressiva_m;punto;x_m;z_m_slm;coefficiente_tratto_successivo"),
            ("/esempio-sezioni.txt", b"1000 | -5.0,3.5"),
            ("/maschera.css", b".contenitore"),
            ("/maschera.css", b".section-card"),
            ("/maschera.css", b".section-preview"),
            ("/maschera.js", b"drawSection"),
            ("/maschera.js", b"drawProfile"),
            ("/maschera.js", b"updateRoughnessLabel"),
            ("/maschera.js", b"updateProfileMode"),
            ("/maschera.js", b"updateProfileRegime"),
            ("/maschera.js", b"flow_regime"),
            ("/maschera.js", b"upstream_level"),
            ("/maschera.js", b"updateCalculationMode"),
            ("/maschera.js", b"renderSections"),
            ("/maschera.js", b"resizeSectionsToCount"),
            ("/maschera.js", b"handleSectionInput"),
            ("/maschera.js", b"parseImportedSections"),
            ("/maschera.js", b"importSectionsFile"),
            ("/maschera.js", b"drawSectionPreview"),
            ("/maschera.js", b"scaricaDocx"),
            ("/maschera.js", b"scaricaPdf"),
            ("/maschera.js", b"/api/relazione-docx"),
            ("/maschera.js", b"/api/relazione-pdf"),
            ("/", b"scarica-docx"),
            ("/", b"scarica-pdf"),
            ("/", b"stato-relazione"),
            ("/maschera.js", b"Profilo in direzione del moto"),
            ("/maschera.js", b"senso del moto: da monte a valle"),
            ("/maschera.js", b"da sinistra a destra"),
        ):
            with self.subTest(path=path):
                status, headers, body = self.request("GET", path)
                self.assertEqual(status, 200)
                self.assertIn(marker, body)
                self.assertIn("Content-Security-Policy", headers)

    def test_api_calcola(self):
        status, _, body = self.request(
            "POST",
            "/api/calcola",
            {"points_text": POINTS_TEXT, "level": "2.0"},
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertAlmostEqual(result["area"], 17.333333333333336)
        self.assertEqual(len(result["points"]), 4)

    def test_api_calcola_portata(self):
        status, _, body = self.request(
            "POST",
            "/api/calcola",
            {
                "points_text": POINTS_TEXT,
                "level": "2.5",
                "manning_text": MANNING_TEXT,
                "friction_slope": FRICTION_SLOPE,
            },
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertAlmostEqual(result["area"], 23.645833333333332)
        self.assertAlmostEqual(result["equivalent_manning_n"], 0.031675500133112815)
        self.assertAlmostEqual(result["conveyance"], 1016.2174952602596)
        self.assertAlmostEqual(result["discharge"], 22.72331399326511)
        self.assertAlmostEqual(result["velocity"], 0.9609859662350002)

    def test_api_calcola_portata_strickler(self):
        status, _, body = self.request(
            "POST",
            "/api/calcola",
            {
                "points_text": POINTS_TEXT,
                "level": "2.5",
                "roughness_text": STRICKLER_TEXT,
                "roughness_system": "strickler",
                "friction_slope": FRICTION_SLOPE,
            },
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["roughness_system"], "strickler")
        self.assertAlmostEqual(result["discharge"], 22.72331399326511)
        self.assertAlmostEqual(result["equivalent_strickler_k"], 31.570140828009336)

    def test_api_calcola_profilo(self):
        status, _, body = self.request(
            "POST",
            "/api/profilo",
            PROFILE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(len(result["profile"]), 21)
        self.assertAlmostEqual(result["profile"][-1]["water_level"], 2.627760622470376)
        self.assertAlmostEqual(result["profile"][-1]["froude"], 0.13624680337506356)
        self.assertLess(result["max_energy_residual"], 1e-6)

    def test_api_profilo_strickler(self):
        payload = dict(
            PROFILE_PAYLOAD,
            roughness_text=STRICKLER_TEXT,
            roughness_system="strickler",
        )
        payload.pop("manning_text")
        status, _, body = self.request(
            "POST",
            "/api/profilo",
            payload,
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["roughness_system"], "strickler")
        self.assertAlmostEqual(result["profile"][-1]["water_level"], 2.627760622470376)
        self.assertAlmostEqual(result["profile"][-1]["equivalent_strickler_k"], 31.937809091876534)

    def test_api_profilo_supercritico(self):
        status, _, body = self.request(
            "POST",
            "/api/profilo",
            SUPERCRITICAL_PROFILE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["flow_regime"], "supercritical")
        self.assertEqual(result["upstream_level"], 25.5)
        self.assertEqual(result["profile"][-1]["water_level"], 25.5)
        self.assertTrue(all(state["froude"] > 1.0 for state in result["profile"]))

    def test_api_profilo_variabile_supercritico(self):
        status, _, body = self.request(
            "POST",
            "/api/profilo",
            SUPERCRITICAL_VARIABLE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["flow_regime"], "supercritical")
        self.assertEqual(result["profile"][-1]["water_level"], 25.5)
        self.assertEqual(
            [state["chainage"] for state in result["profile"]],
            [0.0, 500.0, 1000.0],
        )

    def test_api_profilo_variabile_strickler(self):
        status, _, body = self.request(
            "POST",
            "/api/profilo",
            VARIABLE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["profile_mode"], "variable")
        self.assertEqual(result["roughness_system"], "strickler")
        self.assertEqual(len(result["input_sections"]), 3)
        self.assertEqual(
            [section["chainage"] for section in result["input_sections"]],
            [0.0, 500.0, 1000.0],
        )
        self.assertAlmostEqual(result["profile"][-1]["water_level"], 2.6365245537002817)
        self.assertAlmostEqual(result["profile"][-1]["equivalent_strickler_k"], 31.740644651937018)

    def test_api_profilo_variabile_default_strickler(self):
        payload = dict(VARIABLE_PAYLOAD)
        payload.pop("profile_mode")
        payload.pop("roughness_system")
        status, _, body = self.request(
            "POST",
            "/api/profilo",
            payload,
        )
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["profile_mode"], "variable")
        self.assertEqual(result["roughness_system"], "strickler")
        self.assertAlmostEqual(result["profile"][-1]["water_level"], 2.6365245537002817)

    def test_api_relazione_docx(self):
        status, headers, body = self.request(
            "POST",
            "/api/relazione-docx",
            VARIABLE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            headers["Content-Type"],
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn("relazione-profilo.docx", headers["Content-Disposition"])
        with ZipFile(BytesIO(body)) as archive:
            self.assertIsNone(archive.testzip())
            root = ElementTree.fromstring(archive.read("word/document.xml"))
        namespace = {
            "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        }
        tables = root.findall(".//w:tbl", namespace)
        rows = tables[-1].findall("w:tr", namespace)
        chainages = [
            "".join(row.findall("w:tc", namespace)[0].itertext())
            for row in rows[1:]
        ]
        self.assertEqual(chainages, ["1000.000", "500.000", "0.000"])
        document = ElementTree.tostring(root, encoding="unicode")
        self.assertIn("2.637", document)
        self.assertIn("31.740644652", document)

    def test_api_relazione_docx_prismatico(self):
        status, headers, body = self.request(
            "POST",
            "/api/relazione-docx",
            PROFILE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        self.assertIn(
            "wordprocessingml.document",
            headers["Content-Type"],
        )
        with ZipFile(BytesIO(body)) as archive:
            self.assertIsNone(archive.testzip())
            document = archive.read("word/document.xml").decode("utf-8")
        self.assertIn("Canale prismatico", document)
        self.assertIn("Manning n", document)
        self.assertIn("-5.500", document)
        self.assertIn("2.628", document)

    def test_api_relazione_docx_supercritico(self):
        status, _, body = self.request(
            "POST",
            "/api/relazione-docx",
            SUPERCRITICAL_VARIABLE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        with ZipFile(BytesIO(body)) as archive:
            document = archive.read("word/document.xml").decode("utf-8")
        self.assertIn("Supercritico", document)
        self.assertIn("Da monte a valle", document)
        self.assertIn("Quota del pelo libero a monte", document)
        self.assertIn("25.500", document)
        self.assertIn("risalti idraulici", document)

    def test_api_relazione_docx_rifiuta_input_non_valido(self):
        payload = dict(VARIABLE_PAYLOAD, discharge="0")
        status, headers, body = self.request(
            "POST",
            "/api/relazione-docx",
            payload,
        )
        self.assertEqual(status, 400)
        self.assertIn("application/json", headers["Content-Type"])
        self.assertIn("maggiore di zero", json.loads(body)["errore"])

    def test_api_relazione_pdf(self):
        status, headers, body = self.request(
            "POST",
            "/api/relazione-pdf",
            VARIABLE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/pdf")
        self.assertIn("attachment", headers["Content-Disposition"])
        self.assertIn("relazione-profilo.pdf", headers["Content-Disposition"])
        self.assertTrue(body.startswith(b"%PDF-1.4"))
        self.assertTrue(body.endswith(b"%%EOF\n"))
        self.assertIn(b"2.637", body)
        self.assertIn(b"1000.000", body)
        self.assertIn(b"adim.", body)

    def test_api_relazione_pdf_prismatico(self):
        status, headers, body = self.request(
            "POST",
            "/api/relazione-pdf",
            PROFILE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        self.assertEqual(headers["Content-Type"], "application/pdf")
        self.assertTrue(body.startswith(b"%PDF-1.4"))
        self.assertIn(b"Canale prismatico", body)
        self.assertIn(b"Manning n", body)
        self.assertIn(b"-5.500", body)
        self.assertIn(b"2.628", body)

    def test_api_relazione_pdf_supercritico(self):
        status, _, body = self.request(
            "POST",
            "/api/relazione-pdf",
            SUPERCRITICAL_VARIABLE_PAYLOAD,
        )
        self.assertEqual(status, 200)
        self.assertTrue(body.startswith(b"%PDF-1.4"))
        self.assertIn(b"Supercritico", body)
        self.assertIn(b"Da monte a valle", body)
        self.assertIn(b"25.500", body)

    def test_api_relazione_pdf_rifiuta_input_non_valido(self):
        payload = dict(VARIABLE_PAYLOAD, discharge="0")
        status, headers, body = self.request(
            "POST",
            "/api/relazione-pdf",
            payload,
        )
        self.assertEqual(status, 400)
        self.assertIn("application/json", headers["Content-Type"])
        self.assertIn("maggiore di zero", json.loads(body)["errore"])

    def test_api_profilo_restituisce_errori_leggibili(self):
        payload = dict(PROFILE_PAYLOAD, reach_count="2.5")
        status, _, body = self.request(
            "POST",
            "/api/profilo",
            payload,
        )
        self.assertEqual(status, 400)
        self.assertIn("numero intero", json.loads(body)["errore"])

    def test_api_rifiuta_numero_di_coefficienti_non_valido(self):
        status, _, body = self.request(
            "POST",
            "/api/calcola",
            {
                "points_text": POINTS_TEXT,
                "level": "2.5",
                "manning_text": "0.035, 0.025",
                "friction_slope": FRICTION_SLOPE,
            },
        )
        self.assertEqual(status, 400)
        self.assertIn("Servono 3 coefficienti", json.loads(body)["errore"])

    def test_api_restituisce_errori_leggibili(self):
        status, _, body = self.request(
            "POST",
            "/api/calcola",
            {"points_text": "1, 2", "level": "2.0"},
        )
        self.assertEqual(status, 400)
        self.assertIn("errore", json.loads(body))

    def test_api_rifiuta_json_non_valido(self):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        connection.request(
            "POST",
            "/api/calcola",
            body=b"non json",
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        response.read()
        self.assertEqual(response.status, 400)
        connection.close()

    def test_host_non_consentito(self):
        status, _, _ = self.request("GET", "/", headers={"Host": "example.com"})
        self.assertEqual(status, 403)

    def test_risorsa_inesistente(self):
        status, _, _ = self.request("GET", "/non-esiste")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
