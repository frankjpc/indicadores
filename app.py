"""Aplicación principal: Tablero Ejecutivo de Gestión Operativa (TV 16:9 y PC)."""

from __future__ import annotations

import datetime
import os
import pandas as pd
import streamlit as st

from src.data_loader import (
    DEFAULT_EXCEL_PATH,
    get_ordered_months,
    get_ordered_periods,
    load_processed_data,
)
from src.rules import STATUS_CUMPLE, STATUS_FUERA, STATUS_PENDIENTE, EvalMode
from ui.alerts import render_alerts
from ui.components import inject_corporate_css, to_csv_bytes
from ui.departments import render_departments
from ui.detail_view import render_detail_view
from ui.explorer import render_explorer
from ui.indicators import render_indicators
from ui.overview import render_overview
from ui.share import render_share_and_email
from ui.trends import render_trends

st.set_page_config(
    page_title="Tablero de Gestión Operativa",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)


@st.cache_data(show_spinner=False)
def _load_cached_default(mode: EvalMode) -> pd.DataFrame:
    return load_processed_data(DEFAULT_EXCEL_PATH, mode=mode)


def _load_uploaded(uploaded_bytes: bytes, mode: EvalMode) -> pd.DataFrame:
    import io

    return load_processed_data(io.BytesIO(uploaded_bytes), mode=mode)


def _clear_detail() -> None:
    st.session_state["detail_target"] = None


def _reset_filters(min_date: datetime.date, max_date: datetime.date) -> None:
    st.session_state["flt_anio"] = "Todos"
    st.session_state["flt_dept"] = "Todos"
    st.session_state["flt_inds"] = []
    st.session_state["flt_dates"] = (min_date, max_date)
    st.session_state["flt_meses"] = []
    st.session_state["flt_semanas"] = []
    st.session_state["flt_estados"] = []
    st.session_state["detail_target"] = None


def main() -> None:
    if "detail_target" not in st.session_state:
        st.session_state["detail_target"] = None
    if "pending_nav" in st.session_state:
        st.session_state["nav_section"] = st.session_state.pop("pending_nav")
    if "pending_dept" in st.session_state:
        st.session_state["flt_dept"] = st.session_state.pop("pending_dept")
        st.session_state["flt_inds"] = []

    st.sidebar.title("Gestión Operativa")
    st.sidebar.caption("Tablero Ejecutivo (TV 16:9 y PC)")

    # Navegación principal
    section = st.sidebar.radio(
        "Navegación",
        options=[
            "Tablero Ejecutivo (TV)",
            "Desempeño por departamento",
            "Seguimiento de indicadores",
            "Evolución semanal y mensual",
            "Alertas y seguimiento",
            "Explorador de datos",
            "Exportar PDF y Correo",
        ],
        key="nav_section",
        on_change=_clear_detail,
    )

    tv_mode = st.sidebar.toggle("Modo pantalla TV (16:9 compacto)", value=True, key="tv_mode_toggle")
    st.sidebar.divider()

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
            last_updated_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
        else:
            df = _load_cached_default(mode=eval_mode)
            source_label = f"Fuente base: {DEFAULT_EXCEL_PATH.name}"
            mtime = os.path.getmtime(DEFAULT_EXCEL_PATH)
            last_updated_str = datetime.datetime.fromtimestamp(mtime).strftime("%d/%m/%Y %H:%M")
    except Exception as exc:
        st.error(f"No se pudo leer el archivo Excel: {exc}")
        st.stop()

    st.sidebar.caption(source_label)
    st.sidebar.divider()

    # ─── 7 Filtros globales coherentes ────────────────────────────────────────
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

    ind_pool = df if sel_dept == "Todos" else df[df["Departamento"] == sel_dept]
    ind_options = sorted(ind_pool["Indicador"].dropna().unique().tolist())
    sel_inds = st.sidebar.multiselect("Indicador(es)", options=ind_options, key="flt_inds")

    sel_dates = st.sidebar.date_input(
        "Fecha inicial y final",
        min_value=min_date,
        max_value=max_date,
        key="flt_dates",
    )

    mes_options = get_ordered_months(df)
    sel_meses = st.sidebar.multiselect("Mes (orden fiscal)", options=mes_options, key="flt_meses")

    sem_options = get_ordered_periods(df)
    sel_semanas = st.sidebar.multiselect("Semana / Período", options=sem_options, key="flt_semanas")

    estado_options = [STATUS_CUMPLE, STATUS_FUERA, STATUS_PENDIENTE]
    sel_estados = st.sidebar.multiselect("Estado", options=estado_options, key="flt_estados")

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
    if sel_estados:
        filtered = filtered[filtered["estado"].isin(sel_estados)]

    # Fondo visual dinámico según departamento activo (o detalle abierto)
    detail_target = st.session_state.get("detail_target")
    bg_dept = (
        detail_target["name"]
        if isinstance(detail_target, dict) and detail_target.get("type") == "department"
        else sel_dept
    )
    inject_corporate_css(active_department=bg_dept, tv_mode=tv_mode)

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

    # Resumen de periodo y filtros para PDF y correo
    if not filtered.empty:
        period_label = f"{filtered['Fecha_Inicio'].min().strftime('%d/%m/%Y')} al {filtered['Fecha_Fin'].max().strftime('%d/%m/%Y')}"
    else:
        period_label = "Sin registros"
    filter_parts = [f"Depto: {sel_dept}", f"Año: {sel_anio}"]
    if sel_meses:
        filter_parts.append(f"Meses: {', '.join(sel_meses)}")
    if sel_semanas:
        filter_parts.append(f"Semanas: {', '.join(sel_semanas)}")
    if sel_estados:
        filter_parts.append(f"Estados: {', '.join(sel_estados)}")
    filter_summary = " | ".join(filter_parts)

    # ─── Si hay una vista de detalle activa por clic, mostrarla prioritariamente ─
    if isinstance(detail_target, dict):
        render_detail_view(filtered, detail_target)
        return

    # ─── Renderizado de la sección activa ─────────────────────────────────────
    if section == "Tablero Ejecutivo (TV)":
        render_overview(
            filtered,
            eval_mode=eval_mode,
            last_updated_str=last_updated_str,
            selected_dept=sel_dept,
        )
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
    elif section == "Exportar PDF y Correo":
        render_share_and_email(
            filtered,
            period_label=period_label,
            filter_summary=filter_summary,
            eval_mode_label=eval_label,
        )


if __name__ == "__main__":
    main()
