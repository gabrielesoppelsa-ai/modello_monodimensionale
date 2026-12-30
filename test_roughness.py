import unittest
from math import sqrt

from geometry import CrossSection
from roughness import Roughness


class TestRoughness(unittest.TestCase):
    def test_manning_strickler(self):
        roughness = Roughness(0.030)
        self.assertAlmostEqual(roughness.strickler_k, 1.0 / 0.030)
        self.assertAlmostEqual(
            Roughness.from_strickler(roughness.strickler_k).manning_n,
            0.030,
        )
        self.assertAlmostEqual(Roughness.from_strickler(40.0).manning_n, 0.025)

    def test_einstein_banks_formula(self):
        roughness = Roughness.from_einstein(
            [1.0, 1.0],
            [0.020, 0.040],
        )
        self.assertAlmostEqual(roughness.manning_n, sqrt(0.001))

    def test_einstein_banks_ignores_dry_portions(self):
        roughness = Roughness.from_einstein(
            [0.0, 2.0],
            [0.010, 0.030],
        )
        self.assertAlmostEqual(roughness.manning_n, 0.030)

    def test_einstein_banks_uniform_roughness(self):
        roughness = Roughness.from_einstein(
            [1.0, 4.0, 1.0],
            [0.030, 0.030, 0.030],
        )
        self.assertAlmostEqual(roughness.manning_n, 0.030)

    def test_einstein_banks_changes_with_water_level(self):
        section = CrossSection([(0, 2), (0, 0), (4, 0), (4, 2)])
        manning_values = [0.040, 0.020, 0.040]
        low_level = section.geometry(1.0)
        high_level = section.geometry(2.0)
        low_roughness = Roughness.from_einstein(
            low_level.portion_perimeters,
            manning_values,
        )
        high_roughness = Roughness.from_einstein(
            high_level.portion_perimeters,
            manning_values,
        )
        self.assertAlmostEqual(low_roughness.manning_n, sqrt(0.0008))
        self.assertAlmostEqual(high_roughness.manning_n, sqrt(0.001))

    def test_einstein_banks_trapezoidal_regression(self):
        section = CrossSection([(-4.5, 3), (0, 0), (5, 0), (9.5, 3)])
        geometry = section.geometry_at_depth(2.3839)
        uniform = Roughness(0.030)
        equivalent = Roughness.from_einstein(
            geometry.portion_perimeters,
            [0.030, 0.030, 0.030],
        )
        self.assertAlmostEqual(equivalent.manning_n, uniform.manning_n)
        self.assertAlmostEqual(
            equivalent.discharge(
                geometry.area,
                geometry.hydraulic_radius,
                0.0005,
            ),
            uniform.discharge(
                geometry.area,
                geometry.hydraulic_radius,
                0.0005,
            ),
        )

    def test_chezy_round_trip(self):
        roughness = Roughness(0.030)
        radius = 1.5
        chezy_c = roughness.chezy_c(radius)
        self.assertAlmostEqual(chezy_c, radius ** (1.0 / 6.0) / 0.030)
        self.assertAlmostEqual(
            Roughness.from_chezy(chezy_c, radius).manning_n,
            0.030,
        )

    def test_discharge_and_friction_slope(self):
        roughness = Roughness(0.5)
        self.assertAlmostEqual(roughness.conveyance(2.0, 1.0), 4.0)
        self.assertAlmostEqual(roughness.discharge(2.0, 1.0, 0.25), 2.0)
        self.assertAlmostEqual(roughness.friction_slope(2.0, 2.0, 1.0), 0.25)

    def test_manning_chezy_equivalence(self):
        roughness = Roughness(0.030)
        area = 10.0
        radius = 1.5
        slope = 0.001
        chezy_c = roughness.chezy_c(radius)
        manning_q = roughness.discharge(area, radius, slope)
        chezy_q = area * chezy_c * sqrt(radius * slope)
        self.assertAlmostEqual(manning_q, chezy_q)

    def test_zero_discharge_and_slope(self):
        roughness = Roughness(0.030)
        self.assertEqual(roughness.discharge(10.0, 1.5, 0.0), 0.0)
        self.assertEqual(roughness.friction_slope(0.0, 10.0, 1.5), 0.0)

    def test_trapezoidal_channel_uniform_flow(self):
        section = CrossSection([(-4.5, 3), (0, 0), (5, 0), (9.5, 3)])
        geometry = section.geometry_at_depth(2.3839)
        roughness = Roughness(0.030)
        discharge = roughness.discharge(
            geometry.area,
            geometry.hydraulic_radius,
            0.0005,
        )
        self.assertAlmostEqual(discharge, 20.0, delta=0.01)
        self.assertAlmostEqual(
            roughness.friction_slope(
                discharge,
                geometry.area,
                geometry.hydraulic_radius,
            ),
            0.0005,
        )

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            Roughness(0.0)
        with self.assertRaises(ValueError):
            Roughness(-0.03)
        with self.assertRaises(ValueError):
            Roughness.from_strickler(0.0)
        with self.assertRaises(ValueError):
            Roughness.from_chezy(0.0, 1.0)
        roughness = Roughness(0.030)
        with self.assertRaises(ValueError):
            roughness.chezy_c(0.0)
        with self.assertRaises(ValueError):
            roughness.discharge(0.0, 1.0, 0.001)
        with self.assertRaises(ValueError):
            roughness.discharge(10.0, 0.0, 0.001)
        with self.assertRaises(ValueError):
            roughness.discharge(10.0, 1.0, -0.001)
        with self.assertRaises(ValueError):
            roughness.friction_slope(-1.0, 10.0, 1.0)

    def test_einstein_banks_invalid_input(self):
        with self.assertRaises(ValueError):
            Roughness.from_einstein([], [])
        with self.assertRaises(ValueError):
            Roughness.from_einstein([1.0, 2.0], [0.030])
        with self.assertRaises(ValueError):
            Roughness.from_einstein([1.0, -1.0], [0.030, 0.030])
        with self.assertRaises(ValueError):
            Roughness.from_einstein([0.0, 0.0], [0.030, 0.030])
        with self.assertRaises(ValueError):
            Roughness.from_einstein([1.0], [0.0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
