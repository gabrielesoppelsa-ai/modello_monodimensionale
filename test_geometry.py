import unittest

from geometry import CrossSection


class TestCrossSection(unittest.TestCase):
    def test_rettangolo(self):
        s = CrossSection([(0, 2), (0, 0), (4, 0), (4, 2)])
        g = s.geometry(1.0)
        self.assertAlmostEqual(g.area, 4.0)
        self.assertAlmostEqual(g.wet_perimeter, 6.0)
        self.assertAlmostEqual(g.hydraulic_radius, 4.0 / 6.0)
        self.assertAlmostEqual(g.top_width, 4.0)
        self.assertAlmostEqual(g.max_depth, 1.0)

    def test_perimetri_delle_porzioni_rettangolo(self):
        s = CrossSection([(0, 2), (0, 0), (4, 0), (4, 2)])
        g = s.geometry(1.0)
        self.assertEqual(s.segment_count, 3)
        self.assertEqual(len(g.portion_perimeters), 3)
        for actual, expected in zip(g.portion_perimeters, (1.0, 4.0, 1.0)):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(sum(g.portion_perimeters), g.wet_perimeter)

    def test_perimetri_delle_porzioni_con_tratti_asciutti(self):
        s = CrossSection([(0, 4), (3, 4), (3, 0), (7, 0), (7, 2), (12, 2), (12, 4)])
        g = s.geometry(1.5)
        expected = (0.0, 1.5, 4.0, 1.5, 0.0, 0.0)
        self.assertEqual(len(g.portion_perimeters), len(expected))
        for actual, target in zip(g.portion_perimeters, expected):
            self.assertAlmostEqual(actual, target)
        self.assertAlmostEqual(sum(g.portion_perimeters), g.wet_perimeter)

    def test_rettangolo_pelo_libero_in_sommita(self):
        s = CrossSection([(0, 2), (0, 0), (4, 0), (4, 2)])
        g = s.geometry(2.0)
        self.assertAlmostEqual(g.area, 8.0, places=6)
        self.assertAlmostEqual(g.wet_perimeter, 8.0, places=6)
        self.assertAlmostEqual(g.top_width, 4.0, places=6)

    def test_trapezoidale(self):
        s = CrossSection([(-4.5, 3), (0, 0), (5, 0), (9.5, 3)])
        g = s.geometry(2.0)
        self.assertAlmostEqual(g.area, 16.0)
        self.assertAlmostEqual(g.wet_perimeter, 5 + 4 * (1 + 1.5**2) ** 0.5)
        self.assertAlmostEqual(g.hydraulic_radius, 16.0 / (5 + 4 * (1 + 1.5**2) ** 0.5))
        self.assertAlmostEqual(g.top_width, 11.0)

    def test_sezione_composta_solo_alveo(self):
        s = CrossSection([(0, 4), (3, 4), (3, 0), (7, 0), (7, 2), (12, 2), (12, 4)])
        g = s.geometry(1.5)
        self.assertAlmostEqual(g.area, 6.0)
        self.assertAlmostEqual(g.wet_perimeter, 7.0)
        self.assertAlmostEqual(g.top_width, 4.0)

    def test_sezione_composta_con_golena_allagata(self):
        s = CrossSection([(0, 4), (3, 4), (3, 0), (7, 0), (7, 2), (12, 2), (12, 4)])
        g = s.geometry(2.5)
        self.assertAlmostEqual(g.area, 12.5)
        self.assertAlmostEqual(g.wet_perimeter, 14.0)
        self.assertAlmostEqual(g.top_width, 9.0)

    def test_sezione_composta_golena_ridente(self):
        s = CrossSection([(0, 4), (3, 4), (3, 0), (7, 0), (7, 2), (12, 2), (12, 4)])
        g = s.geometry(2.0)
        self.assertAlmostEqual(g.area, 8.0, places=6)
        self.assertAlmostEqual(g.wet_perimeter, 13.0, places=6)
        self.assertAlmostEqual(g.top_width, 9.0, places=6)

    def test_due_specchi_separati_da_arginello(self):
        s = CrossSection(
            [(0, 3), (2, 3), (2, 0), (5, 0), (5, 2.5), (6, 2.5), (6, 0), (9, 0), (9, 3)]
        )
        g = s.geometry(2.0)
        self.assertAlmostEqual(g.area, 12.0)
        self.assertAlmostEqual(g.wet_perimeter, 14.0)
        self.assertAlmostEqual(g.top_width, 6.0)
        self.assertEqual(g.surface_spans, ((2.0, 5.0), (6.0, 9.0)))

    def test_sezione_asciutta(self):
        s = CrossSection([(-4.5, 3), (0, 0), (5, 0), (9.5, 3)])
        g = s.geometry(-0.5)
        self.assertTrue(g.is_dry)
        self.assertEqual(g.area, 0.0)
        self.assertEqual(g.top_width, 0.0)
        self.assertEqual(g.portion_perimeters, (0.0, 0.0, 0.0))
        self.assertEqual(g.surface_spans, ())

    def test_geometry_at_depth(self):
        s = CrossSection([(-4.5, 3), (0, 0), (5, 0), (9.5, 3)])
        g = s.geometry_at_depth(2.0)
        self.assertAlmostEqual(g.area, 16.0)
        self.assertAlmostEqual(g.level, 2.0)

    def test_errori_input(self):
        with self.assertRaises(ValueError):
            CrossSection([(0, 0), (1, 1)])
        with self.assertRaises(ValueError):
            CrossSection([(i, 0) for i in range(11)])
        with self.assertRaises(ValueError):
            CrossSection([(0, 0), (2, 1), (1, 0)])
        with self.assertRaises(ValueError):
            CrossSection([(0, 0), (0, 0), (1, 0)])
        s = CrossSection([(-4.5, 3), (0, 0), (5, 0), (9.5, 3)])
        with self.assertRaises(ValueError):
            s.geometry(3.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
