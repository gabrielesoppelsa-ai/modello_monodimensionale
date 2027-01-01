import unittest

from backwater import (
    BackwaterSection,
    compute_backwater,
    compute_supercritical,
    prismatic_sections,
)
from geometry import CrossSection
from roughness import Roughness


RECTANGULAR_POINTS = [(0.0, 5.0), (0.0, 0.0), (4.0, 0.0), (4.0, 5.0)]
RECTANGULAR_N = [0.030, 0.030, 0.030]
USER_POINTS = [(-5.5, 3.0), (0.0, 0.0), (5.5, 0.0), (9.5, 3.0)]
USER_N = [0.035, 0.025, 0.035]


def rectangular_discharge(depth=1.5, slope=0.001):
    geometry = CrossSection(RECTANGULAR_POINTS).geometry(depth)
    return Roughness(0.030).discharge(
        geometry.area,
        geometry.hydraulic_radius,
        slope,
    )


class TestPrismaticSections(unittest.TestCase):
    def test_sezioni_traslate_e_progressive(self):
        sections = prismatic_sections(
            USER_POINTS,
            USER_N,
            length=1000.0,
            reach_count=4,
            bed_slope=0.0005,
        )
        self.assertEqual(len(sections), 5)
        self.assertEqual([section.chainage for section in sections], [0.0, 250.0, 500.0, 750.0, 1000.0])
        self.assertEqual(sections[0].bed_level, 0.0)
        self.assertEqual(sections[-1].bed_level, 0.5)
        self.assertEqual(sections[-1].top_level, 3.5)
        self.assertEqual(sections[-1].manning_values, tuple(USER_N))

    def test_input_non_validi(self):
        for reach_count in (0, -1, 101, 1.5, True):
            with self.subTest(reach_count=reach_count):
                with self.assertRaises(ValueError):
                    prismatic_sections(USER_POINTS, USER_N, 100.0, reach_count, 0.001)
        with self.assertRaises(ValueError):
            prismatic_sections(USER_POINTS, USER_N, 0.0, 2, 0.001)
        with self.assertRaises(ValueError):
            prismatic_sections(USER_POINTS, USER_N, 100.0, 2, float("nan"))
        with self.assertRaises(ValueError):
            BackwaterSection(0.0, CrossSection(USER_POINTS), [0.03])


class TestBackwater(unittest.TestCase):
    def test_moto_uniforme_rettangolare(self):
        slope = 0.001
        discharge = rectangular_discharge(depth=1.5, slope=slope)
        sections = prismatic_sections(
            RECTANGULAR_POINTS,
            RECTANGULAR_N,
            length=100.0,
            reach_count=4,
            bed_slope=slope,
        )
        states = compute_backwater(sections, discharge, downstream_level=1.5)
        self.assertEqual(len(states), 5)
        for state in states:
            self.assertAlmostEqual(state.depth, 1.5, places=5)
            self.assertAlmostEqual(
                state.water_level,
                state.bed_level + 1.5,
                places=5,
            )
            self.assertAlmostEqual(state.friction_slope, slope, places=6)
            self.assertLess(abs(state.energy_residual), 1e-6)

    def test_rigurgito_m1_perdite_energia(self):
        slope = 0.001
        discharge = rectangular_discharge(depth=1.5, slope=slope)
        sections = prismatic_sections(
            RECTANGULAR_POINTS,
            RECTANGULAR_N,
            length=200.0,
            reach_count=10,
            bed_slope=slope,
        )
        states = compute_backwater(sections, discharge, downstream_level=2.0)
        depths = [state.depth for state in states]
        self.assertTrue(all(later < earlier for earlier, later in zip(depths, depths[1:])))
        self.assertGreater(states[-1].depth, 1.5)
        self.assertLess(states[-1].depth, 2.0)
        for state in states:
            self.assertLess(state.froude, 1.0)
            self.assertLess(abs(state.energy_residual), 1e-6)
        for downstream, upstream in zip(states, states[1:]):
            distance = upstream.chainage - downstream.chainage
            expected_residual = (
                upstream.total_head
                - downstream.total_head
                - distance
                * (downstream.friction_slope + upstream.friction_slope)
                * 0.5
            )
            self.assertAlmostEqual(upstream.energy_residual, expected_residual, places=12)
            self.assertLess(abs(expected_residual), 1e-6)

    def test_profilo_m2_profondita_crescente_verso_monte(self):
        discharge = rectangular_discharge()
        sections = prismatic_sections(
            RECTANGULAR_POINTS,
            RECTANGULAR_N,
            length=200.0,
            reach_count=10,
            bed_slope=0.001,
        )
        states = compute_backwater(sections, discharge, downstream_level=1.0)
        depths = [state.depth for state in states]
        self.assertTrue(all(later > earlier for earlier, later in zip(depths, depths[1:])))
        self.assertTrue(all(state.froude < 1.0 for state in states))

    def test_esempio_sezione_utente(self):
        sections = prismatic_sections(
            USER_POINTS,
            USER_N,
            length=1000.0,
            reach_count=20,
            bed_slope=0.0005,
        )
        states = compute_backwater(sections, discharge=10.0, downstream_level=2.5)
        self.assertEqual(len(states), 21)
        self.assertAlmostEqual(states[0].friction_slope, 9.683373089260231e-05, places=12)
        self.assertAlmostEqual(states[-1].water_level, 2.627760622470376, places=6)
        self.assertAlmostEqual(states[-1].depth, 2.127760622470376, places=6)
        self.assertAlmostEqual(states[-1].froude, 0.13624680337506356, places=6)
        self.assertAlmostEqual(states[0].equivalent_strickler_k, 31.570140828009336)
        self.assertAlmostEqual(states[-1].equivalent_strickler_k, 31.937809091876534)
        for state in states:
            self.assertAlmostEqual(
                state.equivalent_strickler_k,
                1.0 / state.equivalent_manning_n,
            )
        self.assertTrue(all(state.froude < 1.0 for state in states))
        self.assertLess(max(abs(state.energy_residual) for state in states), 1e-6)

    def test_convergenza_aumentando_i_tratti(self):
        levels = []
        for reach_count in (20, 40):
            sections = prismatic_sections(
                USER_POINTS,
                USER_N,
                length=1000.0,
                reach_count=reach_count,
                bed_slope=0.0005,
            )
            states = compute_backwater(sections, 10.0, 2.5)
            levels.append(states[-1].water_level)
        self.assertLess(abs(levels[0] - levels[1]), 1e-5)

    def test_rifiuta_condizione_a_valle_supercritica(self):
        sections = prismatic_sections(
            RECTANGULAR_POINTS,
            RECTANGULAR_N,
            length=100.0,
            reach_count=2,
            bed_slope=0.001,
        )
        with self.assertRaisesRegex(ValueError, "critico o supercritico"):
            compute_backwater(sections, rectangular_discharge(), downstream_level=0.2)

    def test_rifiuta_sezione_non_sufficiente(self):
        sections = prismatic_sections(
            RECTANGULAR_POINTS,
            RECTANGULAR_N,
            length=100.0,
            reach_count=2,
            bed_slope=0.001,
        )
        with self.assertRaisesRegex(ValueError, "critico o supercritico"):
            compute_backwater(sections, discharge=1000.0, downstream_level=2.0)

    def test_rifiuta_esondazione(self):
        points = [(0.0, 1.3), (0.0, 0.0), (4.0, 0.0), (4.0, 1.3)]
        sections = prismatic_sections(
            points,
            RECTANGULAR_N,
            length=500.0,
            reach_count=20,
            bed_slope=0.001,
        )
        with self.assertRaisesRegex(ValueError, "esondazione"):
            compute_backwater(sections, rectangular_discharge(), downstream_level=1.0)

    def test_rifiuta_dislivello_senza_profilo_subcritico(self):
        downstream = BackwaterSection(
            0.0,
            CrossSection(RECTANGULAR_POINTS),
            tuple(RECTANGULAR_N),
        )
        raised_points = [(x, z + 10.0) for x, z in RECTANGULAR_POINTS]
        upstream = BackwaterSection(
            100.0,
            CrossSection(raised_points),
            tuple(RECTANGULAR_N),
        )
        with self.assertRaisesRegex(ValueError, "non esiste un profilo"):
            compute_backwater(
                [downstream, upstream],
                rectangular_discharge(),
                downstream_level=2.0,
            )

    def test_input_idraulici_non_validi(self):
        sections = prismatic_sections(
            RECTANGULAR_POINTS,
            RECTANGULAR_N,
            length=100.0,
            reach_count=2,
            bed_slope=0.001,
        )
        for discharge in (0.0, -1.0, float("nan")):
            with self.subTest(discharge=discharge):
                with self.assertRaises(ValueError):
                    compute_backwater(sections, discharge, 1.5)
        with self.assertRaises(ValueError):
            compute_backwater(sections, 1.0, 1.5, alpha=0.0)
        with self.assertRaises(ValueError):
            compute_backwater(sections, 1.0, -1.0)
        with self.assertRaises(ValueError):
            compute_backwater(sections[:1], 1.0, 1.5)
        with self.assertRaises(ValueError):
            compute_backwater(list(reversed(sections)), 1.0, 1.5)


class TestSupercritical(unittest.TestCase):
    def setUp(self):
        self.slope = 0.02
        self.depth = 0.5
        self.discharge = rectangular_discharge(self.depth, self.slope)
        self.sections = prismatic_sections(
            RECTANGULAR_POINTS,
            RECTANGULAR_N,
            length=100.0,
            reach_count=4,
            bed_slope=self.slope,
        )
        self.upstream_level = self.sections[-1].bed_level + self.depth

    def test_moto_uniforme_supercritico_rettangolare(self):
        states = compute_supercritical(
            self.sections,
            self.discharge,
            self.upstream_level,
        )
        self.assertEqual(
            [state.chainage for state in states],
            [0.0, 25.0, 50.0, 75.0, 100.0],
        )
        for state in states:
            self.assertAlmostEqual(state.depth, self.depth, places=6)
            self.assertGreater(state.froude, 1.0)
            self.assertLess(abs(state.energy_residual), 1e-7)
        for downstream, upstream in zip(states, states[1:]):
            distance = upstream.chainage - downstream.chainage
            expected = (
                upstream.total_head
                - downstream.total_head
                - distance
                * (downstream.friction_slope + upstream.friction_slope)
                * 0.5
            )
            self.assertAlmostEqual(upstream.energy_residual, expected, places=12)

    def test_rifiuta_condizione_a_monte_subcritica(self):
        with self.assertRaisesRegex(ValueError, "critico o subcritico"):
            compute_supercritical(
                self.sections,
                self.discharge,
                self.sections[-1].bed_level + 2.0,
            )

    def test_esclude_risalto_idraulico(self):
        raised_points = [(x, z + 10.0) for x, z in RECTANGULAR_POINTS]
        sections = [
            BackwaterSection(
                0.0,
                CrossSection(raised_points),
                tuple(RECTANGULAR_N),
            ),
            BackwaterSection(
                100.0,
                CrossSection(RECTANGULAR_POINTS),
                tuple(RECTANGULAR_N),
            ),
        ]
        with self.assertRaisesRegex(ValueError, "risalto idraulic"):
            compute_supercritical(sections, self.discharge, self.depth)

    def test_input_supercritici_non_validi(self):
        for discharge in (0.0, -1.0, float("nan")):
            with self.subTest(discharge=discharge):
                with self.assertRaises(ValueError):
                    compute_supercritical(
                        self.sections,
                        discharge,
                        self.upstream_level,
                    )
        with self.assertRaises(ValueError):
            compute_supercritical(
                self.sections,
                self.discharge,
                self.upstream_level,
                alpha=0.0,
            )
        with self.assertRaises(ValueError):
            compute_supercritical(
                self.sections[:1],
                self.discharge,
                self.upstream_level,
            )
        with self.assertRaises(ValueError):
            compute_supercritical(
                list(reversed(self.sections)),
                self.discharge,
                self.upstream_level,
            )
        with self.assertRaisesRegex(ValueError, "esondazione"):
            compute_supercritical(
                self.sections,
                self.discharge,
                self.sections[-1].top_level + 1.0,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
