"""Pantalla principal ejecutiva (formato panorámico 16:9 para TV 1920x1080 y PC)."""

from __future__ import annotations

import datetime
import pandas as pd
import streamlit as st

from src.charts import chart_main_line_trend
from src.metrics import compute_department_summary, compute_indicator_summary, compute_kpis
from src.rules import STATUS_CUMPLE, STATUS_FUERA, format_value
from ui.components import render_kpi_row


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
    # ─── Encabezado Ejecutivo TV 16:9 ─────────────────────────────────────────
    if not df.empty:
        f_min = df["Fecha_Inicio"].min().strftime("%d/%m/%Y")
        f_max = df["Fecha_Fin"].max().strftime("%d/%m/%Y")
        period_str = f"{f_min} al {f_max}"
    else:
        period_str = "Sin registros en el filtro"

    dept_badge = selected_dept if selected_dept != "Todos" else "Consolidado (Todos los departamentos)"

    hdr_col, dept_col, share_col = st.columns([3.4, 1.8, 0.9])
    with hdr_col:
        st.markdown(
            f"""
            <div class="tv-header tv-header-accent">
                <div>
                    <h1 class="tv-title">Tablero de Gestión Operativa</h1>
                    <div class="tv-meta">
                        Actualización: <b>{last_updated_str}</b> ·
                        Periodo: <b>{period_str}</b> ·
                        Vista: <b>{dept_badge}</b>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with dept_col:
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
            key="tv_dept_quick",
        )
        if chosen_dept != selected_dept:
            st.session_state["pending_dept"] = chosen_dept
            st.rerun()

    with share_col:
        st.markdown("<div style='height:18px'></div>", unsafe_allow_html=True)
        if st.button("PDF y Correo", key="tv_btn_share", width="stretch"):
            st.session_state["pending_nav"] = "Exportar PDF y Correo"
            st.rerun()

    if df.empty:
        st.warning("No hay registros que coincidan con los filtros seleccionados. Usa 'Limpiar filtros' en el panel lateral.")
        return

    # ─── 5 Tarjetas KPI Grandes ───────────────────────────────────────────────
    kpis = compute_kpis(df)
    render_kpi_row(kpis)

    if eval_mode == "simple" and kpis["evaluables"] > 0:
        indirect_eval = df[(df["evaluable"] == True) & (df["Tipo_Indicador"] == "Indirecto")]  # noqa: E712
        if not indirect_eval.empty:
            st.info(
                f"Modo Regla Inicial activo (Real >= Meta). Hay {len(indirect_eval)} registros evaluables de tipo Indirecto cuyo objetivo es reducir."
            )

    st.markdown("<div style='height:8px'></div>", unsafe_allow_html=True)

    # ─── Zona Panorámica 2 Columnas (sin scroll vertical en 1920x1080) ────────
    left_col, right_col = st.columns([1.85, 1.15], gap="medium")

    ind_df = compute_indicator_summary(df)
    dept_df = compute_department_summary(df)

    with left_col:
        # Controles compactos sobre la gráfica principal de líneas
        c_ind, c_gran, c_btn = st.columns([2.6, 1.2, 1.0])
        with c_ind:
            ind_names = sorted(df["Indicador"].dropna().unique().tolist())
            # Si hay un solo indicador filtrado, seleccionarlo automáticamente
            options = ["Tendencia general (% cumplimiento evaluables)"] + ind_names
            default_idx = 1 if len(ind_names) == 1 else 0
            selected_chart_ind = st.selectbox(
                "Indicador en gráfica principal (Real vs Meta en su unidad)",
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
                st.caption("Haz clic en un punto")

        fig_main = chart_main_line_trend(
            df,
            indicator_name=ind_arg,
            granularity=granularity,
            show_all_periods=False,
            height=405,
        )
        event = st.plotly_chart(
            fig_main,
            width="stretch",
            on_select="rerun",
            selection_mode="points",
            key="tv_main_line_chart",
        )

        # Interacción real al pulsar un punto de la gráfica
        selected_points = event.get("selection", {}).get("points", []) if isinstance(event, dict) else []
        if selected_points:
            clicked_period = selected_points[0].get("x")
            if ind_arg:
                _open_detail("indicator", ind_arg, period=str(clicked_period) if clicked_period else None)
                st.rerun()
            elif clicked_period:
                # Abrir detalle del primer indicador evaluable en ese período o ir a evolución
                sub_p = df[
                    ((df["Semana_Etiqueta"] == clicked_period) | (df["Mes"] == clicked_period))
                    & (df["evaluable"] == True)  # noqa: E712
                ]
                if not sub_p.empty:
                    _open_detail("indicator", str(sub_p["Indicador"].iloc[0]), period=str(clicked_period))
                    st.rerun()

    with right_col:
        # Acceso rápido e interactivo a los 3 departamentos
        st.markdown("**Departamentos (pulsa para abrir detalle)**")
        d_cols = st.columns(3)
        dept_short = {
            "Abastecimiento y Transporte": "AyT · Transporte",
            "Coordinación de Operaciones Logística": "CT · Logística",
            "Materiales Estratégicos": "MEI · Materiales",
        }
        for idx, (_, drow) in enumerate(dept_df.iterrows()):
            col_slot = d_cols[idx % 3]
            d_name = str(drow["Departamento"])
            label_btn = dept_short.get(d_name, str(drow["Departamento_Cod"]))
            tasa_d = f"{drow['Tasa_Cumplimiento_Pct']:.0f}%" if pd.notna(drow["Tasa_Cumplimiento_Pct"]) else "S/D"
            with col_slot:
                if st.button(
                    f"{label_btn}\n{tasa_d} ({drow['Cumplen']}/{drow['Evaluables']})",
                    key=f"tv_dept_btn_{drow['Departamento_Cod']}",
                    width="stretch",
                ):
                    _open_detail("department", d_name)
                    st.rerun()

        st.markdown("**Indicadores (pulsa una fila para abrir vista de detalle)**")
        compact_tbl = pd.DataFrame()
        compact_tbl["Indicador"] = ind_df["Indicador"]
        compact_tbl["UM"] = ind_df["Unidad"]
        compact_tbl["Meta"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Meta"], ind_df["Unidad"])]
        compact_tbl["Real"] = [format_value(v, u) for v, u in zip(ind_df["Ultimo_Real"], ind_df["Unidad"])]
        compact_tbl["%"] = [
            f"{p:.0f}%" if pd.notna(p) else "Pend." for p in ind_df["Tasa_Cumplimiento_Pct"]
        ]
        compact_tbl["Estado"] = ind_df["Ultimo_Estado"]

        sel_ind_event = st.dataframe(
            compact_tbl,
            width="stretch",
            hide_index=True,
            height=330,
            on_select="rerun",
            selection_mode="single-row",
            key="tv_ind_table_click",
        )
        sel_rows = sel_ind_event.get("selection", {}).get("rows", []) if isinstance(sel_ind_event, dict) else []
        if sel_rows:
            chosen_row = ind_df.iloc[sel_rows[0]]
            _open_detail("indicator", str(chosen_row["Indicador"]))
            st.rerun()
