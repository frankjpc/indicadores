"""Lámina 01: Balance General Ejecutivo (formato panorámico 16:9 para TV 1920x1080 y PC)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.charts import chart_main_line_trend
from src.metrics import compute_department_summary, compute_indicator_summary, compute_kpis
from src.rules import STATUS_CUMPLE, STATUS_FUERA, format_value
from ui.components import (
    format_status_pill,
    render_kpi_row,
    render_polar_banner,
    render_polar_footer,
)


def _open_detail(target_type: str, name: str, period: str | None = None) -> None:
    st.session_state["detail_target"] = {
        "type": target_type,
        "name": name,
        "period": period,
    }


def render_overview(
    df: pd.DataFrame,
    eval_mode: str,
    last_updated_str: str,
    selected_dept: str,
) -> None:
    if not df.empty:
        f_min = df["Fecha_Inicio"].min().strftime("%d/%m/%Y")
        f_max = df["Fecha_Fin"].max().strftime("%d/%m/%Y")
        period_str = f"{f_min} al {f_max}"
    else:
        period_str = "Sin registros en el filtro"

    dept_badge = selected_dept if selected_dept != "Todos" else "Consolidado (AyT · CT · MEI)"

    # ─── Banner Superior Polar Azul/Oro ───────────────────────────────────────
    render_polar_banner(
        title="Tablero de Gestión Operativa",
        subtitle=f"Vista: {dept_badge} · Evaluación consolidada por unidad de medición",
        period_str=period_str,
        updated_str=last_updated_str,
        badge_text="OPERACIONES LOGÍSTICAS · GESTIÓN OPERATIVA",
        slide_label="Lámina 01 / 05",
    )

    # ─── Barra de Controles Rápidos (sin necesidad de abrir sidebar en TV) ────
    nav1, nav2, nav3, nav4, nav_dept, nav_pdf = st.columns([1.15, 1.15, 1.15, 1.15, 1.8, 0.95])
    with nav1:
        if st.button("Departamentos", key="tv_go_depts", width="stretch"):
            st.session_state["pending_nav"] = "Desempeño por departamento"
            st.rerun()
    with nav2:
        if st.button("Evolución (Líneas)", key="tv_go_trends", width="stretch"):
            st.session_state["pending_nav"] = "Evolución semanal y mensual"
            st.rerun()
    with nav3:
        if st.button("Alertas", key="tv_go_alerts", width="stretch"):
            st.session_state["pending_nav"] = "Alertas y seguimiento"
            st.rerun()
    with nav4:
        if st.button("Matriz Completa", key="tv_go_matrix", width="stretch"):
            st.session_state["pending_nav"] = "Explorador de datos"
            st.rerun()
    with nav_dept:
        depts_all = [
            "Todos",
            "Abastecimiento y Transporte",
            "Coordinación de Operaciones Logística",
            "Materiales Estratégicos",
        ]
        current_idx = depts_all.index(selected_dept) if selected_dept in depts_all else 0
        chosen_dept = st.selectbox(
            "Filtro de departamento",
            options=depts_all,
            index=current_idx,
            label_visibility="collapsed",
            key="tv_dept_quick",
        )
        if chosen_dept != selected_dept:
            st.session_state["pending_dept"] = chosen_dept
            st.rerun()
    with nav_pdf:
        if st.button("PDF y Correo", key="tv_btn_share", width="stretch"):
            st.session_state["pending_nav"] = "Exportar PDF y Correo"
            st.rerun()

    if df.empty:
        st.warning("No hay registros que coincidan con los filtros seleccionados. Usa 'Limpiar filtros' en el panel lateral.")
        return

    # ─── Fila 1: 5 Tarjetas KPI Ejecutivas ────────────────────────────────────
    kpis = compute_kpis(df)
    render_kpi_row(kpis)

    if eval_mode == "simple" and kpis["evaluables"] > 0:
        indirect_eval = df[(df["evaluable"] == True) & (df["Tipo_Indicador"] == "Indirecto")]  # noqa: E712
        if not indirect_eval.empty:
            st.info(
                f"Modo Regla Inicial (Real >= Meta): hay {len(indirect_eval)} registros evaluables de tipo Indirecto cuyo objetivo es reducir."
            )

    st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)

    # ─── Fila 2: 3 Tarjetas de Departamento (AyT, CT, MEI) ─────────────────────
    dept_df = compute_department_summary(df)
    dept_styles = {
        "AyT": ("dept-ayt", "AyT"),
        "CT": ("dept-ct", "CT"),
        "MEI": ("dept-mei", "MEI"),
    }
    d_cols = st.columns(3)
    for idx, (_, drow) in enumerate(dept_df.iterrows()):
        cod = str(drow["Departamento_Cod"])
        d_name = str(drow["Departamento"])
        pill_cls, pill_txt = dept_styles.get(cod, ("dept-ct", cod))
        tasa_d = f"{drow['Tasa_Cumplimiento_Pct']:.0f}%" if pd.notna(drow["Tasa_Cumplimiento_Pct"]) else "S/D"
        with d_cols[idx % 3]:
            with st.container(border=True):
                c_txt, c_btn = st.columns([2.6, 1.0])
                with c_txt:
                    st.markdown(
                        f"""
                        <div>
                            <span class="dept-pill {pill_cls}">{pill_txt}</span>
                            <strong style="color:#0F172A; font-size:0.95rem;">{d_name}</strong>
                        </div>
                        <div style="color:#475569; font-size:0.8rem; margin-top:4px;">
                            En Meta: <b style="color:#15803D;">{drow['Cumplen']}/{drow['Evaluables']} ({tasa_d})</b> ·
                            Brechas: <b style="color:#B91C1C;">{drow['Fuera_de_Meta']}</b> ·
                            Pend.: <b>{drow['Pendientes']}</b>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with c_btn:
                    if st.button("Abrir →", key=f"tv_dept_btn_{cod}", width="stretch"):
                        _open_detail("department", d_name)
                        st.rerun()

    # ─── Fila 3: Gráfica Principal de Líneas + Panel Logros/Brechas/Tabla ────
    left_col, right_col = st.columns([1.55, 1.45], gap="medium")
    ind_df = compute_indicator_summary(df)

    with left_col:
        c_ind, c_gran, c_btn = st.columns([2.5, 1.25, 1.0])
        with c_ind:
            ind_names = sorted(df["Indicador"].dropna().unique().tolist())
            options = ["Tendencia general (% cumplimiento evaluables)"] + ind_names
            default_idx = 1 if len(ind_names) == 1 else 0
            selected_chart_ind = st.selectbox(
                "Indicador en gráfica principal (Real vs Meta)",
                options=options,
                index=default_idx,
                key="tv_main_ind_select",
            )
        with c_gran:
            granularity = st.radio(
                "Escala",
                options=["Semanal", "Mensual"],
                horizontal=True,
                key="tv_main_granularity",
            )
        with c_btn:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            ind_arg = None if selected_chart_ind.startswith("Tendencia general") else selected_chart_ind
            if ind_arg:
                if st.button("Ver detalle →", key="tv_open_selected_ind", width="stretch"):
                    _open_detail("indicator", ind_arg)
                    st.rerun()
            else:
                st.caption("Pulsa un punto")

        fig_main = chart_main_line_trend(
            df,
            indicator_name=ind_arg,
            granularity=granularity,
            show_all_periods=False,
            height=330,
        )
        event = st.plotly_chart(
            fig_main,
            width="stretch",
            on_select="rerun",
            selection_mode="points",
            key="tv_main_line_chart",
        )

        selected_points = event.get("selection", {}).get("points", []) if isinstance(event, dict) else []
        if selected_points:
            clicked_period = selected_points[0].get("x")
            if ind_arg:
                _open_detail("indicator", ind_arg, period=str(clicked_period) if clicked_period else None)
                st.rerun()
            elif clicked_period:
                sub_p = df[
                    ((df["Semana_Etiqueta"] == clicked_period) | (df["Mes"] == clicked_period))
                    & (df["evaluable"] == True)  # noqa: E712
                ]
                if not sub_p.empty:
                    _open_detail("indicator", str(sub_p["Indicador"].iloc[0]), period=str(clicked_period))
                    st.rerun()

    with right_col:
        tab_cards, tab_table = st.tabs(["En Meta vs. Brechas", "Tabla de Indicadores (clic para detalle)"])

        with tab_cards:
            en_meta_df = ind_df[ind_df["Ultimo_Estado"] == STATUS_CUMPLE]
            brecha_df = ind_df[ind_df["Ultimo_Estado"] == STATUS_FUERA]

            g_col, r_col = st.columns(2)
            with g_col:
                st.markdown(
                    f'<div class="panel-box-green"><div class="panel-title-green">★ En Meta ({len(en_meta_df)})</div></div>',
                    unsafe_allow_html=True,
                )
                if en_meta_df.empty:
                    st.caption("Sin indicadores en meta en el filtro.")
                else:
                    for i, (_, r) in enumerate(en_meta_df.head(5).iterrows()):
                        u = str(r["Unidad"])
                        tasa = f"{r['Tasa_Cumplimiento_Pct']:.0f}%" if pd.notna(r["Tasa_Cumplimiento_Pct"]) else "—"
                        lbl = f"✓ {r['Indicador'][:24]} ({r['Departamento_Cod']})\nReal: {format_value(r['Ultimo_Real'], u)} | Meta: {format_value(r['Ultimo_Meta'], u)} · {tasa}"
                        if st.button(lbl, key=f"tv_ok_ind_{i}", width="stretch"):
                            _open_detail("indicator", str(r["Indicador"]))
                            st.rerun()

            with r_col:
                st.markdown(
                    f'<div class="panel-box-red"><div class="panel-title-red">⊘ Brechas vs. Meta ({len(brecha_df)})</div></div>',
                    unsafe_allow_html=True,
                )
                if brecha_df.empty:
                    st.caption("Sin brechas detectadas.")
                else:
                    for i, (_, r) in enumerate(brecha_df.head(5).iterrows()):
                        u = str(r["Unidad"])
                        tasa = f"{r['Tasa_Cumplimiento_Pct']:.0f}%" if pd.notna(r["Tasa_Cumplimiento_Pct"]) else "—"
                        lbl = f"✗ {r['Indicador'][:24]} ({r['Departamento_Cod']})\nReal: {format_value(r['Ultimo_Real'], u)} | Meta: {format_value(r['Ultimo_Meta'], u)} · {tasa}"
                        if st.button(lbl, key=f"tv_gap_ind_{i}", width="stretch"):
                            _open_detail("indicator", str(r["Indicador"]))
                            st.rerun()

        with tab_table:
            compact_tbl = pd.DataFrame()
            compact_tbl["Indicador"] = [
                f"{ind} ({'↑' if t == 'Directo' else '↓'})"
                for ind, t in zip(ind_df["Indicador"], ind_df["Tipo_Indicador"])
            ]
            compact_tbl["Depto"] = ind_df["Departamento_Cod"]
            compact_tbl["UM"] = ind_df["Unidad"]
            compact_tbl["Meta"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Meta"], ind_df["Unidad"])]
            compact_tbl["Real"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Real"], ind_df["Unidad"])]
            compact_tbl["%"] = [
                f"{p:.0f}%" if pd.notna(p) else "S/D" for p in ind_df["Tasa_Cumplimiento_Pct"]
            ]
            compact_tbl["Estado"] = [
                format_status_pill(st_val, "Alerta" if (pd.notna(p) and 0 < p < 100 and st_val == STATUS_FUERA) else st_val)
                for st_val, p in zip(ind_df["Ultimo_Estado"], ind_df["Tasa_Cumplimiento_Pct"])
            ]

            sel_ind_event = st.dataframe(
                compact_tbl,
                width="stretch",
                hide_index=True,
                height=310,
                on_select="rerun",
                selection_mode="single-row",
                key="tv_ind_table_click",
            )
            sel_rows = sel_ind_event.get("selection", {}).get("rows", []) if isinstance(sel_ind_event, dict) else []
            if sel_rows:
                chosen_row = ind_df.iloc[sel_rows[0]]
                _open_detail("indicator", str(chosen_row["Indicador"]))
                st.rerun()

    render_polar_footer("Lámina 01 / 05 · Vista Ejecutiva Panorámica")
