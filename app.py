"""Aplicación principal: Tablero Ejecutivo de Gestión Operativa (Multi-Ejercicio)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import streamlit as st

from src.excel_parser import ParsedWorkbook
from src.metrics import build_period_snapshot, get_available_weeks_for_month
from src.rules import (
    DEPT_DISPLAY_OPTIONS,
    FISCAL_MONTH_ORDER,
    dept_display_name,
    dept_option_label,
    parse_dept_filter,
)
from src.storage import (
    ensure_storage_initialized,
    list_ejercicios,
    load_exercise_workbook,
    save_uploaded_exercise,
)
from ui.backgrounds import inject_department_background
from ui.components import inject_corporate_css, render_polar_banner, render_polar_footer
from ui.departments import render_departments
from ui.indicators import render_indicators
from ui.overview import render_overview
from ui.share import render_share_view

st.set_page_config(
    page_title="Tablero de Gestión Operativa",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_OPTIONS = [
    "Tablero Ejecutivo",
    "Desempeño por Departamento",
    "Seguimiento de Indicadores",
]


@st.cache_data(show_spinner="Cargando libro de indicadores...")
def _load_cached_workbook(ejercicio: str, file_mtime: float) -> ParsedWorkbook:
    """Cachea el parseo del libro Excel invalidando automáticamente si cambia el archivo."""
    _ = file_mtime
    return load_exercise_workbook(ejercicio)


def _get_workbook_for_entry(entry: dict) -> ParsedWorkbook:
    fpath = Path(entry["file_path"])
    mtime = fpath.stat().st_mtime if fpath.exists() else 0.0
    return _load_cached_workbook(entry["ejercicio"], mtime)


def _apply_pending_navigation() -> None:
    """Aplica cambios diferidos de navegación/filtros antes de instanciar widgets."""
    if "pending_nav" in st.session_state:
        st.session_state["nav_view"] = st.session_state.pop("pending_nav")
    if "pending_dept_display" in st.session_state:
        st.session_state["flt_dept"] = st.session_state.pop("pending_dept_display")
    if "pending_indicator" in st.session_state:
        st.session_state["selected_indicator"] = st.session_state.pop("pending_indicator")
    if "pending_share_open" in st.session_state:
        st.session_state["show_share"] = st.session_state.pop("pending_share_open")


def main() -> None:
    ensure_storage_initialized()
    inject_corporate_css()
    _apply_pending_navigation()

    st.session_state.setdefault("nav_view", NAV_OPTIONS[0])
    st.session_state.setdefault("show_share", False)
    st.session_state.setdefault("selected_indicator", None)

    ejercicios_list = list_ejercicios()
    if not ejercicios_list:
        st.error(
            "No hay archivos de indicadores cargados. Sube un archivo `.xlsx` desde la barra lateral."
        )

    # --- BARRA LATERAL LIMPIA (Navegación 3 vistas + Exportar/Correo + Gestión de Ejercicios) ---
    with st.sidebar:
        st.markdown("### Gestión Operativa")
        st.caption("Tablero Ejecutivo Multi-Ejercicio")

        nav_view = st.radio(
            "Navegación",
            options=NAV_OPTIONS,
            key="nav_view",
            on_change=lambda: st.session_state.update({"show_share": False}),
        )

        st.divider()
        if st.button(
            "Exportar PDF / Correo",
            type="primary" if st.session_state.get("show_share") else "secondary",
            width="stretch",
            key="sidebar_share_btn",
        ):
            st.session_state["pending_share_open"] = not st.session_state.get("show_share", False)
            st.rerun()

        st.divider()
        with st.expander("Gestión de Ejercicios (.xlsx)", expanded=False):
            st.caption(
                "Sube una actualización semanal o un ejercicio anterior (ej. `2025 - 2026`) "
                "para activar la comparativa interanual sin sobrescribir otros ejercicios."
            )
            uploaded = st.file_uploader(
                "Cargar archivo Excel de Indicadores",
                type=["xlsx"],
                key="sidebar_xlsx_uploader",
            )
            if uploaded is not None:
                file_sig = f"{uploaded.name}:{uploaded.size}"
                if st.session_state.get("last_uploaded_sig") != file_sig:
                    try:
                        entry, _ = save_uploaded_exercise(uploaded.getvalue(), uploaded.name)
                        st.session_state["last_uploaded_sig"] = file_sig
                        st.session_state["flt_ejercicio"] = entry["ejercicio"]
                        st.cache_data.clear()
                        st.success(f"Ejercicio '{entry['ejercicio']}' guardado ({entry['indicadores_count']} indicadores).")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"No se pudo procesar el archivo Excel: {exc}")

            if ejercicios_list:
                st.markdown("**Ejercicios almacenados:**")
                for ej in ejercicios_list:
                    st.caption(
                        f"• **{ej['ejercicio']}** ({ej['indicadores_count']} ind. · act. {ej['updated_at']})"
                    )

    if not ejercicios_list:
        return

    # --- BARRA SUPERIOR DE 4 FILTROS DESPLEGABLES SINCRONIZADOS (SIN RANGO DE FECHAS) ---
    ej_names = [e["ejercicio"] for e in ejercicios_list]
    if st.session_state.get("flt_ejercicio") not in ej_names:
        st.session_state["flt_ejercicio"] = ej_names[0]

    # Pre-cargar libro del ejercicio activo para poblar Mes y Semana dinámicamente
    active_entry = next(e for e in ejercicios_list if e["ejercicio"] == st.session_state["flt_ejercicio"])
    wb = _get_workbook_for_entry(active_entry)

    # Identificar ejercicio anterior disponible para comparativa interanual
    prev_wb: Optional[ParsedWorkbook] = None
    other_entries = [e for e in ejercicios_list if e["ejercicio"] != wb.ejercicio]
    if other_entries:
        prev_wb = _get_workbook_for_entry(other_entries[0])

    # Construir opciones de Mes en orden fiscal (Oct -> Sep)
    available_months = [
        m for m in FISCAL_MONTH_ORDER
        if wb.calendar_df.empty or m in set(wb.calendar_df["Mes"].tolist())
    ]
    mes_options = ["Todos"] + available_months
    if "flt_mes" not in st.session_state or st.session_state["flt_mes"] not in mes_options:
        st.session_state["flt_mes"] = wb.tablero_mes_ref if wb.tablero_mes_ref in mes_options else "Todos"

    # Contenedor reservado arriba para el banner corporativo (se rellena con los filtros ya aplicados)
    banner_slot = st.container()

    # Layout de 4 filtros superiores debajo del banner (en el lugar de las tarjetas KPI)
    with st.container(border=True):
        f1, f2, f3, f4 = st.columns([1.05, 1.0, 1.35, 1.5], gap="small")
        with f1:
            selected_ej = st.selectbox(
                "Ejercicio (Año Fiscal)",
                options=ej_names,
                key="flt_ejercicio",
            )
            if selected_ej != wb.ejercicio:
                st.rerun()

        with f2:
            selected_mes = st.selectbox(
                "Mes",
                options=mes_options,
                key="flt_mes",
            )

        # Semanas filtradas dinámicamente por el Mes seleccionado (en orden cronológico fiscal)
        weeks_df = get_available_weeks_for_month(wb, None if selected_mes == "Todos" else selected_mes)
        sem_label_to_num: dict[str, Optional[int]] = {"Todas": None}
        for _, wrow in weeks_df.iterrows():
            sem_label_to_num[str(wrow["Semana_Label"])] = int(wrow["Semana"])
        sem_options = list(sem_label_to_num.keys())

        if "flt_semana" not in st.session_state or st.session_state["flt_semana"] not in sem_options:
            # Si la semana de referencia de Tablero está en el mes actual, seleccionarla por defecto
            default_sem_lbl = "Todas"
            if wb.tablero_sem_ref is not None:
                for lbl, num in sem_label_to_num.items():
                    if num == wb.tablero_sem_ref:
                        default_sem_lbl = lbl
                        break
            st.session_state["flt_semana"] = default_sem_lbl

        with f3:
            selected_sem_label = st.selectbox(
                "Semana",
                options=sem_options,
                key="flt_semana",
            )
        selected_sem = sem_label_to_num.get(selected_sem_label)

        if "flt_dept" not in st.session_state or st.session_state["flt_dept"] not in DEPT_DISPLAY_OPTIONS:
            st.session_state["flt_dept"] = "Todos"
        with f4:
            selected_dept_display = st.selectbox(
                "Departamento",
                options=DEPT_DISPLAY_OPTIONS,
                key="flt_dept",
            )
    dept_code = parse_dept_filter(selected_dept_display)
    dept_label = dept_display_name(dept_code) if dept_code else "Todos los Departamentos"

    # Fondo sutil corporativo por departamento
    try:
        inject_department_background(dept_code or "Todos")
    except Exception:
        pass

    # Etiqueta legible del período activo
    if selected_sem is not None:
        periodo_label = selected_sem_label
    elif selected_mes != "Todos":
        periodo_label = f"Mes: {selected_mes}"
    else:
        periodo_label = "Acumulado Anual"

    # Callbacks de drill-down
    def _drill_department(code: str) -> None:
        st.session_state["pending_dept_display"] = dept_option_label(code)
        st.session_state["pending_nav"] = "Desempeño por Departamento"
        st.session_state["pending_share_open"] = False
        st.rerun()

    def _drill_indicator(ind_name: str) -> None:
        st.session_state["pending_indicator"] = ind_name
        st.session_state["pending_nav"] = "Seguimiento de Indicadores"
        st.session_state["pending_share_open"] = False
        st.rerun()

    # Si el usuario abrió Exportar PDF / Correo
    if st.session_state.get("show_share", False):
        with banner_slot:
            render_polar_banner(
                title="Centro de Reportes y Distribución por Correo",
                subtitle="Generación de PDF ejecutivo, resumen gráfico PNG y envío directo por SMTP",
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
            )
        render_share_view(
            wb=wb,
            mes_selected=selected_mes,
            sem_selected=selected_sem,
            default_dept_display=selected_dept_display,
            on_close=lambda: (
                st.session_state.update({"pending_share_open": False}),
                st.rerun(),
            ),
        )
        render_polar_footer(wb.source_name, wb.ejercicio)
        return

    # Snapshot sincronizado con los 4 filtros superiores
    snapshot_df = build_period_snapshot(
        wb,
        mes=None if selected_mes == "Todos" else selected_mes,
        semana=selected_sem,
        dept_code=dept_code,
    )

    if nav_view == "Tablero Ejecutivo":
        with banner_slot:
            render_polar_banner(
                title="Tablero Ejecutivo de Gestión Operativa",
                subtitle="Visión consolidada de cumplimiento, alertas prioritarias y evolución semanal",
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
            )
        render_overview(
            wb=wb,
            snapshot_df=snapshot_df,
            mes_selected=selected_mes,
            sem_selected=selected_sem,
            dept_code=dept_code,
            on_drill_department=_drill_department,
            on_drill_indicator=_drill_indicator,
            prev_wb=prev_wb,
        )
    elif nav_view == "Desempeño por Departamento":
        with banner_slot:
            render_polar_banner(
                title=f"Desempeño por Departamento — {dept_label}",
                subtitle="Indicadores, evolución semanal y matriz de seguimiento integrados en una sola vista",
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
            )
        render_departments(
            wb=wb,
            snapshot_df=snapshot_df,
            mes_selected=selected_mes,
            sem_selected=selected_sem,
            dept_code=dept_code,
            on_drill_indicator=_drill_indicator,
            prev_wb=prev_wb,
        )
    else:
        with banner_slot:
            render_polar_banner(
                title="Seguimiento Individual de Indicadores",
                subtitle="Ficha técnica, evolución Meta vs Real, desgloses complementarios e histórico",
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
            )
        render_indicators(
            wb=wb,
            snapshot_df=snapshot_df,
            mes_selected=selected_mes,
            sem_selected=selected_sem,
            selected_indicator=st.session_state.get("selected_indicator"),
            prev_wb=prev_wb,
        )

    render_polar_footer(wb.source_name, wb.ejercicio)


if __name__ == "__main__":
    main()
