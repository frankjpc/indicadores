"""Script de diagnóstico de latencia y keep-alive para el despliegue en Render."""
from __future__ import annotations

import sys
import time
import urllib.error
import urllib.request

DEFAULT_URL = "https://tablero-indicadores.onrender.com"


def measure_endpoint(url: str, label: str, timeout: int = 60) -> float:
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Polar-KeepAlive/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            _ = resp.read(256)
            elapsed = (time.perf_counter() - t0) * 1000.0
            print(f"[OK] {label}: HTTP {resp.status} en {elapsed:.0f} ms")
            return elapsed
    except urllib.error.HTTPError as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        print(f"[HTTP {exc.code}] {label} en {elapsed:.0f} ms")
        return elapsed
    except Exception as exc:
        elapsed = (time.perf_counter() - t0) * 1000.0
        print(f"[ERROR] {label} en {elapsed:.0f} ms -> {exc}")
        return elapsed


def main() -> None:
    base = (sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL).rstrip("/")
    print(f"=== Diagnóstico de Latencia Render: {base} ===")
    measure_endpoint(f"{base}/_stcore/health", "Health check (despertar)")
    measure_endpoint(f"{base}/_stcore/health", "Health check (en caliente)")
    measure_endpoint(f"{base}/", "Página principal (HTML)")


if __name__ == "__main__":
    main()
