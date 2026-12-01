"""Sección A: Resumen ejecutivo."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.charts import chart_department_performance, chart_status_distribution
from src.metrics import compute_department_summary, compute_indicator_summary, compute_kpis
from src.rules import format_value
from ui.components import render_kpi_row, render_section_header


def render_overview(df: pd.DataFrame, eval_mode: str) -> None:
    render_section_header(
        "Resumen ejecutivo",
        "Vista consolidada del desempeño operativo, cumplimiento sobre registros evaluables y estado general de la base de datos.",
    )

    if df.empty:
        st.warning("No hay registros que coincidan con los filtros seleccionados.")
        return

    kpis = compute_kpis(df)
    render_kpi_row(kpis)

    if eval_mode == "simple" and kpis["evaluables"] > 0:
        indirect_eval = df[(df["evaluable"] == True) & (df["Tipo_Indicador"] == "Indirecto")]  # noqa: E712
        if not indirect_eval.empty:
            st.info(
                f"Modo de cálculo activo: **Regla inicial (Real >= Meta)**. "
                f"Se detectaron **{len(indirect_eval)}** registros evaluables de tipo *Indirecto* "
                "(donde un valor menor suele ser favorable). Puedes alternar al modo *Corporativo (Directo / Indirecto)* en el menú lateral."
            )

    st.markdown("<br>", unsafe_allow_html=True)

    dept_df = compute_department_summary(df)
    col1, col2 = st.columns([1.3, 1.0])

    with col1:
        fig_dept = chart_department_performance(dept_df)
        event = st.plotly_chart(
            fig_dept,
            width="stretch",
            on_select="rerun",
            selection_mode="points",
            key="overview_dept_chart",
        )

    with col2:
        fig_status = chart_status_distribution(df)
        st.plotly_chart(fig_status, width="stretch", key="overview_status_chart")

    # Detalle interactivo si el usuario selecciona una barra del gráfico por departamento
    selected_points = (
        event.get("selection", {}).get("points", []) if isinstance(event, dict) else []
    )
    if selected_points:
        dept_name = selected_points[0].get("x")
        if dept_name:
            st.subheader(f"Detalle seleccionado: {dept_name}")
            sub = df[df["Departamento"] == dept_name]
            ind_sub = compute_indicator_summary(sub)
            _render_indicator_preview_table(ind_sub)
    else:
        st.subheader("Resumen comparativo por departamento")
        display_dept = dept_df.copy()
        display_dept["% Cumplimiento"] = display_dept.apply(
            lambda r: f"{r['Tasa_Cumplimiento_Pct']:.1f}% ({r['Cumplen']}/{r['Evaluables']})"
            if pd.notna(r["Tasa_Cumplimiento_Pct"])
            else "Sin evaluables",
            axis=1,
        )
        st.dataframe(
            display_dept[
                [
                    "Departamento_Cod",
                    "Departamento",
                    "Indicadores",
                    "Total_Registros",
                    "Evaluables",
                    "Cumplen",
                    "Fuera_de_Meta",
                    "Pendientes",
                    "% Cumplimiento",
                ]
            ].rename(
                columns={
                    "Departamento_Cod": "Código",
                    "Total_Registros": "Total",
                    "Fuera_de_Meta": "Fuera de meta",
                }
            ),
            width="stretch",
            hide_index=True,
        )


def _render_indicator_preview_table(ind_df: pd.DataFrame) -> None:
    if ind_df.empty:
        st.info("Sin indicadores en este filtro.")
        return
    tbl = pd.DataFrame()
    tbl["Indicador"] = ind_df["Indicador"]
    tbl["Unidad"] = ind_df["Unidad"]
    tbl["Tipo"] = ind_df["Tipo_Indicador"]
    tbl["Evaluables"] = ind_df["Evaluables"]
    tbl["Cumplen"] = ind_df["Cumplen"]
    tbl["Fuera de meta"] = ind_df["Fuera_de_Meta"]
    tbl["Pendientes"] = ind_df["Pendientes"]
    tbl["Último Meta"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Meta"], ind_df["Unidad"])]
    tbl["Último Real"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Real"], ind_df["Unidad"])]
    tbl["Estado Actual"] = ind_df["Ultimo_Estado"]
    st.dataframe(tbl, width="stretch", hide_index=True)
