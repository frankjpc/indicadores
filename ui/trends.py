"""Sección D: Evolución semanal y mensual en gráficas de líneas cronológicas."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.charts import chart_main_line_trend, chart_status_evolution_lines
from src.data_loader import get_ordered_months, get_ordered_periods
from src.metrics import compute_kpis
from ui.components import render_section_header


def render_trends(df: pd.DataFrame) -> None:
    render_section_header(
        "Evolución semanal y mensual",
        "Gráficas de líneas cronológicas (Semana 40 a Semana 39) separadas por unidad de medición. Pulsa un punto para ver el detalle.",
    )

    if df.empty:
        st.warning("No hay registros disponibles con los filtros actuales.")
        return

    c1, c2, c3 = st.columns([1.2, 2.2, 1.3])
    with c1:
        granularity = st.radio(
            "Escala temporal",
            options=["Semanal", "Mensual"],
            horizontal=True,
            key="trend_granularity",
        )
    with c2:
        ind_options = ["Tendencia de cumplimiento (% sobre evaluables)"] + sorted(df["Indicador"].unique().tolist())
        chosen_ind = st.selectbox(
            "Indicador (elige uno para comparar Meta vs Real en su unidad)",
            options=ind_options,
            key="trend_indicator",
        )
    with c3:
        show_all = st.checkbox("Incluir semanas sin Real", value=True, key="trend_show_all")

    indicator_arg = None if chosen_ind.startswith("Tendencia de cumplimiento") else chosen_ind

    fig_trend = chart_main_line_trend(
        df,
        indicator_name=indicator_arg,
        granularity=granularity,
        show_all_periods=show_all,
        height=390,
    )
    event = st.plotly_chart(
        fig_trend,
        width="stretch",
        on_select="rerun",
        selection_mode="points",
        key="trend_line_chart",
    )

    selected_points = event.get("selection", {}).get("points", []) if isinstance(event, dict) else []
    if selected_points:
        clicked_label = selected_points[0].get("x")
        if indicator_arg:
            st.session_state["detail_target"] = {
                "type": "indicator",
                "name": indicator_arg,
                "period": str(clicked_label) if clicked_label else None,
            }
            st.rerun()

    st.plotly_chart(
        chart_status_evolution_lines(df, granularity=granularity, height=320),
        width="stretch",
        key="trend_status_lines_chart",
    )

    with st.expander(f"Ver tabla resumen cronológica ({granularity})", expanded=False):
        if granularity == "Mensual":
            rows = []
            for m in get_ordered_months(df):
                k = compute_kpis(df[df["Mes"] == m])
                rows.append(
                    {
                        "Mes": m,
                        "Total": k["total_registros"],
                        "Evaluables": k["evaluables"],
                        "Cumplen": k["cumplen"],
                        "Fuera de meta": k["fuera_de_meta"],
                        "Pendientes": k["pendientes"],
                        "% Cumplimiento": f"{k['tasa_cumplimiento_pct']:.1f}%" if k["tasa_cumplimiento_pct"] is not None else "—",
                    }
                )
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        else:
            rows = []
            for p in get_ordered_periods(df):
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
                        "% Cumplimiento": f"{k['tasa_cumplimiento_pct']:.1f}%" if k["tasa_cumplimiento_pct"] is not None else "—",
                    }
                )
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
