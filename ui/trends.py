"""Sección D: Evolución semanal y mensual en orden cronológico."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.charts import chart_evolution_lines
from src.data_loader import get_ordered_months, get_ordered_periods
from src.metrics import compute_kpis
from ui.components import format_records_for_display, render_section_header


def render_trends(df: pd.DataFrame) -> None:
    render_section_header(
        "Evolución semanal y mensual",
        "Seguimiento cronológico estricto desde Semana 40 (Octubre 2026) hasta Semana 39 (Septiembre 2027).",
    )

    if df.empty:
        st.warning("No hay registros disponibles con los filtros actuales.")
        return

    c1, c2 = st.columns([1, 2])
    with c1:
        granularity = st.radio(
            "Escala temporal",
            options=["Semanal", "Mensual"],
            horizontal=True,
            key="trend_granularity",
        )
    with c2:
        ind_options = ["Todos (tasa % cumplimiento evaluables)"] + sorted(df["Indicador"].unique().tolist())
        chosen_ind = st.selectbox(
            "Indicador a graficar (elige uno para ver valores en su unidad original)",
            options=ind_options,
            key="trend_indicator",
        )

    indicator_arg = None if chosen_ind.startswith("Todos (") else chosen_ind
    fig = chart_evolution_lines(df, granularity=granularity, indicator_name=indicator_arg)
    event = st.plotly_chart(
        fig,
        width="stretch",
        on_select="rerun",
        selection_mode="points",
        key="trend_line_chart",
    )

    selected_points = event.get("selection", {}).get("points", []) if isinstance(event, dict) else []
    if selected_points:
        label_clic = selected_points[0].get("x")
        if label_clic:
            st.subheader(f"Registros del período seleccionado: {label_clic}")
            if granularity == "Mensual":
                sub = df[df["Mes"] == label_clic]
            else:
                sub = df[df["Semana_Etiqueta"] == label_clic]
            if indicator_arg:
                sub = sub[sub["Indicador"] == indicator_arg]
            st.dataframe(format_records_for_display(sub), width="stretch", hide_index=True)

    # Resumen cronológico por mes o semana
    st.subheader(f"Tabla cronológica ({granularity})")
    if granularity == "Mensual":
        months = get_ordered_months(df)
        rows = []
        for m in months:
            sub = df[df["Mes"] == m]
            k = compute_kpis(sub)
            rows.append(
                {
                    "Mes": m,
                    "Total": k["total_registros"],
                    "Evaluables": k["evaluables"],
                    "Cumplen": k["cumplen"],
                    "Fuera de meta": k["fuera_de_meta"],
                    "Pendientes": k["pendientes"],
                    "% Cumplimiento": f"{k['tasa_cumplimiento_pct']:.1f}%"
                    if k["tasa_cumplimiento_pct"] is not None
                    else "—",
                }
            )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    else:
        periods = get_ordered_periods(df)
        rows = []
        for p in periods:
            sub = df[df["Semana_Etiqueta"] == p]
            k = compute_kpis(sub)
            f_ini = sub["Fecha_Inicio"].min()
            rows.append(
                {
                    "Período": p,
                    "Fecha Inicio": f_ini.strftime("%Y-%m-%d") if pd.notna(f_ini) else "—",
                    "Mes": str(sub["Mes"].iloc[0]),
                    "Total": k["total_registros"],
                    "Evaluables": k["evaluables"],
                    "Cumplen": k["cumplen"],
                    "Fuera de meta": k["fuera_de_meta"],
                    "Pendientes": k["pendientes"],
                    "% Cumplimiento": f"{k['tasa_cumplimiento_pct']:.1f}%"
                    if k["tasa_cumplimiento_pct"] is not None
                    else "—",
                }
            )
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
