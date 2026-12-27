"""Reglas de negocio, limpieza de errores Excel, fórmulas de cumplimiento y formateo."""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Optional

import numpy as np
import pandas as pd

# Orden cronológico del año fiscal (Octubre -> Septiembre)
FISCAL_MONTH_ORDER: list[str] = [
    "Octubre",
    "Noviembre",
    "Diciembre",
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
]

FISCAL_MONTH_INDEX: dict[str, int] = {
    month: idx + 1 for idx, month in enumerate(FISCAL_MONTH_ORDER)
}

_MONTH_ALIASES: dict[str, str] = {
    "oct": "Octubre",
    "octubre": "Octubre",
    "nov": "Noviembre",
    "noviembre": "Noviembre",
    "dic": "Diciembre",
    "diciembre": "Diciembre",
    "ene": "Enero",
    "enero": "Enero",
    "feb": "Febrero",
    "febrero": "Febrero",
    "mar": "Marzo",
    "marzo": "Marzo",
    "abr": "Abril",
    "abril": "Abril",
    "may": "Mayo",
    "mayo": "Mayo",
    "jun": "Junio",
    "junio": "Junio",
    "jul": "Julio",
    "julio": "Julio",
    "ago": "Agosto",
    "agosto": "Agosto",
    "sep": "Septiembre",
    "sept": "Septiembre",
    "septiembre": "Septiembre",
    "set": "Septiembre",
    "setiembre": "Septiembre",
}

# Mapeo de coordinaciones oficiales
DEPT_CODE_TO_NAME: dict[str, str] = {
    "AyT": "Abastecimiento y Transporte",
    "COL": "Operaciones Logísticas",
    "MEI": "Materiales Estratégicos e Insumos",
    "NAC": "Nacional",
}

DEPT_NAME_TO_CODE: dict[str, str] = {v: k for k, v in DEPT_CODE_TO_NAME.items()}

DEPT_ORDER: list[str] = ["AyT", "COL", "MEI"]

EXCLUDED_DEPT_CODES: set[str] = {"NAC"}

DEPT_DISPLAY_OPTIONS: list[str] = [
    "Todas",
    "Coordinación de Abastecimiento y Transporte (AyT)",
    "Coordinación de Operaciones Logísticas (COL)",
    "Coordinación de Materiales Estratégicos e Insumos (MEI)",
]

# Estados oficiales
ESTADO_EN_META = "En Meta"
ESTADO_FUERA = "Fuera de Meta"
ESTADO_PENDIENTE = "Pendiente"

ESTADO_FUERA_LABEL = "Fuera de Meta / Con Brecha"
ESTADO_PENDIENTE_LABEL = "Pendiente / Sin Datos"

EXCEL_ERROR_TOKENS: set[str] = {
    "#REF!",
    "#NAME?",
    "#DIV/0!",
    "#VALUE!",
    "#N/A",
    "#NUM!",
    "#NULL!",
    "N/A",
    "NA",
    "S/D",
    "SD",
    "-",
    "--",
    "—",
    "",
    "NONE",
    "NAN",
}


def strip_accents(text: str) -> str:
    """Elimina tildes/diacríticos para comparaciones robustas."""
    nfkd = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_key(text: Any) -> str:
    """Normaliza una cadena para matching insensible a acentos, espacios y mayúsculas."""
    if text is None:
        return ""
    s = strip_accents(str(text)).lower().strip()
    s = re.sub(r"\s+", " ", s)
    return s


def is_excel_error(val: Any) -> bool:
    """Retorna True si el valor representa un error de Excel o marcador vacío."""
    if val is None:
        return True
    if isinstance(val, (float, np.floating)):
        return math.isnan(float(val)) or math.isinf(float(val))
    if isinstance(val, str):
        cleaned = val.strip().upper()
        if cleaned in EXCEL_ERROR_TOKENS:
            return True
        if cleaned.startswith("#") and (cleaned.endswith("!") or cleaned.endswith("?")):
            return True
    return False


def clean_text(val: Any) -> str:
    """Limpia texto de celdas de Excel evitando exponer errores como #REF!."""
    if is_excel_error(val):
        return ""
    s = str(val).strip()
    s = re.sub(r"\s+", " ", s)
    return s


def clean_numeric(val: Any) -> Optional[float]:
    """Convierte una celda a float o None si está vacía o contiene error de Excel."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float, np.integer, np.floating)):
        fval = float(val)
        if math.isnan(fval) or math.isinf(fval):
            return None
        return fval
    if isinstance(val, str):
        s = val.strip()
        if is_excel_error(s):
            return None
        is_pct = s.endswith("%")
        s_num = s.rstrip("%").strip()
        # Manejar formato decimal europeo/venezolano si aplica
        if "," in s_num and "." in s_num:
            if s_num.rfind(",") > s_num.rfind("."):
                s_num = s_num.replace(".", "").replace(",", ".")
            else:
                s_num = s_num.replace(",", "")
        elif "," in s_num:
            parts = s_num.split(",")
            if len(parts) == 2 and len(parts[1]) <= 4:
                s_num = s_num.replace(",", ".")
            else:
                s_num = s_num.replace(",", "")
        s_num = re.sub(r"[^\d.\-eE+]", "", s_num)
        if not s_num or s_num in {"-", ".", "+"}:
            return None
        try:
            num = float(s_num)
            if math.isnan(num) or math.isinf(num):
                return None
            return num / 100.0 if is_pct else num
        except ValueError:
            return None
    return None


def normalize_month_name(val: Any) -> str:
    """Normaliza un nombre de mes al formato canónico en español."""
    txt = clean_text(val)
    if not txt:
        return ""
    key = normalize_key(txt)
    # Quitar sufijos como "oct-26" -> "oct"
    token = re.split(r"[\s\-_/]+", key)[0]
    if token in _MONTH_ALIASES:
        return _MONTH_ALIASES[token]
    if key in _MONTH_ALIASES:
        return _MONTH_ALIASES[key]
    return txt.capitalize()


def normalize_dept_code(val: Any) -> str:
    """Mapea códigos o nombres de coordinación a AyT / COL / MEI / NAC."""
    txt = clean_text(val)
    if not txt:
        return "NAC"
    key = normalize_key(txt)
    if key in {"ayt", "abastecimiento y transporte", "coordinacion de abastecimiento y transporte"} or "abastecimiento" in key or "(ayt)" in key:
        return "AyT"
    if (
        key in {"mei", "materiales estrategicos", "materiales estrategicos e insumos", "coordinacion de materiales estrategicos e insumos"}
        or "materiales" in key
        or "(mei)" in key
    ):
        return "MEI"
    if (
        key in {"ct", "col", "operaciones logisticas", "coordinacion de operaciones", "coordinacion de operaciones logistica", "coordinacion de operaciones logisticas"}
        or "operaciones" in key
        or "(ct)" in key
        or "(col)" in key
    ):
        return "COL"
    if key in {"nac", "nacional"} or "(nac)" in key:
        return "NAC"
    return txt.upper()


def dept_display_name(code: str) -> str:
    """Retorna el nombre completo de la coordinación a partir de su código."""
    c = normalize_dept_code(code)
    return DEPT_CODE_TO_NAME.get(c, c)


def dept_option_label(code: str) -> str:
    """Retorna 'Nombre Completo (COD)' para selectores."""
    c = normalize_dept_code(code)
    name = DEPT_CODE_TO_NAME.get(c, c)
    return f"{name} ({c})"


def parse_dept_filter(selected: str) -> Optional[str]:
    """Convierte la opción del filtro de coordinación a código ('AyT', etc.) o None si 'Todas'/'Todos'."""
    if not selected or normalize_key(selected) in {"todos", "todas"}:
        return None
    return normalize_dept_code(selected)


def normalize_indicator_type(val: Any) -> str:
    """Normaliza el tipo de indicador a 'Directo' o 'Indirecto'."""
    key = normalize_key(val)
    if "indirect" in key or "menor" in key:
        return "Indirecto"
    return "Directo"


def normalize_yes_no(val: Any) -> str:
    """Normaliza campos Si/No."""
    key = normalize_key(val)
    if key in {"si", "s", "yes", "y", "true", "1"}:
        return "Si"
    if key in {"no", "n", "false", "0"}:
        return "No"
    return ""


def compute_compliance_ratio(
    meta: Optional[float],
    real: Optional[float],
    tipo: str = "Directo",
) -> Optional[float]:
    """Calcula el ratio de cumplimiento exacto (1.0 = 100%).

    Reglas de negocio:
    - Directo (mayor es mejor): Real / Meta
    - Indirecto (menor es mejor):
        * Si Real <= Meta -> 1.0 (100%)
        * Si Real > Meta -> max(0.0, 1.0 - ((Real - Meta) / Meta))
    """
    m = clean_numeric(meta)
    r = clean_numeric(real)
    if m is None or r is None:
        return None

    tipo_norm = normalize_indicator_type(tipo)
    if tipo_norm == "Indirecto":
        if r <= m + 1e-12:
            return 1.0
        if abs(m) < 1e-12:
            return 0.0
        return max(0.0, 1.0 - ((r - m) / abs(m)))

    # Directo
    if abs(m) < 1e-12:
        return 1.0 if r >= 0 else 0.0
    return max(0.0, r / m)


def classify_compliance(
    meta: Optional[float],
    real: Optional[float],
    tipo: str = "Directo",
    alert_threshold: float = 0.85,
) -> tuple[str, str, Optional[float]]:
    """Evalúa un indicador y retorna (estado, subestado, cumplimiento_ratio).

    Estados principales:
      - 'En Meta' (cumplimiento >= 100%)
      - 'Fuera de Meta' (cumplimiento < 100%)
      - 'Pendiente' (sin dato real o sin meta válida)
    """
    m = clean_numeric(meta)
    r = clean_numeric(real)

    if r is None and m is None:
        return ESTADO_PENDIENTE, ESTADO_PENDIENTE_LABEL, None
    if r is None:
        return ESTADO_PENDIENTE, "Sin Real", None
    if m is None:
        return ESTADO_PENDIENTE, "Sin Meta", None

    ratio = compute_compliance_ratio(m, r, tipo)
    if ratio is None:
        return ESTADO_PENDIENTE, ESTADO_PENDIENTE_LABEL, None

    if ratio >= 0.9999:
        return ESTADO_EN_META, ESTADO_EN_META, ratio
    if ratio >= alert_threshold:
        return ESTADO_FUERA, "Alerta", ratio
    return ESTADO_FUERA, "Crítico", ratio


def apply_evaluation_rules(df: pd.DataFrame) -> pd.DataFrame:
    """Aplica las reglas de cumplimiento y estado sobre un DataFrame con columnas Meta, Real, Tipo."""
    out = df.copy()
    if out.empty:
        for col in ["Cumplimiento", "Cumplimiento_Pct", "Estado", "Subestado"]:
            if col not in out.columns:
                out[col] = pd.Series(dtype="object")
        return out

    estados: list[str] = []
    subestados: list[str] = []
    ratios: list[Optional[float]] = []

    tipo_col = "Tipo" if "Tipo" in out.columns else None
    for row in out.itertuples(index=False):
        meta = getattr(row, "Meta", None)
        real = getattr(row, "Real", None)
        tipo = getattr(row, tipo_col, "Directo") if tipo_col else "Directo"
        est, sub, ratio = classify_compliance(meta, real, tipo)
        estados.append(est)
        subestados.append(sub)
        ratios.append(ratio)

    out["Cumplimiento"] = ratios
    out["Cumplimiento_Pct"] = [round(r * 100.0, 2) if r is not None else np.nan for r in ratios]
    out["Estado"] = estados
    out["Subestado"] = subestados
    return out


def is_percentage_unit(unit: str) -> bool:
    """Determina si la unidad corresponde a porcentaje."""
    u = clean_text(unit).lower()
    return "%" in u or "porc" in u


def format_value(val: Any, unit: str = "", compact: bool = True) -> str:
    """Formatea un valor numérico respetando su unidad de medición."""
    num = clean_numeric(val)
    if num is None:
        return "S/D"

    u = clean_text(unit)
    u_low = u.lower()

    if is_percentage_unit(u):
        # En el Excel los porcentajes vienen como fracción decimal (0.91 = 91%, 0.0002 = 0.020%)
        pct = num * 100.0 if abs(num) <= 5.0 else num
        if abs(pct) == 0:
            return "0.00%"
        if abs(pct) < 0.1:
            return f"{pct:.3f}%"
        if abs(pct) < 2.0:
            return f"{pct:.2f}%"
        return f"{pct:.1f}%"

    if "min" in u_low:
        return f"{num:,.0f} Min" if abs(num) >= 10 else f"{num:,.1f} Min"

    if "lts/hl" in u_low.replace(" ", ""):
        return f"{num:,.2f} Lts/Hl"

    if u_low in {"l", "lts", "cjs", "cajas", "und", "unidades", "bs"}:
        if compact and abs(num) >= 1_000_000:
            suffix = f" {u}" if u else ""
            return f"{num / 1_000_000:,.2f}M{suffix}"
        if compact and abs(num) >= 100_000:
            suffix = f" {u}" if u else ""
            return f"{num / 1_000:,.1f}k{suffix}"
        suffix = f" {u}" if u else ""
        if abs(num - round(num)) < 1e-6:
            return f"{num:,.0f}{suffix}"
        return f"{num:,.2f}{suffix}"

    # Genérico
    suffix = f" {u}" if u else ""
    if abs(num) >= 1_000_000 and compact:
        return f"{num / 1_000_000:,.2f}M{suffix}"
    if abs(num - round(num)) < 1e-6 and abs(num) >= 10:
        return f"{num:,.0f}{suffix}"
    return f"{num:,.2f}{suffix}"


def format_pct(ratio: Any, decimals: int = 1) -> str:
    """Formatea un ratio de cumplimiento (0.95 -> '95.0%')."""
    num = clean_numeric(ratio)
    if num is None:
        return "S/D"
    pct = num * 100.0 if abs(num) <= 5.0 else num
    return f"{pct:.{decimals}f}%"


def format_diff(meta: Any, real: Any, unit: str = "") -> str:
    """Formatea la brecha (Real - Meta) respetando la unidad."""
    m = clean_numeric(meta)
    r = clean_numeric(real)
    if m is None or r is None:
        return "S/D"
    diff = r - m
    sign = "+" if diff > 0 else ""
    if is_percentage_unit(unit):
        pp = diff * 100.0 if (abs(m) <= 5.0 and abs(r) <= 5.0) else diff
        if abs(pp) < 0.1 and pp != 0:
            return f"{sign}{pp:.3f} pp"
        return f"{sign}{pp:.2f} pp"
    return f"{sign}{format_value(diff, unit, compact=True)}"
