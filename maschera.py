"""Maschera web locale per geometria e portata delle sezioni."""

import argparse
import json
import math
import re
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, List, Tuple
from urllib.parse import urlsplit

from geometry import CrossSection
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
}
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
    "form-action 'self'; frame-ancestors 'none'"
)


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


def parse_manning_values(text: str) -> List[float]:
    """Legge i coefficienti di Manning separati da virgole o spazi."""
    if not isinstance(text, str):
        raise ValueError("I coefficienti di Manning devono essere forniti come testo")
    parts = [part for part in re.split(r"[\s,;]+", text.strip()) if part]
    if not parts:
        raise ValueError("Inserisci un coefficiente di Manning per porzione")
    values: List[float] = []
    for index, part in enumerate(parts, start=1):
        try:
            value = float(part)
        except ValueError:
            raise ValueError(
                f"Il coefficiente di Manning {index} non è un numero valido"
            ) from None
        if not math.isfinite(value) or value <= 0.0:
            raise ValueError(
                f"Il coefficiente di Manning {index} deve essere finito e maggiore di zero"
            )
        values.append(value)
    return values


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
) -> Dict[str, Any]:
    """Calcola geometria e portata uniforme con scabrezza di Einstein-Banks."""
    result = calculate(points_text, level_value)
    manning_values = parse_manning_values(manning_text)
    friction_slope = parse_friction_slope(friction_slope_value)
    perimeters = result["portion_perimeters"]
    if len(manning_values) != len(perimeters):
        raise ValueError(
            f"Servono {len(perimeters)} coefficienti di Manning, "
            f"uno per porzione; ricevuti {len(manning_values)}"
        )

    result["manning_values"] = manning_values
    result["friction_slope"] = friction_slope
    if result["is_dry"]:
        result.update(
            {
                "equivalent_manning_n": None,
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
            "conveyance": conveyance,
            "discharge": discharge,
            "velocity": discharge / result["area"],
        }
    )
    return result


class MascheraHandler(BaseHTTPRequestHandler):
    """Serve solo le risorse della maschera e l'API di calcolo locale."""

    server_version = "MascheraSezione/1.0"
    sys_version = ""

    def _host_allowed(self) -> bool:
        port = self.server.server_address[1]
        allowed = {f"{HOST}:{port}", f"localhost:{port}"}
        return self.headers.get("Host", "") in allowed

    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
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
        if urlsplit(self.path).path != "/api/calcola":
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
        try:
            if "manning_text" in payload or "friction_slope" in payload:
                result = calculate_flow(
                    payload.get("points_text", ""),
                    payload.get("level", ""),
                    payload.get("manning_text", ""),
                    payload.get("friction_slope", ""),
                )
            else:
                result = calculate(
                    payload.get("points_text", ""),
                    payload.get("level", ""),
                )
        except (ValueError, RuntimeError) as exc:
            self._send_json(400, {"errore": str(exc)})
            return
        except Exception:
            self._send_json(500, {"errore": "Errore interno del calcolo"})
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
