"""Aplicación principal: Tablero Ejecutivo de Gestión Operativa con RBAC (viewer / admin)."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import streamlit as st

from src.admin_panel import render_admin_panel
from src.auth import (
    current_user_name,
    init_auth_session,
    is_admin,
    logout_admin,
    render_admin_login_view,
)
from src.db import DB_PATH, get_dashboard_config, init_db
from src.excel_parser import ParsedWorkbook
from src.metrics import (
    apply_db_overrides,
    build_period_snapshot,
    compute_department_summary,
    compute_kpis,
    get_available_weeks_for_month,
)
from src.report_generator import build_executive_pdf, build_summary_png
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
)
from ui.backgrounds import inject_department_background
from ui.components import inject_corporate_css, render_polar_banner, render_polar_footer
from ui.departments import render_departments
from ui.indicators import render_indicators
from ui.overview import render_overview

st.set_page_config(
    page_title="Tablero de Indicadores",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

PUBLIC_NAV_OPTIONS = [
    "Tablero Resumen",
    "Desempeño por Coordinación",
    "Seguimiento de Indicadores",
]


@st.cache_data(ttl=120, show_spinner=False)
def _get_cached_dashboard_config() -> dict:
    """Cachea la configuración del dashboard en memoria para evitar viajes HTTP a Turso en cada clic."""
    return get_dashboard_config()


@st.cache_resource(show_spinner=False)
def _bootstrap_once() -> bool:
    """Inicializa almacenamiento local y tablas de base de datos una sola vez por proceso."""
    ensure_storage_initialized()
    init_db()
    return True


@st.cache_data(show_spinner="Cargando libro de indicadores...")
def _load_cached_workbook(ejercicio: str, file_mtime: float, db_mtime: float) -> ParsedWorkbook:
    """Cachea el parseo del Excel + aplicación de overrides de SQLite."""
    _ = (file_mtime, db_mtime)
    raw_wb = load_exercise_workbook(ejercicio)
    return apply_db_overrides(raw_wb, db_path=DB_PATH)


@st.cache_data(ttl=300, show_spinner=False)
def _get_cached_snapshot(
    ejercicio: str,
    mes_key: str,
    sem_key: Optional[int],
    dept_key: Optional[str],
    file_mtime: float,
    db_mtime: float,
):
    """Cachea el snapshot del corte activo para que cambiar de vista o interactuar sea instantáneo."""
    wb_local = _load_cached_workbook(ejercicio, file_mtime, db_mtime)
    return build_period_snapshot(
        wb_local,
        mes=None if mes_key == "Todos" else mes_key,
        semana=sem_key,
        dept_code=dept_key,
    )


@st.cache_data(ttl=300, show_spinner="Generando PDF...")
def _build_cached_public_pdf(
    ejercicio: str,
    mes_key: str,
    sem_key: Optional[int],
    dept_key: Optional[str],
    periodo_label: str,
    dept_label: str,
    file_mtime: float,
    db_mtime: float,
) -> bytes:
    """Genera el PDF público bajo demanda y lo cachea por corte para no frenar cada clic."""
    wb_local = _load_cached_workbook(ejercicio, file_mtime, db_mtime)
    snap_local = build_period_snapshot(
        wb_local,
        mes=None if mes_key == "Todos" else mes_key,
        semana=sem_key,
        dept_code=dept_key,
    )
    kpis_local = compute_kpis(snap_local, prefix="Eval")
    dept_local = compute_department_summary(snap_local, prefix="Eval")
    png_b = build_summary_png(
        snapshot_df=snap_local,
        dept_df=dept_local,
        kpis=kpis_local,
        ejercicio=wb_local.ejercicio,
        periodo_label=periodo_label,
        dept_label=dept_label,
    )
    return build_executive_pdf(
        snapshot_df=snap_local,
        dept_df=dept_local,
        kpis=kpis_local,
        ejercicio=wb_local.ejercicio,
        periodo_label=periodo_label,
        dept_label=dept_label,
        summary_png_bytes=png_b,
    )


def _get_workbook_for_entry(entry: dict) -> ParsedWorkbook:
    fpath = Path(entry["file_path"])
    f_mtime = fpath.stat().st_mtime if fpath.exists() else 0.0
    db_mtime = DB_PATH.stat().st_mtime if DB_PATH.exists() else 0.0
    return _load_cached_workbook(entry["ejercicio"], f_mtime, db_mtime)


def _apply_pending_navigation() -> None:
    """Aplica cambios diferidos de navegación/filtros antes de instanciar widgets."""
    if "pending_nav" in st.session_state:
        st.session_state["nav_view"] = st.session_state.pop("pending_nav")
    if "pending_dept_display" in st.session_state:
        st.session_state["flt_dept"] = st.session_state.pop("pending_dept_display")
    if "pending_indicator" in st.session_state:
        st.session_state["selected_indicator"] = st.session_state.pop("pending_indicator")


def main() -> None:
    _bootstrap_once()
    init_auth_session()
    inject_corporate_css()
    _apply_pending_navigation()

    dash_cfg = _get_cached_dashboard_config()
    admin_active = is_admin()
    nav_options = PUBLIC_NAV_OPTIONS + (["Panel Admin"] if admin_active else [])

    if st.session_state.get("nav_view") not in nav_options:
        st.session_state["nav_view"] = PUBLIC_NAV_OPTIONS[0]
    st.session_state.setdefault("selected_indicator", None)

    # Si el usuario solicitó iniciar sesión como Admin (?admin=1 o botón Acceso Admin)
    if st.session_state.get("show_admin_login", False) and not admin_active:
        render_polar_banner(
            title=dash_cfg["titulo_principal"],
            subtitle=dash_cfg["subtitulo"],
            ejercicio="",
            organizacion=dash_cfg["organizacion"],
            logo_base64=dash_cfg.get("logo_base64", ""),
            show_badge=False,
        )
        render_admin_login_view()
        return

    ejercicios_list = list_ejercicios()
    if not ejercicios_list:
        st.error("No hay archivos de indicadores cargados.")
        if not admin_active:
            if st.button("Acceso Admin"):
                st.session_state["show_admin_login"] = True
                st.rerun()
        return

    # Ordenar poniendo el ejercicio principal primero si está configurado
    principal_ej = dash_cfg.get("ejercicio_principal", "")
    ej_names = [e["ejercicio"] for e in ejercicios_list]
    if principal_ej and principal_ej in ej_names:
        ej_names = [principal_ej] + [e for e in ej_names if e != principal_ej]

    # Inicializar filtros por defecto respetando configuración del Admin
    if "flt_ejercicio" not in st.session_state or st.session_state["flt_ejercicio"] not in ej_names:
        if (
            dash_cfg.get("periodo_default_modo") == "manual"
            and dash_cfg.get("periodo_default_ejercicio") in ej_names
        ):
            st.session_state["flt_ejercicio"] = dash_cfg["periodo_default_ejercicio"]
        else:
            st.session_state["flt_ejercicio"] = ej_names[0]

    active_entry = next(e for e in ejercicios_list if e["ejercicio"] == st.session_state["flt_ejercicio"])
    wb = _get_workbook_for_entry(active_entry)

    prev_wb: Optional[ParsedWorkbook] = None
    other_entries = [e for e in ejercicios_list if e["ejercicio"] != wb.ejercicio]
    if other_entries:
        prev_wb = _get_workbook_for_entry(other_entries[0])

    # --- BARRA LATERAL CON RBAC ESTRICTO (3 bloques distribuidos verticalmente sin scroll) ---
    with st.sidebar:
        from ui.components import get_default_logo_data_uri

        # Bloque 1 (Arriba): Identidad + Navegación
        with st.container():
            sb_logo = dash_cfg.get("logo_base64", "") or get_default_logo_data_uri()
            sb_logo_html = (
                f'<img src="{sb_logo}" alt="Empresas Polar" '
                f'style="height:36px;width:36px;object-fit:cover;border-radius:7px;flex-shrink:0;box-shadow:0 2px 6px rgba(10,36,99,0.12);" />'
                if sb_logo
                else ""
            )
            st.html(
                f'<div style="padding:0 2px 10px 2px;border-bottom:1px solid #E2E8F0;margin-bottom:8px;">'
                f'<div style="display:flex;align-items:center;gap:9px;">'
                f"{sb_logo_html}"
                f'<div style="font-family:Plus Jakarta Sans,Inter,sans-serif;font-size:0.90rem;font-weight:800;color:#0A2463;line-height:1.2;">'
                f"{dash_cfg['organizacion']}</div>"
                f"</div>"
                f'<div style="font-size:0.74rem;color:#64748B;margin-top:5px;font-weight:500;">'
                f"Tablero de Indicadores (Multi-Ejercicios)</div>"
                f"</div>"
            )

            if admin_active:
                st.success(f"Modo Admin: **{current_user_name()}**")

            nav_view = st.radio(
                "Navegación",
                options=nav_options,
                key="nav_view",
            )

        # Bloque 2 (Centro): Descargas públicas del corte actual
        public_downloads_slot = st.container()

        # Bloque 3 (Pie anclado abajo): Acceso Admin / Cerrar sesión Admin
        with st.container():
            st.divider()
            if admin_active:
                if st.button("Cerrar sesión Admin", key="sidebar_logout_admin", width="stretch"):
                    logout_admin()
                    st.rerun()
            else:
                if st.button("Acceso Admin", key="sidebar_open_admin_login", width="stretch"):
                    st.session_state["show_admin_login"] = True
                    st.rerun()

    # --- BANNER SUPERIOR + 4 FILTROS SINCRONIZADOS DEBAJO DEL BANNER ---
    banner_slot = st.container()

    available_months = [
        m for m in FISCAL_MONTH_ORDER
        if wb.calendar_df.empty or m in set(wb.calendar_df["Mes"].tolist())
    ]
    mes_options = ["Todos"] + available_months
    if "flt_mes" not in st.session_state or st.session_state["flt_mes"] not in mes_options:
        if (
            dash_cfg.get("periodo_default_modo") == "manual"
            and dash_cfg.get("periodo_default_mes") in mes_options
        ):
            st.session_state["flt_mes"] = dash_cfg["periodo_default_mes"]
        else:
            st.session_state["flt_mes"] = wb.tablero_mes_ref if wb.tablero_mes_ref in mes_options else "Todos"

    is_admin_panel_view = nav_view == "Panel Admin" and admin_active

    if not is_admin_panel_view:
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

            weeks_df = get_available_weeks_for_month(wb, None if selected_mes == "Todos" else selected_mes)
            sem_label_to_num: dict[str, Optional[int]] = {"Todas": None}
            for _, wrow in weeks_df.iterrows():
                sem_label_to_num[str(wrow["Semana_Label"])] = int(wrow["Semana"])
            sem_options = list(sem_label_to_num.keys())

            if "flt_semana" not in st.session_state or st.session_state["flt_semana"] not in sem_options:
                default_sem_lbl = "Todas"
                if (
                    dash_cfg.get("periodo_default_modo") == "manual"
                    and dash_cfg.get("periodo_default_semana") in sem_options
                ):
                    default_sem_lbl = dash_cfg["periodo_default_semana"]
                elif wb.tablero_sem_ref is not None:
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
                st.session_state["flt_dept"] = "Todas"
            with f4:
                selected_dept_display = st.selectbox(
                    "Coordinación",
                    options=DEPT_DISPLAY_OPTIONS,
                    key="flt_dept",
                )
    else:
        selected_mes = st.session_state.get("flt_mes", "Todos")
        weeks_df = get_available_weeks_for_month(wb, None if selected_mes == "Todos" else selected_mes)
        sem_label_to_num = {"Todas": None}
        for _, wrow in weeks_df.iterrows():
            sem_label_to_num[str(wrow["Semana_Label"])] = int(wrow["Semana"])
        selected_sem_label = st.session_state.get("flt_semana", "Todas")
        if selected_sem_label not in sem_label_to_num:
            selected_sem_label = "Todas"
        selected_sem = sem_label_to_num.get(selected_sem_label)
        selected_dept_display = st.session_state.get("flt_dept", "Todas")
        if selected_dept_display not in DEPT_DISPLAY_OPTIONS:
            selected_dept_display = "Todas"

    dept_code = parse_dept_filter(selected_dept_display)
    dept_label = dept_display_name(dept_code) if dept_code else "Todas las Coordinaciones"

    try:
        inject_department_background(dept_code or "Todos")
    except Exception:
        pass

    if selected_sem is not None:
        periodo_label = selected_sem_label
    elif selected_mes != "Todos":
        periodo_label = f"Mes: {selected_mes}"
    else:
        periodo_label = "Acumulado Anual"

    fpath_act = Path(active_entry["file_path"])
    f_mt = fpath_act.stat().st_mtime if fpath_act.exists() else 0.0
    d_mt = DB_PATH.stat().st_mtime if DB_PATH.exists() else 0.0
    snapshot_df = _get_cached_snapshot(
        wb.ejercicio,
        selected_mes,
        selected_sem,
        dept_code,
        f_mt,
        d_mt,
    )

    # Descargas públicas habilitadas por el Admin (PDF / CSV) en barra lateral
    allow_pdf = bool(dash_cfg.get("permitir_pdf_publico", True))
    allow_csv = bool(dash_cfg.get("permitir_csv_publico", True))
    if (allow_pdf or allow_csv) and not snapshot_df.empty:
        with public_downloads_slot:
            st.divider()
            st.caption("Descargas del corte actual")
            slug_dept = dept_code or "General"
            slug_ej = wb.ejercicio.replace(" ", "")
            if allow_pdf:
                pdf_cut_key = f"{wb.ejercicio}|{selected_mes}|{selected_sem}|{dept_code}"
                if st.session_state.get("ready_pdf_cut") != pdf_cut_key:
                    if st.button("Preparar Resumen PDF", key="public_prep_pdf_btn", width="stretch"):
                        st.session_state["ready_pdf_cut"] = pdf_cut_key
                        st.rerun()
                else:
                    fpath_act = Path(active_entry["file_path"])
                    f_mt = fpath_act.stat().st_mtime if fpath_act.exists() else 0.0
                    d_mt = DB_PATH.stat().st_mtime if DB_PATH.exists() else 0.0
                    pdf_b = _build_cached_public_pdf(
                        wb.ejercicio,
                        selected_mes,
                        selected_sem,
                        dept_code,
                        periodo_label,
                        dept_label,
                        f_mt,
                        d_mt,
                    )
                    st.download_button(
                        "Descargar Resumen PDF",
                        data=pdf_b,
                        file_name=f"Reporte_Indicadores_{slug_dept}.pdf",
                        mime="application/pdf",
                        type="primary",
                        width="stretch",
                        key="public_dl_pdf_btn",
                    )
            if allow_csv:
                csv_cols = [
                    c for c in ["Indicador", "Area_Code", "Departamento", "UM", "Tipo", "Eval_Meta", "Eval_Real", "Eval_Cumplimiento_Pct", "Eval_Estado"]
                    if c in snapshot_df.columns
                ]
                csv_export = snapshot_df[csv_cols].rename(columns={"Departamento": "Coordinación"})
                st.download_button(
                    "Descargar Datos CSV",
                    data=csv_export.to_csv(index=False).encode("utf-8-sig"),
                    file_name=f"Indicadores_{slug_dept}_{slug_ej}.csv",
                    mime="text/csv",
                    width="stretch",
                    key="public_dl_csv_btn",
                )

    def _drill_department(code: str) -> None:
        st.session_state["pending_dept_display"] = dept_option_label(code)
        st.session_state["pending_nav"] = "Desempeño por Coordinación"
        st.rerun()

    def _drill_indicator(ind_name: str) -> None:
        st.session_state["pending_indicator"] = ind_name
        st.session_state["pending_nav"] = "Seguimiento de Indicadores"
        st.rerun()

    # --- RENDER DE LA VISTA ACTIVA ---
    if nav_view == "Panel Admin" and admin_active:
        with banner_slot:
            render_polar_banner(
                title="Panel de Administración",
                subtitle="Gestión de indicadores (overrides), correos SMTP, configuración general y auditoría",
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
                organizacion=dash_cfg["organizacion"],
                logo_base64=dash_cfg.get("logo_base64", ""),
            )
        render_admin_panel(
            wb=wb,
            mes_selected=selected_mes,
            sem_selected=selected_sem,
            default_dept_display=selected_dept_display,
        )
    elif nav_view == "Tablero Resumen":
        with banner_slot:
            render_polar_banner(
                title=dash_cfg["titulo_principal"],
                subtitle=dash_cfg["subtitulo"],
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
                organizacion=dash_cfg["organizacion"],
                logo_base64=dash_cfg.get("logo_base64", ""),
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
            show_comparativa=bool(dash_cfg.get("mostrar_comparativa", True)),
            is_admin_user=admin_active,
        )
    elif nav_view == "Desempeño por Coordinación":
        with banner_slot:
            render_polar_banner(
                title=f"Desempeño por Coordinación — {dept_label}",
                subtitle="Indicadores, evolución semanal y mensual integrados en una sola vista",
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
                organizacion=dash_cfg["organizacion"],
                logo_base64=dash_cfg.get("logo_base64", ""),
            )
        render_departments(
            wb=wb,
            snapshot_df=snapshot_df,
            mes_selected=selected_mes,
            sem_selected=selected_sem,
            dept_code=dept_code,
            on_drill_indicator=_drill_indicator,
            prev_wb=prev_wb,
            show_comparativa=bool(dash_cfg.get("mostrar_comparativa", True)),
            warn_threshold=float(dash_cfg.get("umbral_amarillo", 90.0)),
        )
    else:
        with banner_slot:
            render_polar_banner(
                title="Seguimiento Individual de Indicadores",
                subtitle="Ficha técnica, evolución Meta vs Real, desgloses complementarios e histórico",
                ejercicio=wb.ejercicio,
                periodo_label=periodo_label,
                dept_label=dept_label,
                organizacion=dash_cfg["organizacion"],
                logo_base64=dash_cfg.get("logo_base64", ""),
            )
        render_indicators(
            wb=wb,
            snapshot_df=snapshot_df,
            mes_selected=selected_mes,
            sem_selected=selected_sem,
            selected_indicator=st.session_state.get("selected_indicator"),
            prev_wb=prev_wb,
            show_acumulados=bool(dash_cfg.get("mostrar_acumulados", True)),
        )

    render_polar_footer(wb.source_name, wb.ejercicio)


if __name__ == "__main__":
    main()
