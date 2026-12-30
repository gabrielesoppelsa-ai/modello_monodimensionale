"""Geometria delle sezioni trasversali.

Sezione descritta da 3 a 10 punti (x, z) con ascisse non decrescenti
da sinistra a destra guardando a valle. Sono ammesse pareti verticali
(due punti con la stessa ascissa). Le quote z sono assolute.

Il pelo libero e' una quota orizzontale: il modulo calcola area bagnata,
perimetro bagnato (escluso il pelo libero), raggio idraulico, larghezza
allo specchio e profondita' massima. Sezioni composte (alveo + golene) e
piu' specchi d'acqua separati da arginelli emersi sono gestiti
automaticamente.

portion_perimeters contiene il perimetro bagnato di ciascun segmento,
nello stesso ordine delle coppie di punti consecutivi: l'elemento i si
riferisce al tratto dal punto i al punto i+1 ed e' nullo se il tratto e'
asciutto. Questi valori permettono di assegnare una scabrezza diversa a
ogni porzione del contorno. surface_spans contiene le coppie di ascisse
che delimitano gli specchi d'acqua, utili per disegnarli.

Convezioni sui casi degeneri (pelo libero esattamente radente a un vertice):
- livello che tocca un vertice interno: convenzione "appena sommerso";
- livello in sommita' sezione: convenzione "appena prima di esondare";
- oltre la sommita': errore (esondazione non modellata in questo modulo).
"""

from dataclasses import dataclass
from math import hypot
from typing import List, Tuple

Point = Tuple[float, float]


@dataclass(frozen=True)
class WetGeometry:
    """Grandezze geometriche della sezione bagnata a un dato livello."""

    level: float
    area: float
    wet_perimeter: float
    hydraulic_radius: float
    top_width: float
    max_depth: float
    portion_perimeters: Tuple[float, ...] = ()
    surface_spans: Tuple[Tuple[float, float], ...] = ()

    @property
    def hydraulic_depth(self) -> float:
        """Profondita' idraulica A/T, utile per il numero di Froude."""
        return self.area / self.top_width if self.top_width > 0 else 0.0

    @property
    def is_dry(self) -> bool:
        return self.area == 0.0


class CrossSection:
    """Sezione trasversale poligonale fino a 10 punti."""

    MAX_POINTS = 10
    MIN_POINTS = 3

    def __init__(self, points: List[Point]):
        pts = [(float(x), float(z)) for x, z in points]
        if not self.MIN_POINTS <= len(pts) <= self.MAX_POINTS:
            raise ValueError(
                f"servono da {self.MIN_POINTS} a {self.MAX_POINTS} punti, "
                f"ricevuti {len(pts)}"
            )
        for (x1, z1), (x2, z2) in zip(pts, pts[1:]):
            if x2 < x1:
                raise ValueError(
                    f"ascisse non crescenti: ({x1}, {z1}) -> ({x2}, {z2}). "
                    "I punti devono essere ordinati da sinistra a destra."
                )
            if x2 == x1 and z2 == z1:
                raise ValueError(f"punto duplicato: ({x1}, {z1})")
        self._points = pts
        self._z_min = min(z for _, z in pts)
        self._z_max = max(z for _, z in pts)

    @classmethod
    def from_lists(cls, xs: List[float], zs: List[float]) -> "CrossSection":
        if len(xs) != len(zs):
            raise ValueError("xs e zs devono avere la stessa lunghezza")
        return cls(list(zip(xs, zs)))

    @property
    def points(self) -> List[Point]:
        return list(self._points)

    @property
    def segment_count(self) -> int:
        return len(self._points) - 1

    @property
    def bed_level(self) -> float:
        return self._z_min

    @property
    def top_level(self) -> float:
        return self._z_max

    def geometry_at_depth(self, depth: float) -> WetGeometry:
        """Geometria assegnando la profondita' dal punto piu' basso."""
        return self.geometry(self._z_min + depth)

    def geometry(self, level: float) -> WetGeometry:
        """Geometria della parte bagnata con pelo libero alla quota data."""
        level = float(level)
        z_min, z_max = self._z_min, self._z_max
        tol = 1e-9 * max(1.0, abs(z_min), abs(z_max))

        if level > z_max + tol:
            raise ValueError(
                f"pelo libero a quota {level} oltre la sommita' della sezione "
                f"({z_max}): esondazione non modellata"
            )
        if level <= z_min + tol:
            return WetGeometry(
                level=level,
                area=0.0,
                wet_perimeter=0.0,
                hydraulic_radius=0.0,
                top_width=0.0,
                max_depth=0.0,
                portion_perimeters=(0.0,) * self.segment_count,
            )

        if level >= z_max - tol:
            effective = z_max - tol
        elif any(abs(z - level) <= tol for _, z in self._points):
            effective = level + tol
        else:
            effective = level

        area = 0.0
        perimeter = 0.0
        portion_perimeters = [0.0] * self.segment_count
        crossings: List[float] = []

        for index, ((x1, z1), (x2, z2)) in enumerate(
            zip(self._points, self._points[1:])
        ):
            portion_perimeter = 0.0
            if z1 <= effective and z2 <= effective:
                area += (x2 - x1) * ((effective - z1) + (effective - z2)) / 2.0
                portion_perimeter = hypot(x2 - x1, z2 - z1)
                perimeter += portion_perimeter
            elif z1 > effective and z2 > effective:
                continue
            else:
                t = (effective - z1) / (z2 - z1)
                xc = x1 + t * (x2 - x1)
                crossings.append(xc)
                if z1 <= effective:
                    area += (xc - x1) * (effective - z1) / 2.0
                    portion_perimeter = hypot(xc - x1, effective - z1)
                else:
                    area += (x2 - xc) * (effective - z2) / 2.0
                    portion_perimeter = hypot(x2 - xc, effective - z2)
                perimeter += portion_perimeter
            portion_perimeters[index] = portion_perimeter

        if len(crossings) % 2 != 0:
            raise RuntimeError(
                "numero dispari di intersezioni col pelo libero: "
                "controllare la sezione"
            )
        crossings.sort()
        surface_spans = tuple(
            (crossings[i], crossings[i + 1])
            for i in range(0, len(crossings), 2)
        )
        top_width = sum(end - start for start, end in surface_spans)

        max_depth = level - z_min
        radius = area / perimeter if perimeter > 0 else 0.0
        return WetGeometry(
            level=level,
            area=area,
            wet_perimeter=perimeter,
            hydraulic_radius=radius,
            top_width=top_width,
            max_depth=max_depth,
            portion_perimeters=tuple(portion_perimeters),
            surface_spans=surface_spans,
        )
