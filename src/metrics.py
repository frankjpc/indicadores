"""Cálculo de KPIs y agregaciones sin mezclar unidades incompatibles."""

from __future__ import annotations

from typing import Any, Optional
import pandas as pd

from src.rules import (
    STATUS_CUMPLE,
    STATUS_FUERA,
    STATUS_PENDIENTE,
    SUBSTATUS_ALERTA,
    SUBSTATUS_CRITICO,
    SUBSTATUS_SIN_DATOS,
    SUBSTATUS_SIN_META,
    SUBSTATUS_SIN_REAL,
)


def compute_kpis(df: pd.DataFrame) -> dict[str, Any]:
    """Calcula KPIs de conteo y tasa de cumplimiento sobre registros evaluables."""
    total = int(len(df))
    if total == 0:
        return {
            "total_registros": 0,
            "evaluables": 0,
            "cumplen": 0,
            "fuera_de_meta": 0,
            "pendientes": 0,
            "alerta": 0,
            "critico": 0,
            "sin_real": 0,
            "sin_meta": 0,
            "sin_datos": 0,
            "tasa_cumplimiento_pct": None,
            "promedio_logro_pct": None,
        }

    evaluables_df = df[df["evaluable"] == True]  # noqa: E712
    evaluables = int(len(evaluables_df))
    cumplen = int((df["estado"] == STATUS_CUMPLE).sum())
    fuera = int((df["estado"] == STATUS_FUERA).sum())
    pendientes = int((df["estado"] == STATUS_PENDIENTE).sum())

    alerta = int((df["subestado"] == SUBSTATUS_ALERTA).sum())
    critico = int((df["subestado"] == SUBSTATUS_CRITICO).sum())
    sin_real = int((df["subestado"] == SUBSTATUS_SIN_REAL).sum())
    sin_meta = int((df["subestado"] == SUBSTATUS_SIN_META).sum())
    sin_datos = int((df["subestado"] == SUBSTATUS_SIN_DATOS).sum())

    tasa = (cumplen / evaluables * 100.0) if evaluables > 0 else None

    valid_ratios = evaluables_df["cumplimiento_ratio"].dropna()
    promedio_logro = float(valid_ratios.mean() * 100.0) if len(valid_ratios) > 0 else None

    return {
        "total_registros": total,
        "evaluables": evaluables,
        "cumplen": cumplen,
        "fuera_de_meta": fuera,
        "pendientes": pendientes,
        "alerta": alerta,
        "critico": critico,
        "sin_real": sin_real,
        "sin_meta": sin_meta,
        "sin_datos": sin_datos,
        "tasa_cumplimiento_pct": tasa,
        "promedio_logro_pct": promedio_logro,
    }


def compute_department_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Resumen por departamento basado en conteos de estado y % evaluables."""
    cols = [
        "Departamento_Cod",
        "Departamento",
        "Total_Registros",
        "Indicadores",
        "Evaluables",
        "Cumplen",
        "Fuera_de_Meta",
        "Pendientes",
        "Tasa_Cumplimiento_Pct",
        "Promedio_Logro_Pct",
    ]
    if df.empty:
        return pd.DataFrame(columns=cols)

    rows = []
    for (cod, nombre), grp in df.groupby(["Departamento_Cod", "Departamento"], sort=True):
        k = compute_kpis(grp)
        rows.append(
            {
                "Departamento_Cod": cod,
                "Departamento": nombre,
                "Total_Registros": k["total_registros"],
                "Indicadores": int(grp["Indicador"].nunique()),
                "Evaluables": k["evaluables"],
                "Cumplen": k["cumplen"],
                "Fuera_de_Meta": k["fuera_de_meta"],
                "Pendientes": k["pendientes"],
                "Tasa_Cumplimiento_Pct": k["tasa_cumplimiento_pct"],
                "Promedio_Logro_Pct": k["promedio_logro_pct"],
            }
        )
    return pd.DataFrame(rows, columns=cols)


def compute_indicator_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Resumen agrupado por indicador y su propia unidad (sin mezclar unidades)."""
    cols = [
        "Departamento_Cod",
        "Departamento",
        "Indicador",
        "Unidad",
        "Tipo_Indicador",
        "Periodicidad",
        "Total_Registros",
        "Evaluables",
        "Cumplen",
        "Fuera_de_Meta",
        "Pendientes",
        "Tasa_Cumplimiento_Pct",
        "Meta_Promedio",
        "Real_Promedio",
        "Diferencia_Promedio",
        "Ultimo_Periodo",
        "Ultimo_Meta",
        "Ultimo_Real",
        "Ultimo_Estado",
    ]
    if df.empty:
        return pd.DataFrame(columns=cols)

    rows = []
    group_cols = [
        "Departamento_Cod",
        "Departamento",
        "Indicador",
        "Unidad",
        "Tipo_Indicador",
        "Periodicidad",
    ]
    for keys, grp in df.groupby(group_cols, sort=True):
        cod, dept, ind, unit, tipo, per = keys
        k = compute_kpis(grp)
        eval_grp = grp[grp["evaluable"] == True].sort_values("Orden_Periodo")  # noqa: E712

        # Solo promediar Meta y Real dentro del mismo indicador y unidad sobre registros evaluables
        meta_avg: Optional[float] = float(eval_grp["Meta"].mean()) if not eval_grp.empty else None
        real_avg: Optional[float] = float(eval_grp["Real"].mean()) if not eval_grp.empty else None
        diff_avg: Optional[float] = float(eval_grp["diferencia"].mean()) if not eval_grp.empty else None

        if not eval_grp.empty:
            last_row = eval_grp.iloc[-1]
            ultimo_periodo = str(last_row["Semana_Etiqueta"])
            ultimo_meta = float(last_row["Meta"])
            ultimo_real = float(last_row["Real"])
            ultimo_estado = str(last_row["estado"])
        else:
            last_any = grp.sort_values("Orden_Periodo").iloc[-1]
            ultimo_periodo = str(last_any["Semana_Etiqueta"])
            ultimo_meta = float(last_any["Meta"]) if pd.notna(last_any["Meta"]) else None
            ultimo_real = None
            ultimo_estado = str(last_any["estado"])

        rows.append(
            {
                "Departamento_Cod": cod,
                "Departamento": dept,
                "Indicador": ind,
                "Unidad": unit,
                "Tipo_Indicador": tipo,
                "Periodicidad": per,
                "Total_Registros": k["total_registros"],
                "Evaluables": k["evaluables"],
                "Cumplen": k["cumplen"],
                "Fuera_de_Meta": k["fuera_de_meta"],
                "Pendientes": k["pendientes"],
                "Tasa_Cumplimiento_Pct": k["tasa_cumplimiento_pct"],
                "Meta_Promedio": meta_avg,
                "Real_Promedio": real_avg,
                "Diferencia_Promedio": diff_avg,
                "Ultimo_Periodo": ultimo_periodo,
                "Ultimo_Meta": ultimo_meta,
                "Ultimo_Real": ultimo_real,
                "Ultimo_Estado": ultimo_estado,
            }
        )
    return pd.DataFrame(rows, columns=cols)


def get_indicator_series(df: pd.DataFrame, indicador: str) -> pd.DataFrame:
    """Devuelve la serie cronológica ordenada de un único indicador."""
    sub = df[df["Indicador"] == indicador].copy()
    if sub.empty:
        return sub
    return sub.sort_values(["Fecha_Inicio", "Orden_Periodo"]).reset_index(drop=True)
