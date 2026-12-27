"""Vista 3: Seguimiento Individual de Indicadores (preselección inteligente + empty state diseñado)."""
from __future__ import annotations

import html
from typing import Optional

import pandas as pd
import streamlit as st

from src.charts import chart_indicator_trend
from src.excel_parser import ParsedWorkbook
from src.metrics import get_indicator_series
from src.rules import (
    ESTADO_EN_META,
    ESTADO_FUERA,
    ESTADO_PENDIENTE,
    format_diff,
    format_value,
)
from ui.components import render_empty_state, render_kpi_card, status_badge_html


def render_indicators(
    wb: ParsedWorkbook,
    snapshot_df: pd.DataFrame,
    mes_selected: str,
    sem_selected: Optional[int],
    selected_indicator: Optional[str] = None,
    prev_wb: Optional[ParsedWorkbook] = None,
    show_acumulados: bool = True,
) -> None:
    """Renderiza el análisis detallado de un indicador individual."""
    if snapshot_df is None or snapshot_df.empty:
        st.warning("No hay indicadores disponibles para los filtros seleccionados.")
        return

    ind_options = snapshot_df["Indicador"].tolist()

    # Mejora UX: por defecto preseleccionar el PRIMER indicador con datos reales válidos en el corte
    default_idx = 0
    if selected_indicator and selected_indicator in ind_options:
        default_idx = ind_options.index(selected_indicator)
    else:
        valid_rows = snapshot_df[snapshot_df["Eval_Estado"] != ESTADO_PENDIENTE]
        if not valid_rows.empty:
            first_valid = str(valid_rows.iloc[0]["Indicador"])
            if first_valid in ind_options:
                default_idx = ind_options.index(first_valid)

    s_col1, s_col2 = st.columns([2.6, 1.0], gap="medium")
    with s_col1:
        chosen = st.selectbox(
            "Seleccionar Indicador",
            options=ind_options,
            index=default_idx,
            key="ind_detail_selector",
        )
    with s_col2:
        periodicity = st.segmented_control(
            "Periodicidad de gráfica",
            options=["Semanal", "Mensual"],
            default="Semanal",
            key="ind_periodicity_ctrl",
        ) or "Semanal"

    row = snapshot_df[snapshot_df["Indicador"] == chosen].iloc[0]
    meta_info = wb.indicators_meta.get(chosen, {})
    um = row["UM"] or meta_info.get("Unidad", "")
    tipo = row["Tipo"] or meta_info.get("Tipo", "Directo")
    resp = row["Responsables"] or meta_info.get("Responsables", "") or "No especificado"
    obs = row["Observaciones"] or meta_info.get("Observaciones", "")

    # 1) Ficha técnica limpia
    obs_html = (
        f"<div style='margin-top:6px;font-size:0.83rem;color:#334155;'>"
        f"<strong>Observaciones / Regla de cierre:</strong> {html.escape(obs)}</div>"
        if obs
        else ""
    )
    edit_badge = (
        '<span class="status-pill" style="background:#E0F4FF;color:#0A2463;margin-left:6px;">Editado</span>'
        if row.get("Editado_Manual")
        else ""
    )
    st.html(
        f'<div class="meta-box">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;">'
        f"<div>"
        f'<span style="font-size:1.12rem;font-weight:800;color:#0A2463;">{html.escape(chosen)}</span>'
        f'<span style="margin-left:8px;">{status_badge_html(row["Eval_Estado"])}</span>'
        f"{edit_badge}"
        f"</div>"
        f'<div style="font-size:0.83rem;color:#475569;">'
        f"<strong>Coordinación:</strong> {html.escape(row['Departamento'])} ({html.escape(row['Area_Code'])}) &nbsp;|&nbsp; "
        f"<strong>Unidad:</strong> {html.escape(um or '—')}"
        f"</div>"
        f"</div>"
        f'<div style="margin-top:6px;font-size:0.83rem;color:#475569;">'
        f"<strong>Responsable(s):</strong> {html.escape(resp)}"
        f"</div>"
        f"{obs_html}"
        f"</div>"
    )

    series_df, resolved_per = get_indicator_series(
        wb,
        indicador=chosen,
        periodicity=periodicity,
        mes_filter=None if (mes_selected == "Todos" or periodicity == "Mensual") else mes_selected,
    )

    has_any_period_data = (
        pd.notna(row["Sem_Real"]) or pd.notna(row["Mes_Real"]) or pd.notna(row["Anual_Real"])
    )

    # 2) KPIs de horizontes o Empty State diseñado si el indicador está completamente pendiente
    def _tone(estado: str) -> str:
        if estado == ESTADO_EN_META:
            return "green"
        if estado == ESTADO_FUERA:
            return "red"
        return "slate"

    def _icon(estado: str) -> str:
        if estado == ESTADO_EN_META:
            return "✓"
        if estado == ESTADO_FUERA:
            return "!"
        return "◷"

    if not has_any_period_data:
        meta_ref = format_value(
            row["Eval_Meta"] if pd.notna(row["Eval_Meta"]) else meta_info.get("Meta_General"),
            um,
        )
        render_empty_state(
            title=f"Sin valores reales cargados para {chosen}",
            description=(
                f"Aún no se han registrado resultados reales en este corte del ejercicio {wb.ejercicio}. "
                f"Meta de referencia actual: {meta_ref}. Debajo se muestra la línea de Meta para seguimiento."
            ),
            icon="◷",
        )
    elif show_acumulados:
        k1, k2, k3 = st.columns(3, gap="medium")
        with k1:
            sem_cump = f"{float(row['Sem_Cumplimiento_Pct']):.1f}%" if pd.notna(row["Sem_Cumplimiento_Pct"]) else "Pendiente"
            sem_lbl = f"Semana {sem_selected}" if sem_selected is not None else "Última Semana con Dato"
            render_kpi_card(
                f"Semanal ({sem_lbl})",
                format_value(row["Sem_Real"], um),
                f"Meta: {format_value(row['Sem_Meta'], um)} · Cump: {sem_cump} · Dif: {format_diff(row['Sem_Meta'], row['Sem_Real'], um)}",
                tone=_tone(row["Sem_Estado"]),
                icon=_icon(row["Sem_Estado"]),
            )
        with k2:
            mes_cump = f"{float(row['Mes_Cumplimiento_Pct']):.1f}%" if pd.notna(row["Mes_Cumplimiento_Pct"]) else "Pendiente"
            mes_lbl = mes_selected if mes_selected != "Todos" else "Último Mes con Dato"
            render_kpi_card(
                f"Acumulado Mensual ({mes_lbl})",
                format_value(row["Mes_Real"], um),
                f"Meta: {format_value(row['Mes_Meta'], um)} · Cump: {mes_cump} · Dif: {format_diff(row['Mes_Meta'], row['Mes_Real'], um)}",
                tone=_tone(row["Mes_Estado"]),
                icon=_icon(row["Mes_Estado"]),
            )
        with k3:
            anu_cump = f"{float(row['Anual_Cumplimiento_Pct']):.1f}%" if pd.notna(row["Anual_Cumplimiento_Pct"]) else "Pendiente"
            render_kpi_card(
                f"Acumulado Anual ({wb.ejercicio})",
                format_value(row["Anual_Real"], um),
                f"Meta: {format_value(row['Anual_Meta'], um)} · Cump: {anu_cump} · Dif: {format_diff(row['Anual_Meta'], row['Anual_Real'], um)}",
                tone=_tone(row["Anual_Estado"]),
                icon=_icon(row["Anual_Estado"]),
            )
    else:
        sem_cump = f"{float(row['Sem_Cumplimiento_Pct']):.1f}%" if pd.notna(row["Sem_Cumplimiento_Pct"]) else "Pendiente"
        sem_lbl = f"Semana {sem_selected}" if sem_selected is not None else "Última Semana con Dato"
        render_kpi_card(
            f"Semanal ({sem_lbl})",
            format_value(row["Sem_Real"], um),
            f"Meta: {format_value(row['Sem_Meta'], um)} · Cump: {sem_cump} · Dif: {format_diff(row['Sem_Meta'], row['Sem_Real'], um)}",
            tone=_tone(row["Sem_Estado"]),
            icon=_icon(row["Sem_Estado"]),
        )

    st.markdown("<div style='height:10px;'></div>", unsafe_allow_html=True)

    # 3) Gráfica de evolución Meta vs Real
    with st.container(border=True):
        if resolved_per != periodicity:
            st.caption(
                f"Este indicador se reporta en periodicidad **{resolved_per}** en el libro Excel; "
                "mostrando su serie mensual completa."
            )
        st.markdown(f"###### Evolución {resolved_per}: Meta vs Resultado Real — {chosen} ({um})")

        highlight = None
        if resolved_per == "Semanal" and sem_selected is not None:
            highlight = f"S{sem_selected}"
        elif resolved_per == "Mensual" and mes_selected != "Todos":
            highlight = mes_selected

        fig = chart_indicator_trend(
            series_df=series_df,
            indicador=chosen,
            unidad=um,
            tipo=tipo,
            periodicity=resolved_per,
            highlight_label=highlight,
            height=370,
        )
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    # 4) Tabla de serie cronológica + Desglose complementario
    bd_df = wb.breakdowns.get(chosen)
    if bd_df is not None and not bd_df.empty:
        t_col1, t_col2 = st.columns([1.15, 1.0], gap="medium")
    else:
        t_col1 = st.container()
        t_col2 = None

    with t_col1:
        with st.container(border=True):
            st.markdown(f"###### Detalle {resolved_per} de Registros")
            if series_df.empty:
                st.caption("Este indicador no posee hoja de detalle semanal/mensual en el libro actual.")
            else:
                if resolved_per == "Semanal":
                    disp = pd.DataFrame(
                        {
                            "Semana": series_df["Semana_Label"],
                            "Mes": series_df["Mes"],
                            "Meta": [format_value(v, um) for v in series_df["Meta"]],
                            "Real": [format_value(v, um) for v in series_df["Real"]],
                            "% Cump.": [
                                f"{float(v):.1f}%" if pd.notna(v) else "S/D"
                                for v in series_df["Cumplimiento_Pct"]
                            ],
                            "Estado": [
                                "Pendiente / Sin Datos" if e == ESTADO_PENDIENTE else e
                                for e in series_df["Estado"]
                            ],
                        }
                    )
                else:
                    disp = pd.DataFrame(
                        {
                            "Mes": series_df["Mes"],
                            "Meta": [format_value(v, um) for v in series_df["Meta"]],
                            "Real": [format_value(v, um) for v in series_df["Real"]],
                            "% Cump.": [
                                f"{float(v):.1f}%" if pd.notna(v) else "S/D"
                                for v in series_df["Cumplimiento_Pct"]
                            ],
                            "Estado": [
                                "Pendiente / Sin Datos" if e == ESTADO_PENDIENTE else e
                                for e in series_df["Estado"]
                            ],
                        }
                    )
                st.dataframe(disp, width="stretch", hide_index=True, height=320)

    if t_col2 is not None and bd_df is not None:
        with t_col2:
            with st.container(border=True):
                st.markdown("###### Desglose Complementario de la Hoja")
                st.dataframe(bd_df, width="stretch", hide_index=True, height=320)

    # 5) Histórico anual y/o comparativa directa
    hist_sub = (
        wb.historical_df[wb.historical_df["Indicador"] == chosen]
        if not wb.historical_df.empty
        else pd.DataFrame()
    )
    if not hist_sub.empty:
        with st.container(border=True):
            st.markdown("###### Histórico Interanual del Indicador (Cierres Anuales)")
            h_disp = pd.DataFrame(
                {
                    "Período": hist_sub["Periodo"],
                    "Meta": [format_value(v, um) for v in hist_sub["Meta"]],
                    "Real": [format_value(v, um) for v in hist_sub["Real"]],
                    "% Cump.": [
                        f"{float(v) * 100:.1f}%" if pd.notna(v) else "S/D"
                        for v in hist_sub["Cumplimiento"]
                    ],
                    "Estado": hist_sub["Estado"],
                }
            )
            st.dataframe(h_disp, width="stretch", hide_index=True)

    if prev_wb is not None:
        prev_series, _ = get_indicator_series(prev_wb, chosen, periodicity=resolved_per)
        if not prev_series.empty:
            with st.container(border=True):
                st.markdown(f"###### Comparativa Directa vs Ejercicio {prev_wb.ejercicio}")
                key_col = "Semana" if resolved_per == "Semanal" else "Mes"
                merged = pd.merge(
                    series_df[[key_col, "Meta", "Real", "Cumplimiento_Pct"]],
                    prev_series[[key_col, "Real", "Cumplimiento_Pct"]],
                    on=key_col,
                    how="left",
                    suffixes=(f" ({wb.ejercicio})", f" ({prev_wb.ejercicio})"),
                )
                st.dataframe(merged, width="stretch", hide_index=True, height=260)
