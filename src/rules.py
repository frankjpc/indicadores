"""Reglas de negocio, clasificación de estados y formateo por unidad."""

from __future__ import annotations

from typing import Literal, Optional
import math
import pandas as pd

EvalMode = Literal["corporativo", "simple"]

STATUS_CUMPLE = "Cumple"
STATUS_FUERA = "Fuera de meta"
STATUS_PENDIENTE = "Pendiente"

SUBSTATUS_CUMPLE = "Cumple"
SUBSTATUS_ALERTA = "Alerta"
SUBSTATUS_CRITICO = "Crítico"
SUBSTATUS_SIN_REAL = "Sin resultado real"
SUBSTATUS_SIN_META = "Sin meta definida"
SUBSTATUS_SIN_DATOS = "Sin meta ni resultado"

FISCAL_MONTH_ORDER = {
    "Octubre": 1,
    "Noviembre": 2,
    "Diciembre": 3,
    "Enero": 4,
    "Febrero": 5,
    "Marzo": 6,
    "Abril": 7,
    "Mayo": 8,
    "Junio": 9,
    "Julio": 10,
    "Agosto": 11,
    "Septiembre": 12,
}


def _is_missing(val: object) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and math.isnan(val):
        return True
    try:
        return bool(pd.isna(val))
    except Exception:
        return False


def compute_compliance_ratio(
    meta: Optional[float],
    real: Optional[float],
    tipo_indicador: str,
) -> Optional[float]:
    """Calcula el ratio de cumplimiento según fórmula corporativa Directo/Indirecto.

    - Directo (mayor o igual a Meta es mejor): Real / Meta (si Meta != 0).
    - Indirecto (menor o igual a Meta es mejor):
        * Si Meta == 0: 1.0 si Real == 0, sino 0.0.
        * Si Real <= Meta: 1.0.
        * Si Real > Meta: max(0.0, 1.0 - ((Real - Meta) / Meta)).
    Retorna None si Meta o Real son nulos.
    """
    if _is_missing(meta) or _is_missing(real):
        return None

    m = float(meta)  # type: ignore[arg-type]
    r = float(real)  # type: ignore[arg-type]
    tipo = (tipo_indicador or "Directo").strip()

    if tipo == "Directo":
        if m == 0:
            return None
        return r / m

    # Indirecto
    if m == 0:
        return 1.0 if r == 0 else 0.0
    if r <= m:
        return 1.0
    return max(0.0, 1.0 - ((r - m) / m))


def classify_row(
    meta: Optional[float],
    real: Optional[float],
    tipo_indicador: str,
    mode: EvalMode = "corporativo",
) -> dict:
    """Clasifica un registro individual sin reemplazar valores nulos por cero.

    Retorna diccionario con:
    - evaluable (bool)
    - estado (Cumple | Fuera de meta | Pendiente)
    - subestado (Cumple | Alerta | Crítico | Sin resultado real | Sin meta definida | Sin meta ni resultado)
    - cumplimiento_ratio (float | None)
    - diferencia (float | None): Real - Meta cuando ambos existen
    - advertencia_regla (str | None): Aviso si mode == 'simple' y el indicador es Indirecto
    """
    has_meta = not _is_missing(meta)
    has_real = not _is_missing(real)

    if not has_meta and not has_real:
        return {
            "evaluable": False,
            "estado": STATUS_PENDIENTE,
            "subestado": SUBSTATUS_SIN_DATOS,
            "cumplimiento_ratio": None,
            "diferencia": None,
            "advertencia_regla": None,
        }
    if not has_meta and has_real:
        return {
            "evaluable": False,
            "estado": STATUS_PENDIENTE,
            "subestado": SUBSTATUS_SIN_META,
            "cumplimiento_ratio": None,
            "diferencia": None,
            "advertencia_regla": None,
        }
    if has_meta and not has_real:
        return {
            "evaluable": False,
            "estado": STATUS_PENDIENTE,
            "subestado": SUBSTATUS_SIN_REAL,
            "cumplimiento_ratio": None,
            "diferencia": None,
            "advertencia_regla": None,
        }

    m = float(meta)  # type: ignore[arg-type]
    r = float(real)  # type: ignore[arg-type]
    diff = r - m
    tipo = (tipo_indicador or "Directo").strip()
    ratio = compute_compliance_ratio(m, r, tipo)

    if mode == "simple":
        # Regla inicial de negocio: Real >= Meta => Cumple
        cumple = r >= m
        estado = STATUS_CUMPLE if cumple else STATUS_FUERA
        subestado = SUBSTATUS_CUMPLE if cumple else (
            SUBSTATUS_ALERTA if (ratio is not None and ratio >= 0.85) else SUBSTATUS_CRITICO
        )
        advertencia = (
            "Indicador Indirecto (objetivo: reducir). Validar si aplica Real <= Meta."
            if tipo == "Indirecto"
            else None
        )
        return {
            "evaluable": True,
            "estado": estado,
            "subestado": subestado,
            "cumplimiento_ratio": ratio,
            "diferencia": diff,
            "advertencia_regla": advertencia,
        }

    # Modo corporativo (Directo / Indirecto según columna Tipo_Indicador del Excel)
    if ratio is None:
        return {
            "evaluable": False,
            "estado": STATUS_PENDIENTE,
            "subestado": SUBSTATUS_SIN_META,
            "cumplimiento_ratio": None,
            "diferencia": diff,
            "advertencia_regla": None,
        }

    if ratio >= 0.9999:
        estado = STATUS_CUMPLE
        subestado = SUBSTATUS_CUMPLE
    elif ratio >= 0.85:
        estado = STATUS_FUERA
        subestado = SUBSTATUS_ALERTA
    else:
        estado = STATUS_FUERA
        subestado = SUBSTATUS_CRITICO

    return {
        "evaluable": True,
        "estado": estado,
        "subestado": subestado,
        "cumplimiento_ratio": ratio,
        "diferencia": diff,
        "advertencia_regla": None,
    }


def apply_evaluation_rules(df: pd.DataFrame, mode: EvalMode = "corporativo") -> pd.DataFrame:
    """Aplica clasificación de cumplimiento y estado a todo el DataFrame."""
    out = df.copy()
    results = [
        classify_row(m, r, t, mode=mode)
        for m, r, t in zip(out["Meta"], out["Real"], out["Tipo_Indicador"])
    ]
    res_df = pd.DataFrame(results, index=out.index)
    for col in res_df.columns:
        out[col] = res_df[col]
    return out


def format_value(val: Optional[float], unit: str) -> str:
    """Formatea un valor numérico respetando su unidad de medición y preservando nulos."""
    if _is_missing(val):
        return "—"
    v = float(val)  # type: ignore[arg-type]
    u = (unit or "").strip()

    if u == "%":
        pct = v * 100.0
        if v != 0 and abs(pct) < 0.01:
            return f"{pct:,.4f}%"
        if abs(v) < 0.01:
            return f"{pct:,.3f}%"
        return f"{pct:,.2f}%"
    if u == "Min":
        return f"{v:,.1f} Min"
    if u == "UND":
        if float(v).is_integer():
            return f"{int(v):,} UND"
        return f"{v:,.1f} UND"
    if u in ("L", "CJS"):
        if float(v).is_integer():
            return f"{int(v):,} {u}"
        return f"{v:,.1f} {u}"
    return f"{v:,.2f} {u}".strip()


def format_diff(diff: Optional[float], unit: str) -> str:
    """Formatea la diferencia Real - Meta con signo explícito."""
    if _is_missing(diff):
        return "—"
    v = float(diff)  # type: ignore[arg-type]
    sign = "+" if v > 0 else ""
    u = (unit or "").strip()
    if u == "%":
        pct = v * 100.0
        if v != 0 and abs(pct) < 0.01:
            return f"{sign}{pct:,.4f} pp"
        if abs(v) < 0.01:
            return f"{sign}{pct:,.3f} pp"
        return f"{sign}{pct:,.2f} pp"
    if u == "Min":
        return f"{sign}{v:,.1f} Min"
    if u == "UND":
        if float(v).is_integer():
            return f"{sign}{int(v):,} UND"
        return f"{sign}{v:,.1f} UND"
    return f"{sign}{v:,.2f} {u}".strip()
