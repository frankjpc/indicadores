"""Aplicación principal: Dashboard Interactivo de Gestión Operativa."""

from __future__ import annotations

import datetime
import pandas as pd
import streamlit as st

from src.data_loader import (
    DEFAULT_EXCEL_PATH,
    get_ordered_months,
    get_ordered_periods,
    load_processed_data,
)
from src.rules import EvalMode
from ui.alerts import render_alerts
from ui.components import inject_corporate_css, to_csv_bytes
from ui.departments import render_departments
from ui.explorer import render_explorer
from ui.indicators import render_indicators
from ui.overview import render_overview
from ui.trends import render_trends

st.set_page_config(
    page_title="Gestión Operativa | Dashboard de Indicadores",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_corporate_css()


@st.cache_data(show_spinner=False)
def _load_cached_default(mode: EvalMode) -> pd.DataFrame:
    return load_processed_data(DEFAULT_EXCEL_PATH, mode=mode)


def _load_uploaded(uploaded_bytes: bytes, mode: EvalMode) -> pd.DataFrame:
    import io

    return load_processed_data(io.BytesIO(uploaded_bytes), mode=mode)


def _reset_filters(min_date: datetime.date, max_date: datetime.date) -> None:
    st.session_state["flt_anio"] = "Todos"
    st.session_state["flt_dept"] = "Todos"
    st.session_state["flt_inds"] = []
    st.session_state["flt_dates"] = (min_date, max_date)
    st.session_state["flt_meses"] = []
    st.session_state["flt_semanas"] = []


def main() -> None:
    st.sidebar.title("Gestión Operativa")
    st.sidebar.caption("Tablero de Indicadores de Desempeño")

    # Navegación principal
    section = st.sidebar.radio(
        "Navegación",
        options=[
            "Resumen ejecutivo",
            "Desempeño por departamento",
            "Seguimiento de indicadores",
            "Evolución semanal y mensual",
            "Alertas y seguimiento",
            "Explorador de datos",
        ],
        key="nav_section",
    )

    st.sidebar.divider()

    # Selector de fuente de Excel (opcional)
    uploaded = st.sidebar.file_uploader(
        "Cargar otro Excel (.xlsx)",
        type=["xlsx"],
        help="Opcional: carga un archivo actualizado con la misma estructura de BD_Looker_Studio.",
    )

    eval_label = st.sidebar.radio(
        "Regla de clasificación",
        options=[
            "Corporativo (Directo / Indirecto)",
            "Regla inicial (Real >= Meta)",
        ],
        index=0,
        help=(
            "Corporativo respeta Tipo_Indicador del Excel (Directo: Real >= Meta; Indirecto: Real <= Meta). "
            "Regla inicial aplica Real >= Meta para todos."
        ),
        key="eval_mode_radio",
    )
    eval_mode: EvalMode = "corporativo" if eval_label.startswith("Corporativo") else "simple"

    try:
        if uploaded is not None:
            df = _load_uploaded(uploaded.getvalue(), mode=eval_mode)
            source_label = f"Archivo cargado: {uploaded.name}"
        else:
            df = _load_cached_default(mode=eval_mode)
            source_label = f"Fuente base: {DEFAULT_EXCEL_PATH.name}"
    except Exception as exc:
        st.error(f"No se pudo leer el archivo Excel: {exc}")
        st.stop()

    st.sidebar.caption(source_label)
    st.sidebar.divider()

    # ─── Filtros globales coherentes ──────────────────────────────────────────
    st.sidebar.subheader("Filtros globales")

    min_date = df["Fecha_Inicio"].min().date()
    max_date = df["Fecha_Inicio"].max().date()

    if "flt_dates" not in st.session_state:
        st.session_state["flt_dates"] = (min_date, max_date)

    st.sidebar.button(
        "Limpiar filtros",
        on_click=_reset_filters,
        args=(min_date, max_date),
        width="stretch",
    )

    anios = ["Todos"] + sorted(df["Anio_Fiscal"].dropna().unique().tolist())
    sel_anio = st.sidebar.selectbox("Año fiscal", options=anios, key="flt_anio")

    depts = ["Todos"] + sorted(df["Departamento"].dropna().unique().tolist())
    sel_dept = st.sidebar.selectbox("Departamento", options=depts, key="flt_dept")

    # Limitar opciones de indicador al departamento si está seleccionado
    ind_pool = df if sel_dept == "Todos" else df[df["Departamento"] == sel_dept]
    ind_options = sorted(ind_pool["Indicador"].dropna().unique().tolist())
    sel_inds = st.sidebar.multiselect("Indicador(es)", options=ind_options, key="flt_inds")

    sel_dates = st.sidebar.date_input(
        "Rango de fechas (Inicio)",
        min_value=min_date,
        max_value=max_date,
        key="flt_dates",
    )

    mes_options = get_ordered_months(df)
    sel_meses = st.sidebar.multiselect("Mes (orden fiscal)", options=mes_options, key="flt_meses")

    sem_options = get_ordered_periods(df)
    sel_semanas = st.sidebar.multiselect("Semana / Período", options=sem_options, key="flt_semanas")

    # Aplicar filtros de forma coherente
    filtered = df.copy()
    if sel_anio != "Todos":
        filtered = filtered[filtered["Anio_Fiscal"] == sel_anio]
    if sel_dept != "Todos":
        filtered = filtered[filtered["Departamento"] == sel_dept]
    if sel_inds:
        filtered = filtered[filtered["Indicador"].isin(sel_inds)]
    if isinstance(sel_dates, tuple) and len(sel_dates) == 2:
        d_start, d_end = sel_dates
        filtered = filtered[
            (filtered["Fecha_Inicio"].dt.date >= d_start)
            & (filtered["Fecha_Inicio"].dt.date <= d_end)
        ]
    elif not isinstance(sel_dates, tuple):
        filtered = filtered[filtered["Fecha_Inicio"].dt.date == sel_dates]
    if sel_meses:
        filtered = filtered[filtered["Mes"].isin(sel_meses)]
    if sel_semanas:
        filtered = filtered[filtered["Semana_Etiqueta"].isin(sel_semanas)]

    st.sidebar.divider()
    st.sidebar.caption(f"Registros filtrados: **{len(filtered):,} / {len(df):,}**")
    if not filtered.empty:
        st.sidebar.download_button(
            "Descargar vista filtrada (CSV)",
            data=to_csv_bytes(filtered),
            file_name="datos_filtrados.csv",
            mime="text/csv",
            width="stretch",
        )

    # ─── Renderizado de la sección activa ─────────────────────────────────────
    if section == "Resumen ejecutivo":
        render_overview(filtered, eval_mode=eval_mode)
    elif section == "Desempeño por departamento":
        render_departments(filtered)
    elif section == "Seguimiento de indicadores":
        render_indicators(filtered)
    elif section == "Evolución semanal y mensual":
        render_trends(filtered)
    elif section == "Alertas y seguimiento":
        render_alerts(filtered)
    elif section == "Explorador de datos":
        render_explorer(filtered)


if __name__ == "__main__":
    main()
