"""Profili di moto permanentemente variato con il metodo Standard Step.

Le sezioni sono ordinate per progressiva crescente da valle verso monte.
Le quote dei punti e del pelo libero sono assolute. Per ogni tratto si risolve

E_monte - E_valle = dx * (S_f,valle + S_f,monte) / 2

con E = quota del pelo libero + alpha * V^2 / (2 g). La cadente di attrito
e' quella di Manning, con scabrezza equivalente di Einstein-Banks ricalcolata
al livello di ciascuna sezione. Sono esclusi gli urti e le perdite localizzate.
Il numero di Froude restituito e' V / sqrt(g A / T); la condizione critica
usa alpha * Fr^2 = 1. Ogni stato riporta n_eq e K_s,eq = 1 / n_eq.

Il calcolo subcritico parte dal livello assegnato a valle e procede verso
monte; quello supercritico parte dal livello assegnato a monte e procede
verso valle. Per entrambi e' richiesto un unico livello critico. Se il
profilo raggiunge il critico, se nel ramo supercritico serve un risalto
idraulico o se serve un pelo libero oltre la sommita', il calcolo si
interrompe con un errore invece di restituire una soluzione non valida.
"""

from dataclasses import dataclass, replace
from math import isfinite, sqrt
from typing import List, Sequence, Tuple

from geometry import CrossSection, Point
from roughness import Roughness

DEFAULT_GRAVITY = 9.81
DEFAULT_ALPHA = 1.0
DEFAULT_LEVEL_TOLERANCE = 1e-7
DEFAULT_MAX_ITERATIONS = 100
MAX_REACHES = 100


def _require_finite(value: float, name: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} deve essere un numero valido") from None
    if not isfinite(number):
        raise ValueError(f"{name} deve essere finito")
    return number


def _require_positive(value: float, name: str) -> float:
    number = _require_finite(value, name)
    if number <= 0.0:
        raise ValueError(f"{name} deve essere maggiore di zero")
    return number


@dataclass(frozen=True)
class BackwaterSection:
    """Sezione trasversale collocata a una progressiva da valle verso monte."""

    chainage: float
    cross_section: CrossSection
    manning_values: Tuple[float, ...]

    def __post_init__(self) -> None:
        chainage = _require_finite(self.chainage, "la progressiva")
        if not isinstance(self.cross_section, CrossSection):
            raise ValueError("cross_section deve essere una CrossSection")
        try:
            values = tuple(float(value) for value in self.manning_values)
        except (TypeError, ValueError):
            raise ValueError("i coefficienti di Manning devono essere numerici") from None
        if len(values) != self.cross_section.segment_count:
            raise ValueError(
                f"servono {self.cross_section.segment_count} coefficienti di Manning, "
                f"ricevuti {len(values)}"
            )
        for index, value in enumerate(values, start=1):
            _require_positive(
                value,
                f"il coefficiente di Manning della porzione {index}",
            )
        object.__setattr__(self, "chainage", chainage)
        object.__setattr__(self, "manning_values", values)

    @property
    def bed_level(self) -> float:
        return self.cross_section.bed_level

    @property
    def top_level(self) -> float:
        return self.cross_section.top_level


@dataclass(frozen=True)
class BackwaterState:
    """Grandezze idrauliche in una sezione del profilo."""

    chainage: float
    water_level: float
    bed_level: float
    depth: float
    area: float
    hydraulic_radius: float
    top_width: float
    velocity: float
    froude: float
    friction_slope: float
    conveyance: float
    equivalent_manning_n: float
    equivalent_strickler_k: float
    total_head: float
    energy_residual: float = 0.0


def _state(
    section: BackwaterSection,
    level: float,
    discharge: float,
    alpha: float,
    gravity: float,
) -> BackwaterState:
    geometry = section.cross_section.geometry(level)
    if (
        geometry.is_dry
        or geometry.area <= 0.0
        or geometry.wet_perimeter <= 0.0
        or geometry.top_width <= 0.0
    ):
        raise ValueError(
            f"la sezione alla progressiva {section.chainage:g} e' asciutta "
            "o non ha uno specchio d'acqua valido"
        )
    roughness = Roughness.from_einstein(
        geometry.portion_perimeters,
        section.manning_values,
    )
    conveyance = roughness.conveyance(
        geometry.area,
        geometry.hydraulic_radius,
    )
    friction_slope = roughness.friction_slope(
        discharge,
        geometry.area,
        geometry.hydraulic_radius,
    )
    velocity = discharge / geometry.area
    froude = velocity / sqrt(gravity * geometry.hydraulic_depth)
    total_head = level + alpha * velocity ** 2 / (2.0 * gravity)
    return BackwaterState(
        chainage=section.chainage,
        water_level=level,
        bed_level=section.bed_level,
        depth=geometry.max_depth,
        area=geometry.area,
        hydraulic_radius=geometry.hydraulic_radius,
        top_width=geometry.top_width,
        velocity=velocity,
        froude=froude,
        friction_slope=friction_slope,
        conveyance=conveyance,
        equivalent_manning_n=roughness.manning_n,
        equivalent_strickler_k=roughness.strickler_k,
        total_head=total_head,
    )


def _critical_level(
    section: BackwaterSection,
    discharge: float,
    alpha: float,
    gravity: float,
    level_tolerance: float,
    max_iterations: int,
) -> float:
    bed = section.bed_level
    top = section.top_level
    span = top - bed
    if span <= 0.0:
        raise ValueError(
            f"la sezione alla progressiva {section.chainage:g} ha altezza nulla"
        )
    geometry_tolerance = 1e-9 * max(1.0, abs(bed), abs(top))
    low = bed + max(10.0 * geometry_tolerance, span * 1e-7)
    if low >= top:
        low = bed + span * 0.5

    def critical_function(level: float) -> float:
        state = _state(section, level, discharge, alpha, gravity)
        return alpha * state.froude ** 2 - 1.0

    low_value = critical_function(low)
    top_value = critical_function(top)
    if top_value >= 0.0:
        raise ValueError(
            f"alla progressiva {section.chainage:g} il flusso resterebbe "
            "critico o supercritico anche con il pelo libero in sommita'"
        )
    if low_value < 0.0:
        raise ValueError(
            f"alla progressiva {section.chainage:g} il livello critico e' "
            "troppo vicino al fondo per essere risolto numericamente"
        )

    levels = {low, top}
    for index in range(1, 256):
        levels.add(low + (top - low) * index / 256.0)
    for _, elevation in section.cross_section.points:
        if low < elevation < top:
            levels.add(elevation)
    ordered_levels = sorted(levels)

    brackets: List[Tuple[float, float, float, float]] = []
    previous_level = ordered_levels[0]
    previous_value = critical_function(previous_level)
    for level in ordered_levels[1:]:
        value = critical_function(level)
        if (previous_value > 0.0 and value <= 0.0) or (
            previous_value < 0.0 and value >= 0.0
        ):
            brackets.append((previous_level, level, previous_value, value))
        previous_level = level
        previous_value = value

    if len(brackets) != 1:
        raise ValueError(
            f"alla progressiva {section.chainage:g} il livello critico non e' "
            "unico o non e' stato individuato; la sezione richiede una "
            "verifica specialistica"
        )

    lower, upper, lower_value, upper_value = brackets[0]
    if lower_value == 0.0:
        return lower
    if upper_value == 0.0:
        return upper
    for _ in range(max_iterations):
        middle = (lower + upper) * 0.5
        middle_value = critical_function(middle)
        if abs(middle_value) <= 1e-12 or upper - lower <= level_tolerance:
            return middle
        if middle_value > 0.0:
            lower = middle
        else:
            upper = middle
    return (lower + upper) * 0.5


def compute_backwater(
    sections: Sequence[BackwaterSection],
    discharge: float,
    downstream_level: float,
    alpha: float = DEFAULT_ALPHA,
    gravity: float = DEFAULT_GRAVITY,
    level_tolerance: float = DEFAULT_LEVEL_TOLERANCE,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
) -> List[BackwaterState]:
    """Calcola il profilo subcritico da valle verso monte."""
    discharge = _require_positive(discharge, "la portata")
    downstream_level = _require_finite(downstream_level, "il livello a valle")
    alpha = _require_positive(alpha, "il coefficiente alpha")
    gravity = _require_positive(gravity, "l'accelerazione di gravita'")
    level_tolerance = _require_positive(
        level_tolerance,
        "la tolleranza sul livello",
    )
    if (
        isinstance(max_iterations, bool)
        or not isinstance(max_iterations, int)
        or max_iterations <= 0
    ):
        raise ValueError("il numero massimo di iterazioni deve essere un intero positivo")

    ordered_sections = list(sections)
    if len(ordered_sections) < 2:
        raise ValueError("servono almeno due sezioni per calcolare il profilo")
    for previous, current in zip(ordered_sections, ordered_sections[1:]):
        if current.chainage <= previous.chainage:
            raise ValueError(
                "le progressive devono crescere strettamente da valle verso monte"
            )

    first = ordered_sections[0]
    first_state = _state(first, downstream_level, discharge, alpha, gravity)
    if alpha * first_state.froude ** 2 >= 1.0:
        raise ValueError(
            "il livello assegnato a valle produce flusso critico o supercritico: "
            "per questi profili serve una condizione al contorno a monte"
        )
    states = [first_state]

    for section in ordered_sections[1:]:
        downstream = states[-1]
        distance = section.chainage - downstream.chainage
        critical = _critical_level(
            section,
            discharge,
            alpha,
            gravity,
            level_tolerance,
            max_iterations,
        )

        def residual(level: float) -> float:
            upstream = _state(section, level, discharge, alpha, gravity)
            return (
                upstream.total_head
                - downstream.total_head
                - distance
                * (downstream.friction_slope + upstream.friction_slope)
                * 0.5
            )

        lower = critical
        upper = section.top_level
        lower_residual = residual(lower)
        upper_residual = residual(upper)
        energy_tolerance = 1e-9 * max(
            1.0,
            abs(downstream.total_head),
            abs(section.bed_level),
            abs(section.top_level),
        )
        if lower_residual >= -energy_tolerance:
            raise ValueError(
                f"alla progressiva {section.chainage:g} non esiste un profilo "
                "subcritico: il tratto richiederebbe flusso critico o supercritico"
            )
        if upper_residual <= energy_tolerance:
            raise ValueError(
                f"alla progressiva {section.chainage:g} il profilo richiederebbe "
                "un pelo libero oltre la sommita' della sezione; esondazione "
                "non modellata"
            )

        for _ in range(max_iterations):
            middle = (lower + upper) * 0.5
            middle_residual = residual(middle)
            if middle_residual > 0.0:
                upper = middle
            else:
                lower = middle
            if upper - lower <= level_tolerance:
                break
        level = (lower + upper) * 0.5
        upstream = _state(section, level, discharge, alpha, gravity)
        if alpha * upstream.froude ** 2 >= 1.0:
            raise ValueError(
                f"alla progressiva {section.chainage:g} il profilo raggiunge "
                "il flusso critico"
            )
        energy_residual = residual(level)
        states.append(replace(upstream, energy_residual=energy_residual))

    return states


def compute_supercritical(
    sections: Sequence[BackwaterSection],
    discharge: float,
    upstream_level: float,
    alpha: float = DEFAULT_ALPHA,
    gravity: float = DEFAULT_GRAVITY,
    level_tolerance: float = DEFAULT_LEVEL_TOLERANCE,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
) -> List[BackwaterState]:
    """Calcola da monte verso valle e restituisce progressive crescenti."""
    discharge = _require_positive(discharge, "la portata")
    upstream_level = _require_finite(upstream_level, "il livello a monte")
    alpha = _require_positive(alpha, "il coefficiente alpha")
    gravity = _require_positive(gravity, "l'accelerazione di gravita'")
    level_tolerance = _require_positive(
        level_tolerance,
        "la tolleranza sul livello",
    )
    if (
        isinstance(max_iterations, bool)
        or not isinstance(max_iterations, int)
        or max_iterations <= 0
    ):
        raise ValueError("il numero massimo di iterazioni deve essere un intero positivo")

    ordered_sections = list(sections)
    if len(ordered_sections) < 2:
        raise ValueError("servono almeno due sezioni per calcolare il profilo")
    for previous, current in zip(ordered_sections, ordered_sections[1:]):
        if current.chainage <= previous.chainage:
            raise ValueError(
                "le progressive devono crescere strettamente da valle verso monte"
            )

    first = ordered_sections[-1]
    first_state = _state(first, upstream_level, discharge, alpha, gravity)
    first_critical = _critical_level(
        first,
        discharge,
        alpha,
        gravity,
        level_tolerance,
        max_iterations,
    )
    if upstream_level >= first_critical or alpha * first_state.froude ** 2 <= 1.0:
        raise ValueError(
            "il livello assegnato a monte produce flusso critico o subcritico: "
            "per il profilo supercritico serve un livello a monte inferiore "
            "al livello critico"
        )
    states = [first_state]

    for section in reversed(ordered_sections[:-1]):
        upstream = states[-1]
        distance = upstream.chainage - section.chainage
        critical = _critical_level(
            section,
            discharge,
            alpha,
            gravity,
            level_tolerance,
            max_iterations,
        )
        bed = section.bed_level
        top = section.top_level
        geometry_tolerance = 1e-9 * max(1.0, abs(bed), abs(top))
        lower = bed + max(10.0 * geometry_tolerance, (top - bed) * 1e-7)

        def residual(level: float) -> float:
            downstream = _state(section, level, discharge, alpha, gravity)
            return (
                upstream.total_head
                - downstream.total_head
                - distance
                * (upstream.friction_slope + downstream.friction_slope)
                * 0.5
            )

        upper = critical
        lower_residual = residual(lower)
        upper_residual = residual(upper)
        energy_tolerance = 1e-9 * max(
            1.0,
            abs(upstream.total_head),
            abs(section.bed_level),
            abs(section.top_level),
        )
        if lower >= upper or lower_residual >= -energy_tolerance:
            raise ValueError(
                f"alla progressiva {section.chainage:g} il livello supercritico "
                "e' troppo vicino al fondo per essere risolto numericamente"
            )
        if upper_residual <= energy_tolerance:
            raise ValueError(
                f"alla progressiva {section.chainage:g} non esiste un profilo "
                "supercritico senza risalto idraulico: il tratto richiederebbe "
                "flusso critico o subcritico"
            )

        for _ in range(max_iterations):
            middle = (lower + upper) * 0.5
            middle_residual = residual(middle)
            if abs(middle_residual) <= energy_tolerance:
                lower = middle
                upper = middle
                break
            if middle_residual > 0.0:
                upper = middle
            else:
                lower = middle
        level = (lower + upper) * 0.5
        downstream = _state(section, level, discharge, alpha, gravity)
        if alpha * downstream.froude ** 2 <= 1.0:
            raise ValueError(
                f"alla progressiva {section.chainage:g} il profilo raggiunge "
                "il flusso critico: il risalto idraulico non e' modellato"
            )
        states.append(downstream)

    states.reverse()
    for index in range(1, len(states)):
        downstream = states[index - 1]
        upstream = states[index]
        distance = upstream.chainage - downstream.chainage
        energy_residual = (
            upstream.total_head
            - downstream.total_head
            - distance
            * (downstream.friction_slope + upstream.friction_slope)
            * 0.5
        )
        states[index] = replace(upstream, energy_residual=energy_residual)
    return states


def prismatic_sections(
    points: Sequence[Point],
    manning_values: Sequence[float],
    length: float,
    reach_count: int,
    bed_slope: float,
) -> List[BackwaterSection]:
    """Crea sezioni uguali traslate verticalmente con pendenza costante."""
    length = _require_positive(length, "la lunghezza del canale")
    bed_slope = _require_finite(bed_slope, "la pendenza del fondo")
    if (
        isinstance(reach_count, bool)
        or not isinstance(reach_count, int)
        or not 1 <= reach_count <= MAX_REACHES
    ):
        raise ValueError(
            f"il numero di tratti deve essere un intero da 1 a {MAX_REACHES}"
        )
    base_section = CrossSection(list(points))
    values = tuple(manning_values)
    distance = length / reach_count
    sections: List[BackwaterSection] = []
    for index in range(reach_count + 1):
        chainage = length if index == reach_count else index * distance
        shifted_points = [
            (x, z + bed_slope * chainage)
            for x, z in base_section.points
        ]
        sections.append(
            BackwaterSection(
                chainage=chainage,
                cross_section=CrossSection(shifted_points),
                manning_values=values,
            )
        )
    return sections
