"""Láminas Departamentales (AyT, CT, MEI): tabla corporativa, líneas e indicadores."""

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
from ui.components import (
    format_status_pill,
    render_kpi_card,
    render_polar_banner,
    render_polar_footer,
)


def render_departments(df: pd.DataFrame) -> None:
    if df.empty:
        render_polar_banner(
            title="Desempeño por Departamento",
            subtitle="Sin registros disponibles con los filtros globales actuales.",
            period_str="Sin datos",
            slide_label="Láminas 02–04",
        )
        st.warning("No hay registros disponibles con los filtros globales actuales.")
        return

    available_depts = sorted(df["Departamento"].dropna().unique().tolist())

    # Selector de departamento sincronizado
    selected_dept = st.selectbox(
        "Selecciona un departamento",
        options=available_depts,
        index=0,
        key="dept_selector",
    )

    dept_df = df[df["Departamento"] == selected_dept]
    kpis = compute_kpis(dept_df)
    ind_df = compute_indicator_summary(dept_df)

    slide_num = (
        "Lámina 02 / 05"
        if "Abastecimiento" in selected_dept
        else ("Lámina 03 / 05" if "Coordinación" in selected_dept else "Lámina 04 / 05")
    )
    f_min = dept_df["Fecha_Inicio"].min().strftime("%d/%m/%Y")
    f_max = dept_df["Fecha_Fin"].max().strftime("%d/%m/%Y")

    render_polar_banner(
        title=f"{selected_dept}",
        subtitle=f"{dept_df['Indicador'].nunique()} indicadores asociados · Comparativa Meta vs Real por unidad y evolución en líneas",
        period_str=f"{f_min} al {f_max}",
        badge_text=f"DEPARTAMENTO · {dept_df['Departamento_Cod'].iloc[0]}",
        slide_label=slide_num,
    )

    # ─── 5 Tarjetas KPI del Departamento ──────────────────────────────────────
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Cantidad de registros", f"{kpis['total_registros']:,}", f"Evaluables: {kpis['evaluables']}", icon_text="Σ")
    with c2:
        render_kpi_card("Indicadores", f"{dept_df['Indicador'].nunique()}", "Asociados al área", variant="info", icon_text="#")
    with c3:
        tasa = f"{kpis['tasa_cumplimiento_pct']:.1f}%" if kpis["tasa_cumplimiento_pct"] is not None else "Sin evaluables"
        render_kpi_card("Cumplimiento", tasa, f"{kpis['cumplen']} / {kpis['evaluables']} evaluables", variant="cumple", icon_text="✓")
    with c4:
        render_kpi_card("Fuera de meta", f"{kpis['fuera_de_meta']:,}", f"Alerta: {kpis['alerta']} · Crítico: {kpis['critico']}", variant="fuera", icon_text="!")
    with c5:
        render_kpi_card("Pendientes", f"{kpis['pendientes']:,}", f"Sin real: {kpis['sin_real']}", variant="pendiente", icon_text="◷")

    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

    # ─── Diseño de Lámina 2 Columnas (Gráfica izquierda + Tabla matriz derecha) ─
    left_col, right_col = st.columns([1.05, 1.35], gap="medium")

    with left_col:
        chart_view = st.radio(
            "Vista gráfica del departamento",
            options=["Tendencia de estados (Líneas)", "% Cumplimiento vs. Meta 100%"],
            horizontal=True,
            key="dept_chart_mode",
        )
        if chart_view == "Tendencia de estados (Líneas)":
            st.plotly_chart(
                chart_status_evolution_lines(dept_df, granularity="Semanal", height=360),
                width="stretch",
                key="dept_status_lines_chart",
            )
        else:
            st.plotly_chart(
                chart_department_indicators_pct(ind_df, selected_dept),
                width="stretch",
                key="dept_ind_pct_chart",
            )

    with right_col:
        st.markdown(f"**Indicadores de {selected_dept} (pulsa una fila para ver su detalle histórico)**")
        tbl = pd.DataFrame()
        tbl["Indicador (↑/↓)"] = [
            f"{ind} ({'↑' if t == 'Directo' else '↓'})"
            for ind, t in zip(ind_df["Indicador"], ind_df["Tipo_Indicador"])
        ]
        tbl["UM"] = ind_df["Unidad"]
        tbl["Meta"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Meta"], ind_df["Unidad"])]
        tbl["Real"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Real"], ind_df["Unidad"])]
        tbl["% Cump"] = [
            f"{p:.1f}%" if pd.notna(p) else "S/D" for p in ind_df["Tasa_Cumplimiento_Pct"]
        ]
        tbl["Vs. Meta"] = [
            format_status_pill(st_val, st_val) for st_val in ind_df["Ultimo_Estado"]
        ]
        tbl["Diferencia"] = [
            format_diff(v, u) for v, u in zip(ind_df["Diferencia_Promedio"], ind_df["Unidad"])
        ]

        sel_evt = st.dataframe(
            tbl,
            width="stretch",
            hide_index=True,
            height=360,
            on_select="rerun",
            selection_mode="single-row",
            key="dept_matrix_click",
        )
        sel_rows = sel_evt.get("selection", {}).get("rows", []) if isinstance(sel_evt, dict) else []
        if sel_rows:
            chosen = ind_df.iloc[sel_rows[0]]
            st.session_state["detail_target"] = {
                "type": "indicator",
                "name": str(chosen["Indicador"]),
                "period": None,
            }
            st.rerun()

    st.divider()
    st.subheader(f"Gráficas individuales de líneas (Meta vs Real) — {selected_dept}")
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
            criterio_txt = "↑ Directo" if row_info["Tipo_Indicador"] == "Directo" else "↓ Indirecto"

            with cols[col_offset]:
                with st.container(border=True):
                    h_left, h_right = st.columns([3.2, 1.2])
                    with h_left:
                        st.markdown(
                            f"""
                            <div class="ind-mini-header">
                                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                                    <strong style="color:#0F2D63; font-size:0.98rem;">{ind_name}</strong>
                                    <span class="ind-badge {badge_cls}">{estado_str}</span>
                                </div>
                                <div style="color:#475569; font-size:0.8rem; margin-top:4px;">
                                    UM: <b>{unit}</b> · Criterio: <b>{criterio_txt}</b> ·
                                    Cumplimiento: <b>{pct_str}</b>
                                </div>
                                <div style="color:#0F172A; font-size:0.82rem; margin-top:4px;">
                                    Meta: <b>{format_value(row_info['Ultimo_Meta'], unit)}</b> |
                                    Real: <b>{format_value(row_info['Ultimo_Real'], unit)}</b>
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
                        height=265,
                    )
                    st.plotly_chart(
                        fig_mini,
                        width="stretch",
                        key=f"dept_mini_chart_{row_info['Departamento_Cod']}_{idx + col_offset}",
                    )

    render_polar_footer(f"{slide_num} · {selected_dept}")
