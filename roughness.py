"""Scabrezza di sezione e moto uniforme in unita' SI.

La classe Roughness memorizza il coefficiente n di Manning, uniforme oppure
equivalente secondo il metodo di Einstein-Banks:

n_c = sqrt(sum(P_i * n_i^2) / P)

con P_i perimetro bagnato della porzione i, n_i relativa scabrezza di
Manning e P = sum(P_i). Le porzioni asciutte hanno P_i = 0 e non
contribuiscono.

Le formule di moto uniforme applicate sono:

Q = (A / n) * R^(2/3) * sqrt(S_f)
K_s = 1 / n
C = K_s * R^(1/6)

con Q portata [m3/s], A area bagnata [m2], R raggio idraulico [m],
S_f cadente di attrito [m/m], K_s coefficiente di Strickler
[m^(1/3)/s] e C coefficiente di Chézy [m^(1/2)/s].

Il coefficiente di Chézy equivalente dipende dal raggio idraulico:
la conversione da C a n e' quindi valida per il raggio assegnato.
Le portate e le cadenti sono assunte positive nel verso di percorrenza.
"""

from dataclasses import dataclass
from math import isfinite, sqrt
from typing import Sequence


def _require_positive(value: float, name: str) -> None:
    if not isfinite(value) or value <= 0.0:
        raise ValueError(f"{name} deve essere finito e maggiore di zero")


def _require_nonnegative(value: float, name: str) -> None:
    if not isfinite(value) or value < 0.0:
        raise ValueError(f"{name} deve essere finito e non negativo")


@dataclass(frozen=True)
class Roughness:
    """Scabrezza uniforme o equivalente espressa tramite Manning n."""

    manning_n: float

    def __post_init__(self) -> None:
        _require_positive(self.manning_n, "il coefficiente di Manning")

    @property
    def strickler_k(self) -> float:
        """Coefficiente di Strickler K_s = 1/n."""
        return 1.0 / self.manning_n

    @classmethod
    def from_strickler(cls, strickler_k: float) -> "Roughness":
        """Crea la scabrezza dal coefficiente di Strickler K_s."""
        _require_positive(strickler_k, "il coefficiente di Strickler")
        return cls(1.0 / strickler_k)

    @classmethod
    def from_einstein(
        cls,
        portion_perimeters: Sequence[float],
        portion_manning_n: Sequence[float],
    ) -> "Roughness":
        """Calcola n equivalente con il metodo di Einstein-Banks.

        Gli elementi delle due sequenze corrispondono alle stesse porzioni
        del contorno. I perimetri nulli rappresentano porzioni asciutte.
        """
        perimeters = list(portion_perimeters)
        manning_values = list(portion_manning_n)
        if not perimeters:
            raise ValueError("serve almeno una porzione di sezione")
        if len(perimeters) != len(manning_values):
            raise ValueError(
                f"servono {len(perimeters)} coefficienti di Manning, "
                f"ricevuti {len(manning_values)}"
            )

        total_perimeter = 0.0
        weighted_squares = 0.0
        for index, (perimeter, manning_n) in enumerate(
            zip(perimeters, manning_values),
            start=1,
        ):
            if not isfinite(perimeter) or perimeter < 0.0:
                raise ValueError(
                    f"il perimetro della porzione {index} deve essere "
                    "finito e non negativo"
                )
            _require_positive(
                manning_n,
                f"il coefficiente di Manning della porzione {index}",
            )
            total_perimeter += perimeter
            weighted_squares += perimeter * manning_n ** 2

        if total_perimeter <= 0.0:
            raise ValueError(
                "almeno una porzione deve avere perimetro bagnato "
                "maggiore di zero"
            )
        return cls(sqrt(weighted_squares / total_perimeter))

    def chezy_c(self, hydraulic_radius: float) -> float:
        """Coefficiente di Chézy equivalente al raggio idraulico dato."""
        _require_positive(hydraulic_radius, "il raggio idraulico")
        return self.strickler_k * hydraulic_radius ** (1.0 / 6.0)

    @classmethod
    def from_chezy(
        cls, chezy_c: float, hydraulic_radius: float
    ) -> "Roughness":
        """Converte C di Chézy in n di Manning al raggio idraulico dato."""
        _require_positive(chezy_c, "il coefficiente di Chézy")
        _require_positive(hydraulic_radius, "il raggio idraulico")
        return cls(hydraulic_radius ** (1.0 / 6.0) / chezy_c)

    def conveyance(self, area: float, hydraulic_radius: float) -> float:
        """Convoglianza di Manning K = Q / sqrt(S_f)."""
        _require_positive(area, "l'area bagnata")
        _require_positive(hydraulic_radius, "il raggio idraulico")
        return area * hydraulic_radius ** (2.0 / 3.0) / self.manning_n

    def discharge(
        self,
        area: float,
        hydraulic_radius: float,
        friction_slope: float,
    ) -> float:
        """Portata di moto uniforme Q = K * sqrt(S_f)."""
        _require_nonnegative(friction_slope, "la cadente di attrito")
        return self.conveyance(area, hydraulic_radius) * sqrt(friction_slope)

    def friction_slope(
        self,
        discharge: float,
        area: float,
        hydraulic_radius: float,
    ) -> float:
        """Cadente di attrito S_f = (Q / K)^2."""
        _require_nonnegative(discharge, "la portata")
        conveyance = self.conveyance(area, hydraulic_radius)
        return (discharge / conveyance) ** 2
