"""Sección B: Desempeño por departamento y visualización de todos sus indicadores."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.charts import (
    chart_department_indicators_pct,
    chart_indicator_lines_meta_vs_real,
    chart_status_evolution_lines,
)
from src.metrics import compute_indicator_summary, compute_kpis, get_indicator_series
from src.rules import STATUS_CUMPLE, STATUS_FUERA, format_diff, format_value
from ui.components import render_kpi_card, render_section_header


def render_departments(df: pd.DataFrame) -> None:
    render_section_header(
        "Desempeño por departamento",
        "Consulta integral por departamento: KPIs, evolución de estados en líneas, tabla comparativa y gráficas individuales por indicador.",
    )

    if df.empty:
        st.warning("No hay registros disponibles con los filtros globales actuales.")
        return

    available_depts = sorted(df["Departamento"].dropna().unique().tolist())
    selected_dept = st.selectbox(
        "Selecciona un departamento",
        options=available_depts,
        index=0,
        key="dept_selector",
    )

    dept_df = df[df["Departamento"] == selected_dept]
    kpis = compute_kpis(dept_df)
    ind_df = compute_indicator_summary(dept_df)

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Cantidad de registros", f"{kpis['total_registros']:,}", f"Evaluables: {kpis['evaluables']}")
    with c2:
        render_kpi_card("Indicadores asociados", f"{dept_df['Indicador'].nunique()}", "Activos en este departamento", variant="info")
    with c3:
        tasa = f"{kpis['tasa_cumplimiento_pct']:.1f}%" if kpis["tasa_cumplimiento_pct"] is not None else "Sin evaluables"
        render_kpi_card("Cumplimiento", tasa, f"{kpis['cumplen']} / {kpis['evaluables']} evaluables", variant="cumple")
    with c4:
        render_kpi_card("Fuera de meta", f"{kpis['fuera_de_meta']:,}", f"Alerta: {kpis['alerta']} | Crítico: {kpis['critico']}", variant="fuera")
    with c5:
        render_kpi_card("Registros pendientes", f"{kpis['pendientes']:,}", f"Sin real: {kpis['sin_real']}", variant="pendiente")

    st.markdown("<br>", unsafe_allow_html=True)

    g1, g2 = st.columns(2)
    with g1:
        st.plotly_chart(
            chart_status_evolution_lines(dept_df, granularity="Semanal", height=340),
            width="stretch",
            key="dept_status_lines_chart",
        )
    with g2:
        st.plotly_chart(
            chart_department_indicators_pct(ind_df, selected_dept),
            width="stretch",
            key="dept_ind_pct_chart",
        )

    st.subheader(f"Tabla de indicadores — {selected_dept}")
    tbl = pd.DataFrame()
    tbl["Indicador"] = ind_df["Indicador"]
    tbl["Unidad"] = ind_df["Unidad"]
    tbl["Tipo"] = ind_df["Tipo_Indicador"]
    tbl["Periodicidad"] = ind_df["Periodicidad"]
    tbl["Evaluables"] = [f"{e} / {t}" for e, t in zip(ind_df["Evaluables"], ind_df["Total_Registros"])]
    tbl["% Cumplimiento"] = [
        f"{p:.1f}%" if pd.notna(p) else "Sin datos" for p in ind_df["Tasa_Cumplimiento_Pct"]
    ]
    tbl["Meta (Prom.)"] = [format_value(v, u) for v, u in zip(ind_df["Meta_Promedio"], ind_df["Unidad"])]
    tbl["Real (Prom.)"] = [format_value(v, u) for v, u in zip(ind_df["Real_Promedio"], ind_df["Unidad"])]
    tbl["Dif. Prom."] = [format_diff(v, u) for v, u in zip(ind_df["Diferencia_Promedio"], ind_df["Unidad"])]
    tbl["Últ. Estado"] = ind_df["Ultimo_Estado"]
    st.dataframe(tbl, width="stretch", hide_index=True)

    st.divider()
    st.subheader(f"Evolución individual por indicador en {selected_dept}")
    show_all_weeks = st.checkbox(
        "Mostrar todas las semanas del año fiscal en las gráficas individuales (incluyendo pendientes)",
        value=False,
        key="dept_show_all_weeks",
    )

    indicators_list = ind_df["Indicador"].tolist()
    for idx in range(0, len(indicators_list), 2):
        cols = st.columns(2)
        for col_offset in range(2):
            if idx + col_offset >= len(indicators_list):
                break
            ind_name = indicators_list[idx + col_offset]
            row_info = ind_df[ind_df["Indicador"] == ind_name].iloc[0]
            series = get_indicator_series(dept_df, ind_name)
            unit = str(row_info["Unidad"])

            estado_str = str(row_info["Ultimo_Estado"])
            badge_cls = (
                "cumple"
                if estado_str == STATUS_CUMPLE
                else ("fuera" if estado_str == STATUS_FUERA else "pendiente")
            )
            pct_str = (
                f"{row_info['Tasa_Cumplimiento_Pct']:.1f}% ({row_info['Cumplen']}/{row_info['Evaluables']})"
                if pd.notna(row_info["Tasa_Cumplimiento_Pct"])
                else "Sin evaluables"
            )

            with cols[col_offset]:
                with st.container(border=True):
                    h_left, h_right = st.columns([3.2, 1.2])
                    with h_left:
                        st.markdown(
                            f"""
                            <div class="ind-mini-header">
                                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                                    <strong style="color:#1B365D; font-size:1rem;">{ind_name}</strong>
                                    <span class="ind-badge {badge_cls}">{estado_str}</span>
                                </div>
                                <div style="color:#475569; font-size:0.82rem; margin-top:4px;">
                                    Unidad: <b>{unit}</b> · Tipo: <b>{row_info['Tipo_Indicador']}</b> ·
                                    Cumplimiento: <b>{pct_str}</b>
                                </div>
                                <div style="color:#0F172A; font-size:0.84rem; margin-top:4px;">
                                    Último Meta: <b>{format_value(row_info['Ultimo_Meta'], unit)}</b> |
                                    Último Real: <b>{format_value(row_info['Ultimo_Real'], unit)}</b>
                                    ({row_info['Ultimo_Periodo']})
                                </div>
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with h_right:
                        if st.button("Ver detalle →", key=f"dept_card_btn_{idx + col_offset}", width="stretch"):
                            st.session_state["detail_target"] = {
                                "type": "indicator",
                                "name": ind_name,
                                "period": None,
                            }
                            st.rerun()

                    fig_mini = chart_indicator_lines_meta_vs_real(
                        series,
                        ind_name,
                        unit,
                        granularity="Semanal",
                        show_all_periods=show_all_weeks,
                        height=275,
                    )
                    st.plotly_chart(
                        fig_mini,
                        width="stretch",
                        key=f"dept_mini_chart_{row_info['Departamento_Cod']}_{idx + col_offset}",
                    )
