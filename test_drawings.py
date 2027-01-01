import struct
import unittest
from zlib import decompress

from drawings import BLUE, MUTED, build_hydraulic_drawings, figure_text, render_png
from maschera import calculate_profile, parse_points
from test_report import POINTS_TEXT, STRICKLER_TEXT, prismatic_result, variable_result


class TestHydraulicDrawings(unittest.TestCase):
    def test_sezioni_varie_quote_e_tracce(self):
        figures = build_hydraulic_drawings(variable_result())
        self.assertEqual(len(figures), 5)
        self.assertEqual(
            [figure["title"] for figure in figures[:3]],
            [
                "SEZIONE - PROGRESSIVA 1000.000 M",
                "SEZIONE - PROGRESSIVA 500.000 M",
                "SEZIONE - PROGRESSIVA 0.000 M",
            ],
        )
        first_text = figure_text(figures[0])
        self.assertIn("PELO LIBERO H = 2.637 M S.L.M.", first_text)
        self.assertIn("H-Z_FONDO = 2.137 M", first_text)
        self.assertIn("-5.000", first_text)
        self.assertIn("3.500", first_text)
        trace_text = figure_text(figures[-1])
        for chainage in ("1000.000", "500.000", "0.000"):
            self.assertIn(f"PROG. {chainage} M", trace_text)

    def test_profilo_e_freccia_da_monte_a_valle(self):
        figures = build_hydraulic_drawings(variable_result())
        profile = figures[3]
        water = next(
            primitive
            for primitive in profile["primitives"]
            if primitive["kind"] == "line"
            and primitive["color"] == BLUE
            and primitive["width"] == 4
            and len(primitive["points"]) == 3
        )
        xs = [point[0] for point in water["points"]]
        self.assertEqual(xs, sorted(xs))
        self.assertLess(xs[0], xs[-1])
        arrow = next(
            primitive
            for primitive in profile["primitives"]
            if primitive["kind"] == "line"
            and primitive["color"] == MUTED
            and primitive["width"] == 2
            and len(primitive["points"]) == 2
            and primitive["points"][0][1] == 78
        )
        self.assertGreater(arrow["points"][1][0], arrow["points"][0][0])
        text = figure_text(profile)
        self.assertIn("MONTE", text)
        self.assertIn("VALLE", text)
        self.assertIn("SENSO DEL MOTO", text)
        self.assertIn("1000.000", text)
        self.assertIn("0.000", text)

    def test_png_valido_e_non_vuoto(self):
        figure = build_hydraulic_drawings(variable_result())[0]
        data = render_png(figure)
        self.assertTrue(data.startswith(b"\x89PNG\r\n\x1a\n"))
        width, height = struct.unpack(">II", data[16:24])
        self.assertEqual((width, height), (1000, 560))
        position = 8
        compressed = bytearray()
        while position < len(data):
            length = struct.unpack(">I", data[position:position + 4])[0]
            kind = data[position + 4:position + 8]
            payload = data[position + 8:position + 8 + length]
            if kind == b"IDAT":
                compressed.extend(payload)
            position += length + 12
        raw = decompress(bytes(compressed))
        self.assertEqual(len(raw), height * (1 + width * 3))
        self.assertTrue(any(value != 255 for value in raw))

    def test_prismatico_crea_una_figura_per_ogni_sezione(self):
        result = prismatic_result()
        figures = build_hydraulic_drawings(result, parse_points(POINTS_TEXT))
        self.assertEqual(len(figures), 25)
        self.assertEqual(figures[0]["title"], "SEZIONE - PROGRESSIVA 1000.000 M")
        self.assertEqual(figures[20]["title"], "SEZIONE - PROGRESSIVA 0.000 M")
        self.assertEqual(figures[21]["title"], "PROFILO LONGITUDINALE - DA MONTE A VALLE")
        self.assertEqual(len(figures[22:]), 3)
        self.assertEqual(len(build_hydraulic_drawings(result)), 25)
        without_points = dict(result)
        without_points.pop("points")
        with self.assertRaises(ValueError):
            build_hydraulic_drawings(without_points)

    def test_disegno_supercritico_usa_livello_a_monte(self):
        result = calculate_profile(
            POINTS_TEXT,
            STRICKLER_TEXT,
            "10",
            "",
            "1000",
            "20",
            "0.025",
            "1",
            "strickler",
            "supercritical",
            "25.5",
        )
        figures = build_hydraulic_drawings(result, parse_points(POINTS_TEXT))
        text = figure_text(figures[0])
        self.assertIn("PELO LIBERO H = 25.500 M S.L.M.", text)
        self.assertIn("H-Z_FONDO = 0.500 M", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
