"""Sección C: Seguimiento individual de indicadores."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.charts import chart_indicator_meta_vs_real
from src.metrics import compute_kpis, get_indicator_series
from src.rules import format_diff, format_value
from ui.components import format_records_for_display, render_kpi_card, render_section_header


def render_indicators(df: pd.DataFrame) -> None:
    render_section_header(
        "Seguimiento de indicadores",
        "Consulta individual de Meta, Real, estado y brecha por indicador respetando su unidad de medición.",
    )

    if df.empty:
        st.warning("No hay datos disponibles con los filtros actuales.")
        return

    indicators = sorted(df["Indicador"].dropna().unique().tolist())
    selected_ind = st.selectbox("Selecciona un indicador", options=indicators, key="ind_detail_select")

    series = get_indicator_series(df, selected_ind)
    if series.empty:
        st.info("Sin registros para el indicador seleccionado.")
        return

    dept = str(series["Departamento"].iloc[0])
    unit = str(series["Unidad"].iloc[0])
    tipo = str(series["Tipo_Indicador"].iloc[0])
    periodicidad = str(series["Periodicidad"].iloc[0])
    kpis = compute_kpis(series)

    eval_series = series[series["evaluable"] == True]  # noqa: E712
    ref_row = eval_series.iloc[-1] if not eval_series.empty else series.iloc[-1]

    meta_val = ref_row["Meta"] if pd.notna(ref_row["Meta"]) else None
    real_val = ref_row["Real"] if pd.notna(ref_row["Real"]) else None
    diff_val = ref_row["diferencia"] if pd.notna(ref_row["diferencia"]) else None
    estado_val = str(ref_row["estado"])
    subestado_val = str(ref_row["subestado"])
    periodo_ref = str(ref_row["Semana_Etiqueta"])

    st.caption(
        f"**Departamento:** {dept} | **Unidad:** {unit} | **Tipo:** {tipo} | **Periodicidad:** {periodicidad} | **Última referencia:** {periodo_ref}"
    )

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("Meta (Última ref.)", format_value(meta_val, unit), f"Período: {periodo_ref}")
    with c2:
        render_kpi_card("Resultado Real", format_value(real_val, unit), f"Evaluables: {kpis['evaluables']} de {kpis['total_registros']}", variant="info")
    with c3:
        render_kpi_card("Diferencia (Real - Meta)", format_diff(diff_val, unit), "Válida solo con ambos datos")
    with c4:
        variant = "cumple" if estado_val == "Cumple" else ("fuera" if estado_val == "Fuera de meta" else "pendiente")
        render_kpi_card("Estado (Últ. ref.)", estado_val, subestado_val, variant=variant)
    with c5:
        tasa = f"{kpis['tasa_cumplimiento_pct']:.1f}%" if kpis["tasa_cumplimiento_pct"] is not None else "Sin evaluables"
        render_kpi_card("Cumplimiento histórico", tasa, f"{kpis['cumplen']} / {kpis['evaluables']} evaluables")

    if tipo == "Indirecto":
        st.info(
            f"**{selected_ind}** es un indicador de tipo **Indirecto** (su objetivo es mantener el resultado igual o por debajo de la Meta)."
        )

    show_all_periods = st.checkbox(
        "Mostrar todas las semanas del año fiscal (incluyendo períodos pendientes sin resultado Real)",
        value=False,
        key="ind_show_all_periods",
    )

    fig = chart_indicator_meta_vs_real(series, selected_ind, unit, show_all_periods=show_all_periods)
    event = st.plotly_chart(
        fig,
        width="stretch",
        on_select="rerun",
        selection_mode="points",
        key="ind_meta_real_chart",
    )

    selected_points = event.get("selection", {}).get("points", []) if isinstance(event, dict) else []
    if selected_points:
        periodo_clic = selected_points[0].get("x")
        if periodo_clic:
            st.subheader(f"Detalle del período seleccionado: {periodo_clic}")
            det = series[series["Semana_Etiqueta"] == periodo_clic]
            st.dataframe(format_records_for_display(det), width="stretch", hide_index=True)

    with st.expander("Ver historial completo del indicador", expanded=True):
        st.dataframe(format_records_for_display(series), width="stretch", hide_index=True)
