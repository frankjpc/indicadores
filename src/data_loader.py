"""Carga, limpieza y ordenamiento cronológico de datos desde el archivo Excel."""

from __future__ import annotations

from pathlib import Path
from typing import BinaryIO, Union
import pandas as pd

from src.rules import FISCAL_MONTH_ORDER, EvalMode, apply_evaluation_rules

DEFAULT_EXCEL_PATH = Path(__file__).resolve().parent.parent / "data" / "Base_Datos_Looker_Studio_Tablero.xlsx"
TARGET_SHEET = "BD_Looker_Studio"

REQUIRED_COLUMNS = [
    "Fecha_Inicio",
    "Fecha_Fin",
    "Anio_Fiscal",
    "Mes_Orden",
    "Mes",
    "Semana",
    "Semana_Etiqueta",
    "Periodicidad",
    "Departamento_Cod",
    "Departamento",
    "Indicador",
    "Unidad",
    "Tipo_Indicador",
    "GDD",
    "Meta",
    "Real",
]


def load_raw_excel(source: Union[Path, str, BinaryIO] = DEFAULT_EXCEL_PATH) -> pd.DataFrame:
    """Lee la hoja BD_Looker_Studio sin modificar el archivo original ni imputar ceros."""
    df = pd.read_excel(source, sheet_name=TARGET_SHEET, engine="openpyxl")

    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(
            f"El archivo Excel no contiene las columnas esperadas en '{TARGET_SHEET}': {missing}"
        )

    # Limpiar posibles filas completamente vacías al final
    df = df.dropna(how="all").copy()

    # Normalizar fechas
    df["Fecha_Inicio"] = pd.to_datetime(df["Fecha_Inicio"], errors="coerce")
    df["Fecha_Fin"] = pd.to_datetime(df["Fecha_Fin"], errors="coerce")

    # Preservar Meta y Real como numéricos con NaN intactos (jamás fillna(0))
    df["Meta"] = pd.to_numeric(df["Meta"], errors="coerce")
    df["Real"] = pd.to_numeric(df["Real"], errors="coerce")
    df["Semana"] = pd.to_numeric(df["Semana"], errors="coerce").astype("Int64")

    # Limpiar strings
    str_cols = [
        "Anio_Fiscal",
        "Mes_Orden",
        "Mes",
        "Semana_Etiqueta",
        "Periodicidad",
        "Departamento_Cod",
        "Departamento",
        "Indicador",
        "Unidad",
        "Tipo_Indicador",
        "GDD",
    ]
    for col in str_cols:
        df[col] = df[col].astype("string").str.strip()

    # Orden operativo cronológico del mes fiscal (Octubre=1 .. Septiembre=12)
    df["Mes_Fiscal_Num"] = df["Mes"].map(FISCAL_MONTH_ORDER).fillna(99).astype(int)
    df["Orden_Mes_Clave"] = (
        df["Anio_Fiscal"].fillna("") + "-" + df["Mes_Fiscal_Num"].astype(str).str.zfill(2)
    )

    # Orden cronológico estricto de semanas/períodos por Fecha_Inicio
    df["Es_Mensual"] = (df["Periodicidad"] == "Mensual").astype(int)
    df = df.sort_values(
        by=["Fecha_Inicio", "Es_Mensual", "Departamento_Cod", "Indicador"],
        ascending=[True, True, True, True],
        kind="mergesort",
    ).reset_index(drop=True)

    # Índice cronológico único por etiqueta de semana/período
    period_order = (
        df[["Semana_Etiqueta", "Fecha_Inicio", "Es_Mensual"]]
        .drop_duplicates(subset=["Semana_Etiqueta"])
        .sort_values(["Fecha_Inicio", "Es_Mensual"])
        .reset_index(drop=True)
    )
    period_map = {row["Semana_Etiqueta"]: idx for idx, row in period_order.iterrows()}
    df["Orden_Periodo"] = df["Semana_Etiqueta"].map(period_map).astype(int)

    return df


def load_processed_data(
    source: Union[Path, str, BinaryIO] = DEFAULT_EXCEL_PATH,
    mode: EvalMode = "corporativo",
) -> pd.DataFrame:
    """Carga los datos crudos y aplica las reglas de evaluación seleccionadas."""
    raw_df = load_raw_excel(source)
    return apply_evaluation_rules(raw_df, mode=mode)


def get_ordered_months(df: pd.DataFrame) -> list[str]:
    """Devuelve los meses ordenados cronológicamente según el año fiscal."""
    if df.empty:
        return []
    ordered = (
        df[["Mes", "Orden_Mes_Clave"]]
        .dropna(subset=["Mes"])
        .drop_duplicates(subset=["Mes"])
        .sort_values("Orden_Mes_Clave")
    )
    return ordered["Mes"].tolist()


def get_ordered_periods(df: pd.DataFrame) -> list[str]:
    """Devuelve las etiquetas de semana/período ordenadas cronológicamente."""
    if df.empty:
        return []
    ordered = (
        df[["Semana_Etiqueta", "Orden_Periodo"]]
        .dropna(subset=["Semana_Etiqueta"])
        .drop_duplicates(subset=["Semana_Etiqueta"])
        .sort_values("Orden_Periodo")
    )
    return ordered["Semana_Etiqueta"].tolist()
