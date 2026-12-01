"""Sección E: Alertas y seguimiento de incumplimientos y datos pendientes."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.metrics import compute_kpis
from src.rules import (
    STATUS_FUERA,
    STATUS_PENDIENTE,
    SUBSTATUS_SIN_DATOS,
    SUBSTATUS_SIN_META,
    SUBSTATUS_SIN_REAL,
    format_diff,
    format_value,
)
from ui.components import format_records_for_display, render_kpi_card, render_section_header


def render_alerts(df: pd.DataFrame) -> None:
    render_section_header(
        "Alertas y seguimiento",
        "Identificación de incumplimientos de meta y registros incompletos para seguimiento operativo.",
    )

    if df.empty:
        st.warning("No hay registros disponibles con los filtros actuales.")
        return

    kpis = compute_kpis(df)
    sin_meta_total = kpis["sin_meta"] + kpis["sin_datos"]

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Fuera de meta", f"{kpis['fuera_de_meta']:,}", f"Alerta: {kpis['alerta']} | Crítico: {kpis['critico']}", variant="fuera")
    with c2:
        render_kpi_card("Pendientes de dato", f"{kpis['pendientes']:,}", "No evaluables", variant="pendiente")
    with c3:
        render_kpi_card("Sin meta definida", f"{sin_meta_total:,}", f"Solo Real sin Meta: {kpis['sin_meta']}", variant="pendiente")
    with c4:
        render_kpi_card("Sin resultado real", f"{kpis['sin_real'] + kpis['sin_datos']:,}", f"Con Meta sin Real: {kpis['sin_real']}", variant="pendiente")

    st.markdown("<br>", unsafe_allow_html=True)

    category = st.radio(
        "Tipo de seguimiento",
        options=[
            "Fuera de meta",
            "Pendientes de dato (todos)",
            "Sin meta definida",
            "Sin resultado real",
        ],
        horizontal=True,
        key="alerts_category",
    )

    if category == "Fuera de meta":
        sub = df[df["estado"] == STATUS_FUERA]
    elif category == "Pendientes de dato (todos)":
        sub = df[df["estado"] == STATUS_PENDIENTE]
    elif category == "Sin meta definida":
        sub = df[df["subestado"].isin([SUBSTATUS_SIN_META, SUBSTATUS_SIN_DATOS])]
    else:
        sub = df[df["subestado"].isin([SUBSTATUS_SIN_REAL, SUBSTATUS_SIN_DATOS])]

    st.caption(f"Mostrando **{len(sub):,}** registros en la categoría **{category}**. Selecciona una fila para consultar su detalle completo.")

    if sub.empty:
        st.success("No existen registros en esta categoría con los filtros actuales.")
        return

    display_df = format_records_for_display(sub)
    selection = st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="alerts_table",
    )

    selected_rows = selection.get("selection", {}).get("rows", []) if isinstance(selection, dict) else []
    if selected_rows:
        row_idx = selected_rows[0]
        rec = sub.iloc[row_idx]
        unit = str(rec["Unidad"])
        with st.container(border=True):
            st.markdown(f"### Detalle del registro seleccionado: `{rec['Indicador']}`")
            d1, d2, d3 = st.columns(3)
            with d1:
                st.write(f"**Departamento:** {rec['Departamento']} ({rec['Departamento_Cod']})")
                st.write(f"**Indicador:** {rec['Indicador']}")
                st.write(f"**Tipo / GDD:** {rec['Tipo_Indicador']} / GDD: {rec['GDD']}")
            with d2:
                f_ini = rec["Fecha_Inicio"].strftime("%Y-%m-%d") if pd.notna(rec["Fecha_Inicio"]) else "—"
                f_fin = rec["Fecha_Fin"].strftime("%Y-%m-%d") if pd.notna(rec["Fecha_Fin"]) else "—"
                st.write(f"**Rango de fechas:** {f_ini} al {f_fin}")
                st.write(f"**Mes / Período:** {rec['Mes']} — {rec['Semana_Etiqueta']} ({rec['Periodicidad']})")
                st.write(f"**Año Fiscal:** {rec['Anio_Fiscal']}")
            with d3:
                st.write(f"**Meta:** {format_value(rec['Meta'], unit)}")
                st.write(f"**Real:** {format_value(rec['Real'], unit)}")
                st.write(f"**Diferencia:** {format_diff(rec['diferencia'], unit)}")
                st.write(f"**Estado:** {rec['estado']} ({rec['subestado']})")
