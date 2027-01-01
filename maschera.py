"""Maschera web locale per geometria, portata e profili di moto variato."""

import argparse
import json
import math
import re
import webbrowser
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from backwater import (
    MAX_REACHES,
    BackwaterSection,
    BackwaterState,
    compute_backwater,
    compute_supercritical,
    prismatic_sections,
)
from geometry import CrossSection
from pdf_report import PDF_CONTENT_TYPE, create_profile_pdf
from report import DOCX_CONTENT_TYPE, create_profile_docx
from roughness import Roughness

HOST = "127.0.0.1"
DEFAULT_PORT = 8765
MAX_BODY_BYTES = 64 * 1024
BASE_DIR = Path(__file__).resolve().parent
Point = Tuple[float, float]
STATIC_FILES = {
    "/": ("maschera.html", "text/html; charset=utf-8"),
    "/maschera.html": ("maschera.html", "text/html; charset=utf-8"),
    "/maschera.css": ("maschera.css", "text/css; charset=utf-8"),
    "/maschera.js": ("maschera.js", "text/javascript; charset=utf-8"),
    "/esempio-sezioni.csv": ("esempio-sezioni.csv", "text/csv; charset=utf-8"),
    "/esempio-sezioni.txt": ("esempio-sezioni.txt", "text/plain; charset=utf-8"),
}
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)
REPORT_FORMATS = {
    "/api/relazione-docx": (
        DOCX_CONTENT_TYPE,
        "relazione-profilo.docx",
        create_profile_docx,
    ),
    "/api/relazione-pdf": (
        PDF_CONTENT_TYPE,
        "relazione-profilo.pdf",
        create_profile_pdf,
    ),
}


def parse_points(text: str) -> List[Point]:
    """Legge un punto x,z per riga, accettando anche le parentesi."""
    if not isinstance(text, str):
        raise ValueError("I punti devono essere forniti come testo")
    points: List[Point] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        normalized = line.replace("(", " ").replace(")", " ")
        parts = [part for part in re.split(r"[\s,;]+", normalized) if part]
        if len(parts) != 2:
            raise ValueError(
                f"Riga {line_number}: scrivi due numeri, ad esempio -5.5, 3.0"
            )
        try:
            x, z = (float(part) for part in parts)
        except ValueError:
            raise ValueError(
                f"Riga {line_number}: x e z devono essere numeri validi"
            ) from None
        if not math.isfinite(x) or not math.isfinite(z):
            raise ValueError(f"Riga {line_number}: i valori devono essere finiti")
        points.append((x, z))
    if not points:
        raise ValueError("Inserisci almeno tre punti della sezione")
    return points


def parse_level(value: Any) -> float:
    """Converte la quota del pelo libero in un numero finito."""
    if value is None or isinstance(value, bool):
        raise ValueError("Inserisci la quota del pelo libero H")
    try:
        level = float(value)
    except (TypeError, ValueError):
        raise ValueError("La quota H deve essere un numero valido") from None
    if not math.isfinite(level):
        raise ValueError("La quota H deve essere finita")
    return level


def calculate(points_text: str, level_value: Any) -> Dict[str, Any]:
    """Esegue il calcolo geometrico e prepara i dati per il disegno."""
    section = CrossSection(parse_points(points_text))
    geometry = section.geometry(parse_level(level_value))
    return {
        "points": [list(point) for point in section.points],
        "level": geometry.level,
        "bed_level": section.bed_level,
        "top_level": section.top_level,
        "area": geometry.area,
        "wet_perimeter": geometry.wet_perimeter,
        "hydraulic_radius": geometry.hydraulic_radius,
        "top_width": geometry.top_width,
        "max_depth": geometry.max_depth,
        "portion_perimeters": list(geometry.portion_perimeters),
        "surface_spans": [list(span) for span in geometry.surface_spans],
        "is_dry": geometry.is_dry,
    }


def _parse_coefficients(text: str, name: str) -> List[float]:
    if not isinstance(text, str):
        raise ValueError(f"I coefficienti di {name} devono essere forniti come testo")
    parts = [part for part in re.split(r"[\s,;]+", text.strip()) if part]
    if not parts:
        raise ValueError(f"Inserisci un coefficiente di {name} per porzione")
    values: List[float] = []
    for index, part in enumerate(parts, start=1):
        try:
            value = float(part)
        except ValueError:
            raise ValueError(
                f"Il coefficiente di {name} {index} non è un numero valido"
            ) from None
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(
                f"Il coefficiente di {name} {index} deve essere finito e maggiore di zero"
            )
        values.append(value)
    return values


def parse_manning_values(text: str) -> List[float]:
    """Legge i coefficienti di Manning separati da virgole o spazi."""
    return _parse_coefficients(text, "Manning")


def parse_strickler_values(text: str) -> List[float]:
    """Legge i coefficienti di Gauckler-Strickler separati da virgole o spazi."""
    return _parse_coefficients(text, "Gauckler-Strickler")


def parse_roughness_values(
    text: str,
    roughness_system: str,
) -> Tuple[List[float], List[float]]:
    """Restituisce i valori inseriti e la relativa conversione in Manning."""
    if roughness_system == "manning":
        values = parse_manning_values(text)
        return values, list(values)
    if roughness_system == "strickler":
        values = parse_strickler_values(text)
        return values, [1.0 / value for value in values]
    raise ValueError("Il sistema di scabrezza deve essere 'strickler' o 'manning'")


def parse_friction_slope(value: Any) -> float:
    """Converte la cadente di attrito in un numero finito non negativo."""
    if value is None or isinstance(value, bool):
        raise ValueError("Inserisci la cadente di attrito S_f")
    try:
        slope = float(value)
    except (TypeError, ValueError):
        raise ValueError("La cadente S_f deve essere un numero valido") from None
    if not math.isfinite(slope) or slope < 0.0:
        raise ValueError("La cadente S_f deve essere finita e non negativa")
    return slope


def calculate_flow(
    points_text: str,
    level_value: Any,
    manning_text: str,
    friction_slope_value: Any,
    roughness_system: str = "manning",
) -> Dict[str, Any]:
    """Calcola la portata con coefficienti Manning o Gauckler-Strickler."""
    result = calculate(points_text, level_value)
    roughness_values, manning_values = parse_roughness_values(
        manning_text,
        roughness_system,
    )
    friction_slope = parse_friction_slope(friction_slope_value)
    perimeters = result["portion_perimeters"]
    if len(manning_values) != len(perimeters):
        raise ValueError(
            f"Servono {len(perimeters)} coefficienti di scabrezza, "
            f"uno per porzione; ricevuti {len(manning_values)}"
        )

    result["roughness_system"] = roughness_system
    result["roughness_values"] = roughness_values
    result["manning_values"] = manning_values
    result["friction_slope"] = friction_slope
    if result["is_dry"]:
        result.update(
            {
                "equivalent_manning_n": None,
                "equivalent_strickler_k": None,
                "conveyance": 0.0,
                "discharge": 0.0,
                "velocity": 0.0,
            }
        )
        return result

    roughness = Roughness.from_einstein(perimeters, manning_values)
    conveyance = roughness.conveyance(
        result["area"], result["hydraulic_radius"]
    )
    discharge = roughness.discharge(
        result["area"], result["hydraulic_radius"], friction_slope
    )
    result.update(
        {
            "equivalent_manning_n": roughness.manning_n,
            "equivalent_strickler_k": roughness.strickler_k,
            "conveyance": conveyance,
            "discharge": discharge,
            "velocity": discharge / result["area"],
        }
    )
    return result


def parse_finite_value(value: Any, name: str) -> float:
    """Converte un input numerico finito con un messaggio dedicato."""
    if value is None or isinstance(value, bool):
        raise ValueError(f"{name} è obbligatorio")
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} deve essere un numero valido") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} deve essere finito")
    return number


def parse_positive_value(value: Any, name: str) -> float:
    """Converte un input numerico finito strettamente positivo."""
    number = parse_finite_value(value, name)
    if number <= 0.0:
        raise ValueError(f"{name} deve essere maggiore di zero")
    return number


def parse_reach_count(value: Any) -> int:
    """Legge il numero intero di tratti del profilo."""
    number = parse_finite_value(value, "Il numero di tratti")
    if not number.is_integer():
        raise ValueError("Il numero di tratti deve essere un numero intero")
    count = int(number)
    if not 1 <= count <= MAX_REACHES:
        raise ValueError(f"Il numero di tratti deve essere da 1 a {MAX_REACHES}")
    return count


def _profile_calculation(
    sections: List[BackwaterSection],
    discharge_value: Any,
    downstream_level_value: Any,
    upstream_level_value: Any,
    alpha_value: Any,
    flow_regime: str,
) -> Tuple[float, float, List[BackwaterState], Dict[str, float]]:
    discharge = parse_positive_value(discharge_value, "La portata Q")
    alpha = parse_positive_value(alpha_value, "Il coefficiente alpha")
    if flow_regime == "subcritical":
        downstream_level = parse_level(downstream_level_value)
        states = compute_backwater(
            sections,
            discharge,
            downstream_level,
            alpha=alpha,
        )
        boundary = {"downstream_level": downstream_level}
    elif flow_regime == "supercritical":
        upstream_level = parse_level(upstream_level_value)
        states = compute_supercritical(
            sections,
            discharge,
            upstream_level,
            alpha=alpha,
        )
        boundary = {"upstream_level": upstream_level}
    else:
        raise ValueError(
            "Il regime del profilo deve essere 'subcritical' o 'supercritical'"
        )
    return discharge, alpha, states, boundary


def calculate_profile(
    points_text: str,
    manning_text: str,
    discharge_value: Any,
    downstream_level_value: Any,
    length_value: Any,
    reach_count_value: Any,
    bed_slope_value: Any,
    alpha_value: Any,
    roughness_system: str = "manning",
    flow_regime: str = "subcritical",
    upstream_level_value: Any = None,
) -> Dict[str, Any]:
    """Calcola il profilo Standard Step di un canale prismatico."""
    points = parse_points(points_text)
    roughness_values, manning_values = parse_roughness_values(
        manning_text,
        roughness_system,
    )
    if len(manning_values) != len(points) - 1:
        raise ValueError(
            f"Servono {len(points) - 1} coefficienti di scabrezza, "
            f"uno per porzione; ricevuti {len(manning_values)}"
        )
    length = parse_positive_value(length_value, "La lunghezza del canale")
    reach_count = parse_reach_count(reach_count_value)
    bed_slope = parse_finite_value(bed_slope_value, "La pendenza del fondo")
    sections = prismatic_sections(
        points,
        manning_values,
        length,
        reach_count,
        bed_slope,
    )
    discharge, alpha, states, boundary = _profile_calculation(
        sections,
        discharge_value,
        downstream_level_value,
        upstream_level_value,
        alpha_value,
        flow_regime,
    )
    return {
        "profile_mode": "prismatic",
        "flow_regime": flow_regime,
        "points": [list(point) for point in points],
        "discharge": discharge,
        **boundary,
        "length": length,
        "reach_count": reach_count,
        "bed_slope": bed_slope,
        "alpha": alpha,
        "roughness_system": roughness_system,
        "roughness_values": roughness_values,
        "manning_values": manning_values,
        "max_energy_residual": max(
            abs(state.energy_residual) for state in states
        ),
        "profile": [asdict(state) for state in states],
    }


def parse_variable_sections(
    text: str,
    roughness_system: str,
) -> Tuple[List[BackwaterSection], List[Dict[str, Any]]]:
    """Legge sezioni con formato progressiva | punti | coefficienti."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Inserisci almeno due sezioni variabili")
    parsed_sections: List[Tuple[BackwaterSection, Dict[str, Any]]] = []
    for line_number, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.strip()
        if not line:
            continue
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 3:
            raise ValueError(
                f"Riga {line_number}: usa progressiva | punti | coefficienti"
            )
        chainage = parse_finite_value(
            parts[0],
            f"La progressiva della riga {line_number}",
        )
        point_texts = [part.strip() for part in parts[1].split(";") if part.strip()]
        if not 3 <= len(point_texts) <= CrossSection.MAX_POINTS:
            raise ValueError(
                f"Riga {line_number}: servono da {CrossSection.MIN_POINTS} "
                f"a {CrossSection.MAX_POINTS} punti"
            )
        points: List[Point] = []
        for point_text in point_texts:
            try:
                parsed_points = parse_points(point_text)
            except ValueError as exc:
                raise ValueError(f"Riga {line_number}: {exc}") from None
            points.append(parsed_points[0])
        try:
            cross_section = CrossSection(points)
        except ValueError as exc:
            raise ValueError(f"Riga {line_number}: {exc}") from None
        try:
            roughness_values, manning_values = parse_roughness_values(
                parts[2],
                roughness_system,
            )
        except ValueError as exc:
            raise ValueError(f"Riga {line_number}: {exc}") from None
        if len(manning_values) != len(points) - 1:
            raise ValueError(
                f"Riga {line_number}: servono {len(points) - 1} coefficienti "
                f"di scabrezza, ricevuti {len(manning_values)}"
            )
        section = BackwaterSection(
            chainage,
            cross_section,
            tuple(manning_values),
        )
        metadata = {
            "chainage": chainage,
            "points": [list(point) for point in points],
            "roughness_values": roughness_values,
            "manning_values": manning_values,
            "bed_level": cross_section.bed_level,
            "top_level": cross_section.top_level,
        }
        parsed_sections.append((section, metadata))

    if len(parsed_sections) < 2:
        raise ValueError("Servono almeno due sezioni variabili")
    if len(parsed_sections) > MAX_REACHES + 1:
        raise ValueError(f"Servono al massimo {MAX_REACHES + 1} sezioni")
    chainages = [section.chainage for section, _ in parsed_sections]
    if len(set(chainages)) != len(chainages):
        raise ValueError("Le progressive delle sezioni devono essere diverse")
    parsed_sections.sort(key=lambda item: item[0].chainage)
    return (
        [section for section, _ in parsed_sections],
        [metadata for _, metadata in parsed_sections],
    )


def calculate_variable_profile(
    sections_text: str,
    roughness_system: str,
    discharge_value: Any,
    downstream_level_value: Any,
    alpha_value: Any,
    flow_regime: str = "subcritical",
    upstream_level_value: Any = None,
) -> Dict[str, Any]:
    """Calcola il profilo Standard Step con sezioni variabili."""
    sections, input_sections = parse_variable_sections(
        sections_text,
        roughness_system,
    )
    discharge, alpha, states, boundary = _profile_calculation(
        sections,
        discharge_value,
        downstream_level_value,
        upstream_level_value,
        alpha_value,
        flow_regime,
    )
    return {
        "profile_mode": "variable",
        "flow_regime": flow_regime,
        "discharge": discharge,
        **boundary,
        "downstream_chainage": sections[0].chainage,
        "upstream_chainage": sections[-1].chainage,
        "length": sections[-1].chainage - sections[0].chainage,
        "reach_count": len(sections) - 1,
        "alpha": alpha,
        "roughness_system": roughness_system,
        "input_sections": input_sections,
        "max_energy_residual": max(
            abs(state.energy_residual) for state in states
        ),
        "profile": [asdict(state) for state in states],
    }


class MascheraHandler(BaseHTTPRequestHandler):
    """Serve solo le risorse della maschera e l'API di calcolo locale."""

    server_version = "MascheraSezione/1.0"
    sys_version = ""

    def _host_allowed(self) -> bool:
        port = self.server.server_address[1]
        allowed = {f"{HOST}:{port}", f"localhost:{port}"}
        return self.headers.get("Host", "") in allowed

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _check_host(self) -> bool:
        if self._host_allowed():
            return True
        self._send_json(403, {"errore": "Host non consentito"})
        return False

    def do_GET(self) -> None:
        if not self._check_host():
            return
        path = urlsplit(self.path).path
        static = STATIC_FILES.get(path)
        if static is None:
            self._send_json(404, {"errore": "Risorsa non trovata"})
            return
        filename, content_type = static
        try:
            body = (BASE_DIR / filename).read_bytes()
        except OSError:
            self._send_json(500, {"errore": "Risorsa non disponibile"})
            return
        self._send_bytes(200, body, content_type)

    def do_POST(self) -> None:
        if not self._check_host():
            return
        path = urlsplit(self.path).path
        if path not in ("/api/calcola", "/api/profilo", *REPORT_FORMATS):
            self._send_json(404, {"errore": "Risorsa non trovata"})
            return
        content_type = self.headers.get("Content-Type", "").split(";", 1)[0]
        if content_type.strip().lower() != "application/json":
            self._send_json(415, {"errore": "Usa una richiesta JSON"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            self._send_json(400, {"errore": "Lunghezza della richiesta non valida"})
            return
        if length <= 0:
            self._send_json(400, {"errore": "Richiesta vuota"})
            return
        if length > MAX_BODY_BYTES:
            self._send_json(413, {"errore": "Richiesta troppo grande"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"errore": "JSON non valido"})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"errore": "Il JSON deve essere un oggetto"})
            return
        roughness_text = payload.get(
            "roughness_text",
            payload.get("manning_text", ""),
        )
        roughness_system = payload.get(
            "roughness_system",
            "strickler"
            if "roughness_text" in payload or "sections_text" in payload
            else "manning",
        )
        flow_regime = payload.get("flow_regime", "subcritical")
        report_body = None
        report_content_type = ""
        report_filename = ""
        try:
            if path == "/api/profilo" or path in REPORT_FORMATS:
                profile_mode = payload.get(
                    "profile_mode",
                    "variable" if "sections_text" in payload else "prismatic",
                )
                if profile_mode == "variable":
                    result = calculate_variable_profile(
                        payload.get("sections_text", ""),
                        roughness_system,
                        payload.get("discharge", ""),
                        payload.get("downstream_level", ""),
                        payload.get("alpha", ""),
                        flow_regime=flow_regime,
                        upstream_level_value=payload.get("upstream_level"),
                    )
                elif profile_mode == "prismatic":
                    result = calculate_profile(
                        payload.get("points_text", ""),
                        roughness_text,
                        payload.get("discharge", ""),
                        payload.get("downstream_level", ""),
                        payload.get("length", ""),
                        payload.get("reach_count", ""),
                        payload.get("bed_slope", ""),
                        payload.get("alpha", ""),
                        roughness_system,
                        flow_regime=flow_regime,
                        upstream_level_value=payload.get("upstream_level"),
                    )
                else:
                    raise ValueError(
                        "La modalità del profilo deve essere 'prismatic' o 'variable'"
                    )
            elif (
                "roughness_text" in payload
                or "roughness_system" in payload
                or "manning_text" in payload
                or "friction_slope" in payload
            ):
                result = calculate_flow(
                    payload.get("points_text", ""),
                    payload.get("level", ""),
                    roughness_text,
                    payload.get("friction_slope", ""),
                    roughness_system,
                )
            else:
                result = calculate(
                    payload.get("points_text", ""),
                    payload.get("level", ""),
                )
            if path in REPORT_FORMATS:
                points = (
                    parse_points(payload.get("points_text", ""))
                    if result["profile_mode"] == "prismatic"
                    else None
                )
                content_type, filename, generator = REPORT_FORMATS[path]
                report_body = generator(result, points)
                report_content_type = content_type
                report_filename = filename
        except (ValueError, RuntimeError) as exc:
            self._send_json(400, {"errore": str(exc)})
            return
        except Exception:
            self._send_json(500, {"errore": "Errore interno del calcolo"})
            return
        if report_body is not None:
            self._send_bytes(
                200,
                report_body,
                report_content_type,
                {
                    "Content-Disposition": (
                        f'attachment; filename="{report_filename}"'
                    )
                },
            )
            return
        self._send_json(200, result)


def create_server(port: int = DEFAULT_PORT) -> ThreadingHTTPServer:
    """Crea un server vincolato esclusivamente all'interfaccia di loopback."""
    if isinstance(port, bool) or not isinstance(port, int) or not 0 <= port <= 65535:
        raise ValueError("La porta deve essere un intero tra 0 e 65535")
    server = ThreadingHTTPServer((HOST, port), MascheraHandler)
    server.daemon_threads = True
    return server


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = create_server(args.port)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Avvio non riuscito: {exc}\n")
    with server:
        port = server.server_address[1]
        url = f"http://{HOST}:{port}/"
        print(f"Maschera locale disponibile su {url}", flush=True)
        print("Premi Ctrl+C per chiudere l'applicazione.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nApplicazione chiusa.")


if __name__ == "__main__":
    main()
