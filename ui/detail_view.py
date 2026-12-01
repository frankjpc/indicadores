"""Vista dedicada de detalle por indicador o departamento con regreso al tablero."""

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
    format_records_for_display,
    render_kpi_card,
    render_kpi_row,
    render_section_header,
    to_csv_bytes,
    to_excel_bytes,
)


def render_detail_view(df: pd.DataFrame, target: dict) -> None:
    """Renderiza el detalle completo de un indicador o departamento pulsado."""
    top_left, top_right = st.columns([1.2, 4.8])
    with top_left:
        if st.button("← Regresar al tablero ejecutivo", key="btn_back_from_detail", width="stretch"):
            st.session_state["detail_target"] = None
            st.rerun()

    target_type = target.get("type")
    name = target.get("name")
    period = target.get("period")

    if target_type == "department":
        _render_department_detail(df, str(name))
    else:
        _render_indicator_detail(df, str(name), period=period)


def _render_indicator_detail(df: pd.DataFrame, indicator_name: str, period: str | None = None) -> None:
    series = get_indicator_series(df, indicator_name)
    if series.empty:
        render_section_header(f"Detalle de indicador: {indicator_name}", "Sin registros en el filtro actual.")
        st.warning("No hay registros disponibles para este indicador con los filtros aplicados.")
        return

    dept = str(series["Departamento"].iloc[0])
    unit = str(series["Unidad"].iloc[0])
    tipo = str(series["Tipo_Indicador"].iloc[0])
    periodicidad = str(series["Periodicidad"].iloc[0])
    kpis = compute_kpis(series)

    render_section_header(
        f"Detalle del indicador: {indicator_name}",
        f"Departamento: {dept} · Unidad: {unit} · Tipo: {tipo} · Periodicidad: {periodicidad}",
    )

    # Seleccionar registro destacado (el punto pulsado o el último evaluable)
    ref_row = None
    if period:
        match = series[series["Semana_Etiqueta"] == period]
        if not match.empty:
            ref_row = match.iloc[0]
    if ref_row is None:
        eval_rows = series[series["evaluable"] == True]  # noqa: E712
        ref_row = eval_rows.iloc[-1] if not eval_rows.empty else series.iloc[-1]

    ref_period = str(ref_row["Semana_Etiqueta"])
    meta_val = ref_row["Meta"] if pd.notna(ref_row["Meta"]) else None
    real_val = ref_row["Real"] if pd.notna(ref_row["Real"]) else None
    diff_val = ref_row["diferencia"] if pd.notna(ref_row["diferencia"]) else None
    estado_val = str(ref_row["estado"])
    subestado_val = str(ref_row["subestado"])

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Meta (Ref.)", format_value(meta_val, unit), f"Período: {ref_period}")
    with c2:
        render_kpi_card("Resultado Real", format_value(real_val, unit), f"Evaluables: {kpis['evaluables']} / {kpis['total_registros']}", variant="info")
    with c3:
        render_kpi_card("Diferencia (Real - Meta)", format_diff(diff_val, unit), "Solo cuando ambos existen")
    with c4:
        var = "cumple" if estado_val == STATUS_CUMPLE else ("fuera" if estado_val == STATUS_FUERA else "pendiente")
        render_kpi_card("Estado", estado_val, subestado_val, variant=var)
    with c5:
        tasa = f"{kpis['tasa_cumplimiento_pct']:.1f}%" if kpis["tasa_cumplimiento_pct"] is not None else "Sin evaluables"
        render_kpi_card("% Cumplimiento histórico", tasa, f"{kpis['cumplen']} / {kpis['evaluables']} evaluables")

    st.markdown("<br>", unsafe_allow_html=True)

    c_opt1, c_opt2 = st.columns([1.2, 2.5])
    with c_opt1:
        gran = st.radio("Escala de evolución", ["Semanal", "Mensual"], horizontal=True, key="detail_ind_gran")
    with c_opt2:
        show_all = st.checkbox("Mostrar también semanas pendientes (sin Real)", value=True, key="detail_ind_all")

    fig = chart_indicator_lines_meta_vs_real(
        series,
        indicador=indicator_name,
        unit=unit,
        granularity=gran,
        show_all_periods=show_all,
        height=390,
    )
    st.plotly_chart(fig, width="stretch", key="detail_ind_line_chart")

    st.subheader(f"Registros que componen el resultado ({len(series)})")
    st.dataframe(format_records_for_display(series), width="stretch", hide_index=True, height=340)

    d1, d2, _ = st.columns([1, 1, 3])
    with d1:
        st.download_button(
            "Descargar CSV",
            data=to_csv_bytes(series),
            file_name=f"detalle_{indicator_name[:25].replace(' ', '_')}.csv",
            mime="text/csv",
            width="stretch",
        )
    with d2:
        st.download_button(
            "Descargar Excel (.xlsx)",
            data=to_excel_bytes(series),
            file_name=f"detalle_{indicator_name[:25].replace(' ', '_')}.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            width="stretch",
        )


def _render_department_detail(df: pd.DataFrame, dept_name: str) -> None:
    dept_df = df[df["Departamento"] == dept_name]
    render_section_header(
        f"Detalle del departamento: {dept_name}",
        "KPIs consolidados del área, tendencia de estados e indicadores individuales clickeables.",
    )

    if dept_df.empty:
        st.warning("No hay registros para este departamento con los filtros actuales.")
        return

    kpis = compute_kpis(dept_df)
    render_kpi_row(kpis)
    st.markdown("<br>", unsafe_allow_html=True)

    ind_df = compute_indicator_summary(dept_df)

    g1, g2 = st.columns(2)
    with g1:
        st.plotly_chart(
            chart_status_evolution_lines(dept_df, granularity="Semanal", height=340),
            width="stretch",
            key="detail_dept_status_lines",
        )
    with g2:
        st.plotly_chart(
            chart_department_indicators_pct(ind_df, dept_name),
            width="stretch",
            key="detail_dept_ind_pct",
        )

    st.subheader(f"Indicadores de {dept_name} — Pulsa un indicador para abrir su detalle")
    cols_header = st.columns([2.4, 0.8, 1.0, 1.1, 1.1, 1.0, 1.2])
    headers = ["Indicador", "Unidad", "Evaluables", "% Cumpl.", "Últ. Meta", "Últ. Real", "Acción"]
    for c, h in zip(cols_header, headers):
        c.markdown(f"**{h}**")

    for idx, row in ind_df.iterrows():
        c1, c2, c3, c4, c5, c6, c7 = st.columns([2.4, 0.8, 1.0, 1.1, 1.1, 1.0, 1.2])
        unit = str(row["Unidad"])
        c1.write(row["Indicador"])
        c2.write(unit)
        c3.write(f"{row['Evaluables']} / {row['Total_Registros']}")
        c4.write(f"{row['Tasa_Cumplimiento_Pct']:.1f}%" if pd.notna(row["Tasa_Cumplimiento_Pct"]) else "Sin datos")
        c5.write(format_value(row["Ultimo_Meta"], unit))
        c6.write(format_value(row["Ultimo_Real"], unit))
        if c7.button("Ver detalle →", key=f"dept_open_ind_{idx}", width="stretch"):
            st.session_state["detail_target"] = {"type": "indicator", "name": row["Indicador"], "period": None}
            st.rerun()
