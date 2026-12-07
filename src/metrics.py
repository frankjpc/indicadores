"""Motor de KPIs, snapshots sincronizados por filtros y comparativa interanual."""
from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd

from src.excel_parser import ParsedWorkbook
from src.rules import (
    DEPT_ORDER,
    ESTADO_EN_META,
    ESTADO_FUERA,
    ESTADO_PENDIENTE,
    EXCLUDED_DEPT_CODES,
    classify_compliance,
    clean_numeric,
    dept_display_name,
    is_percentage_unit,
    normalize_indicator_type,
)


def get_available_weeks_for_month(wb: ParsedWorkbook, mes: Optional[str] = None) -> pd.DataFrame:
    """Retorna las semanas del calendario fiscal en orden cronológico, filtradas por Mes si aplica."""
    cal = wb.calendar_df.copy()
    if cal.empty:
        return cal
    if mes and mes != "Todos":
        cal = cal[cal["Mes"] == mes]
    return cal.sort_values("Orden_Semana").reset_index(drop=True)


def build_period_snapshot(
    wb: ParsedWorkbook,
    mes: Optional[str] = None,
    semana: Optional[int] = None,
    dept_code: Optional[str] = None,
    active_only: bool = True,
) -> pd.DataFrame:
    """Construye la matriz de indicadores para el corte seleccionado (Mes / Semana / Departamento).

    Cada fila incluye:
      - Sem_* (semana seleccionada o última disponible del filtro)
      - Mes_* (mes seleccionado o último disponible)
      - Anual_* (acumulado del ejercicio)
      - Eval_* (métrica activa según el nivel de filtro: Semana -> Mes -> Anual)
    """
    if wb.tablero_df.empty:
        return pd.DataFrame()

    base = wb.tablero_df.copy()
    base = base[~base["Area_Code"].isin(EXCLUDED_DEPT_CODES)]
    if active_only and "Activo" in base.columns:
        base = base[base["Activo"] == "Si"]
    if dept_code and dept_code != "Todos":
        base = base[base["Area_Code"] == dept_code]

    if base.empty:
        return base

    w_df = wb.weekly_df
    m_df = wb.monthly_df

    mes_clean = None if (not mes or mes == "Todos") else mes
    sem_clean = int(semana) if semana is not None else None

    rows: list[dict[str, Any]] = []
    for row in base.to_dict("records"):
        ind = row["Indicador"]
        tipo = row["Tipo"]
        meta_info = wb.indicators_meta.get(ind, {})

        # 1) Valor Semanal
        sem_meta, sem_real = None, None
        ind_w = w_df[w_df["Indicador"] == ind] if not w_df.empty else pd.DataFrame()
        if not ind_w.empty:
            if sem_clean is not None:
                match_w = ind_w[ind_w["Semana"] == sem_clean]
                if not match_w.empty:
                    sem_meta = clean_numeric(match_w.iloc[0]["Meta"])
                    sem_real = clean_numeric(match_w.iloc[0]["Real"])
            else:
                sub_w = ind_w[ind_w["Mes"] == mes_clean] if mes_clean else ind_w
                valid_w = sub_w[sub_w["Real"].notna()]
                if not valid_w.empty:
                    last_w = valid_w.sort_values("Orden_Semana").iloc[-1]
                    sem_meta = clean_numeric(last_w["Meta"])
                    sem_real = clean_numeric(last_w["Real"])
                elif not sub_w.empty:
                    sem_meta = clean_numeric(sub_w.iloc[0]["Meta"])
        elif sem_clean is None or sem_clean == wb.tablero_sem_ref:
            sem_meta = clean_numeric(row.get("Sem_Meta"))
            sem_real = clean_numeric(row.get("Sem_Real"))

        sem_est, sem_sub, sem_cump = classify_compliance(sem_meta, sem_real, tipo)

        # 2) Valor Mensual
        mes_meta, mes_real = None, None
        ind_m = m_df[m_df["Indicador"] == ind] if not m_df.empty else pd.DataFrame()
        if not ind_m.empty:
            if mes_clean is not None:
                match_m = ind_m[ind_m["Mes"] == mes_clean]
                if not match_m.empty:
                    mes_meta = clean_numeric(match_m.iloc[0]["Meta"])
                    mes_real = clean_numeric(match_m.iloc[0]["Real"])
            else:
                valid_m = ind_m[ind_m["Real"].notna()]
                if not valid_m.empty:
                    last_m = valid_m.sort_values("Orden_Mes").iloc[-1]
                    mes_meta = clean_numeric(last_m["Meta"])
                    mes_real = clean_numeric(last_m["Real"])
                elif not ind_m.empty:
                    mes_meta = clean_numeric(ind_m.iloc[0]["Meta"])
        elif mes_clean is None or mes_clean == wb.tablero_mes_ref:
            mes_meta = clean_numeric(row.get("Mes_Meta"))
            mes_real = clean_numeric(row.get("Mes_Real"))

        mes_est, mes_sub, mes_cump = classify_compliance(mes_meta, mes_real, tipo)

        # 3) Valor Anual
        anu_meta = clean_numeric(row.get("Anual_Meta"))
        anu_real = clean_numeric(row.get("Anual_Real"))
        if anu_real is None and not ind_m.empty and ind_m["Real"].notna().any():
            # Fallback limpio solo cuando Tablero no tiene el dato anual
            anu_real = float(ind_m["Real"].dropna().mean())
            if anu_meta is None and ind_m["Meta"].notna().any():
                anu_meta = float(ind_m["Meta"].dropna().mean())
        anu_est, anu_sub, anu_cump = classify_compliance(anu_meta, anu_real, tipo)

        # 4) Nivel de evaluación activo para KPIs unificados
        if sem_clean is not None and (not ind_w.empty or sem_real is not None):
            eval_meta, eval_real, eval_cump, eval_est, eval_sub = (
                sem_meta,
                sem_real,
                sem_cump,
                sem_est,
                sem_sub,
            )
            eval_fuente = f"Sem {sem_clean}"
        elif mes_clean is not None:
            eval_meta, eval_real, eval_cump, eval_est, eval_sub = (
                mes_meta,
                mes_real,
                mes_cump,
                mes_est,
                mes_sub,
            )
            eval_fuente = mes_clean
        else:
            # Vista general del ejercicio: usar Anual si tiene datos, sino Mensual, sino Semanal
            if anu_real is not None:
                eval_meta, eval_real, eval_cump, eval_est, eval_sub = (
                    anu_meta,
                    anu_real,
                    anu_cump,
                    anu_est,
                    anu_sub,
                )
                eval_fuente = "Anual"
            elif mes_real is not None:
                eval_meta, eval_real, eval_cump, eval_est, eval_sub = (
                    mes_meta,
                    mes_real,
                    mes_cump,
                    mes_est,
                    mes_sub,
                )
                eval_fuente = "Mensual"
            else:
                eval_meta, eval_real, eval_cump, eval_est, eval_sub = (
                    sem_meta,
                    sem_real,
                    sem_cump,
                    sem_est,
                    sem_sub,
                )
                eval_fuente = "Semanal"

        rows.append(
            {
                "Ejercicio": wb.ejercicio,
                "Indicador": ind,
                "Area_Code": row["Area_Code"],
                "Departamento": row["Departamento"],
                "UM": meta_info.get("Unidad") or row["UM"],
                "Tipo": tipo,
                "GDD": meta_info.get("GDD") or row["GDD"],
                "Hoja": row["Hoja"],
                "Responsables": meta_info.get("Responsables", ""),
                "Observaciones": meta_info.get("Observaciones", ""),
                "Sem_Meta": sem_meta,
                "Sem_Real": sem_real,
                "Sem_Cumplimiento": sem_cump,
                "Sem_Cumplimiento_Pct": round(sem_cump * 100.0, 2) if sem_cump is not None else np.nan,
                "Sem_Estado": sem_est,
                "Sem_Subestado": sem_sub,
                "Mes_Meta": mes_meta,
                "Mes_Real": mes_real,
                "Mes_Cumplimiento": mes_cump,
                "Mes_Cumplimiento_Pct": round(mes_cump * 100.0, 2) if mes_cump is not None else np.nan,
                "Mes_Estado": mes_est,
                "Mes_Subestado": mes_sub,
                "Anual_Meta": anu_meta,
                "Anual_Real": anu_real,
                "Anual_Cumplimiento": anu_cump,
                "Anual_Cumplimiento_Pct": round(anu_cump * 100.0, 2) if anu_cump is not None else np.nan,
                "Anual_Estado": anu_est,
                "Anual_Subestado": anu_sub,
                "Eval_Meta": eval_meta,
                "Eval_Real": eval_real,
                "Eval_Cumplimiento": eval_cump,
                "Eval_Cumplimiento_Pct": round(eval_cump * 100.0, 2) if eval_cump is not None else np.nan,
                "Eval_Estado": eval_est,
                "Eval_Subestado": eval_sub,
                "Eval_Fuente": eval_fuente,
            }
        )

    return pd.DataFrame(rows)


def compute_kpis(snapshot_df: pd.DataFrame, prefix: str = "Eval") -> dict[str, Any]:
    """Calcula KPIs consolidados a partir de un snapshot."""
    if snapshot_df is None or snapshot_df.empty:
        return {
            "total": 0,
            "evaluables": 0,
            "en_meta": 0,
            "fuera_meta": 0,
            "alerta": 0,
            "critico": 0,
            "pendientes": 0,
            "pct_cumplimiento": None,
            "avg_cumplimiento": None,
        }

    est_col = f"{prefix}_Estado"
    sub_col = f"{prefix}_Subestado"
    pct_col = f"{prefix}_Cumplimiento_Pct"

    total = int(len(snapshot_df))
    en_meta = int((snapshot_df[est_col] == ESTADO_EN_META).sum())
    fuera_meta = int((snapshot_df[est_col] == ESTADO_FUERA).sum())
    pendientes = int((snapshot_df[est_col] == ESTADO_PENDIENTE).sum())
    evaluables = en_meta + fuera_meta
    alerta = int((snapshot_df[sub_col] == "Alerta").sum())
    critico = int((snapshot_df[sub_col] == "Crítico").sum())

    pct_cumplimiento = round((en_meta / evaluables) * 100.0, 1) if evaluables > 0 else None
    valid_pcts = snapshot_df[pct_col].dropna()
    avg_cumplimiento = round(float(valid_pcts.mean()), 1) if not valid_pcts.empty else None

    return {
        "total": total,
        "evaluables": evaluables,
        "en_meta": en_meta,
        "fuera_meta": fuera_meta,
        "alerta": alerta,
        "critico": critico,
        "pendientes": pendientes,
        "pct_cumplimiento": pct_cumplimiento,
        "avg_cumplimiento": avg_cumplimiento,
    }


def compute_department_summary(snapshot_df: pd.DataFrame, prefix: str = "Eval") -> pd.DataFrame:
    """Agrega el desempeño por departamento (AyT, CT, MEI, NAC)."""
    cols = [
        "Area_Code",
        "Departamento",
        "Total",
        "Evaluables",
        "En_Meta",
        "Fuera_Meta",
        "Pendientes",
        "Pct_Cumplimiento",
        "Promedio_Cump",
    ]
    if snapshot_df is None or snapshot_df.empty:
        return pd.DataFrame(columns=cols)

    records: list[dict[str, Any]] = []
    present_codes = list(snapshot_df["Area_Code"].dropna().unique())
    ordered_codes = [c for c in DEPT_ORDER if c in present_codes] + [
        c for c in present_codes if c not in DEPT_ORDER
    ]

    for code in ordered_codes:
        sub = snapshot_df[snapshot_df["Area_Code"] == code]
        kpis = compute_kpis(sub, prefix=prefix)
        records.append(
            {
                "Area_Code": code,
                "Departamento": dept_display_name(code),
                "Total": kpis["total"],
                "Evaluables": kpis["evaluables"],
                "En_Meta": kpis["en_meta"],
                "Fuera_Meta": kpis["fuera_meta"],
                "Pendientes": kpis["pendientes"],
                "Pct_Cumplimiento": kpis["pct_cumplimiento"],
                "Promedio_Cump": kpis["avg_cumplimiento"],
            }
        )
    return pd.DataFrame(records, columns=cols)


def get_indicator_series(
    wb: ParsedWorkbook,
    indicador: str,
    periodicity: str = "Semanal",
    mes_filter: Optional[str] = None,
) -> tuple[pd.DataFrame, str]:
    """Obtiene la serie cronológica (Semanal o Mensual) de un indicador.

    Preserva todos los períodos (incluso pendientes) para que la línea de Meta
    siempre se grafique completa. Si el indicador no tiene tabla semanal, cae a Mensual.
    """
    w_sub = wb.weekly_df[wb.weekly_df["Indicador"] == indicador].copy() if not wb.weekly_df.empty else pd.DataFrame()
    m_sub = wb.monthly_df[wb.monthly_df["Indicador"] == indicador].copy() if not wb.monthly_df.empty else pd.DataFrame()

    if periodicity == "Semanal" and not w_sub.empty:
        if mes_filter and mes_filter != "Todos":
            filtered = w_sub[w_sub["Mes"] == mes_filter]
            if not filtered.empty:
                w_sub = filtered
        return w_sub.sort_values("Orden_Semana").reset_index(drop=True), "Semanal"

    if not m_sub.empty:
        return m_sub.sort_values("Orden_Mes").reset_index(drop=True), "Mensual"

    return pd.DataFrame(), periodicity


def compute_interannual_comparison(
    wb_current: ParsedWorkbook,
    wb_previous: ParsedWorkbook,
    mes: Optional[str] = None,
    semana: Optional[int] = None,
    dept_code: Optional[str] = None,
) -> pd.DataFrame:
    """Compara el mismo período (Semana / Mes / Anual) entre dos ejercicios fiscales cargados."""
    snap_cur = build_period_snapshot(wb_current, mes=mes, semana=semana, dept_code=dept_code)
    snap_prev = build_period_snapshot(wb_previous, mes=mes, semana=semana, dept_code=dept_code)

    if snap_cur.empty:
        return pd.DataFrame()

    prev_map = (
        {r["Indicador"]: r for r in snap_prev.to_dict("records")}
        if not snap_prev.empty
        else {}
    )

    records: list[dict[str, Any]] = []
    for cur in snap_cur.to_dict("records"):
        ind = cur["Indicador"]
        prev = prev_map.get(ind, {})
        tipo = normalize_indicator_type(cur["Tipo"])
        um = cur["UM"]

        r_cur = clean_numeric(cur["Eval_Real"])
        r_prev = clean_numeric(prev.get("Eval_Real"))
        m_cur = clean_numeric(cur["Eval_Meta"])
        c_cur = clean_numeric(cur["Eval_Cumplimiento_Pct"])
        c_prev = clean_numeric(prev.get("Eval_Cumplimiento_Pct"))

        delta_real = (r_cur - r_prev) if (r_cur is not None and r_prev is not None) else None
        delta_pct = (
            ((r_cur - r_prev) / abs(r_prev)) * 100.0
            if (r_cur is not None and r_prev is not None and abs(r_prev) > 1e-12)
            else None
        )
        delta_cump_pp = (c_cur - c_prev) if (c_cur is not None and c_prev is not None) else None

        if delta_real is None:
            veredicto = "Sin comparativo"
        elif abs(delta_real) < 1e-9:
            veredicto = "Igual"
        elif (tipo == "Directo" and delta_real > 0) or (tipo == "Indirecto" and delta_real < 0):
            veredicto = "Mejoró"
        else:
            veredicto = "Sin mejora"

        records.append(
            {
                "Indicador": ind,
                "Area_Code": cur["Area_Code"],
                "Departamento": cur["Departamento"],
                "UM": um,
                "Tipo": tipo,
                "Meta_Actual": m_cur,
                "Real_Anterior": r_prev,
                "Real_Actual": r_cur,
                "Cump_Anterior_Pct": c_prev,
                "Cump_Actual_Pct": c_cur,
                "Estado_Actual": cur["Eval_Estado"],
                "Delta_Real": delta_real,
                "Delta_Pct": round(delta_pct, 2) if delta_pct is not None else np.nan,
                "Delta_Cump_pp": round(delta_cump_pp, 2) if delta_cump_pp is not None else np.nan,
                "Veredicto": veredicto,
            }
        )

    return pd.DataFrame(records)
