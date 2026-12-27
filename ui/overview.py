"""Vista 1: Tablero Resumen (KPIs ejecutivos, Coordinaciones con progreso, Gráficas Polar y Alertas)."""
from __future__ import annotations

import html
from typing import Callable, Optional

import pandas as pd
import streamlit as st

from src.charts import (
    chart_department_compliance_bars,
    chart_interannual_comparison,
    chart_monthly_compliance_evolution,
    chart_weekly_compliance_evolution,
)
from src.excel_parser import ParsedWorkbook
from src.metrics import (
    compute_department_summary,
    compute_interannual_comparison,
    compute_kpis,
)
from src.rules import ESTADO_FUERA, format_value
from ui.components import render_kpi_card


def render_overview(
    wb: ParsedWorkbook,
    snapshot_df: pd.DataFrame,
    mes_selected: str,
    sem_selected: Optional[int],
    dept_code: Optional[str],
    on_drill_department: Callable[[str], None],
    on_drill_indicator: Callable[[str], None],
    prev_wb: Optional[ParsedWorkbook] = None,
    show_comparativa: bool = True,
    is_admin_user: bool = False,
) -> None:
    """Renderiza el Tablero Resumen con diseño corporativo Empresas Polar."""
    kpis = compute_kpis(snapshot_df, prefix="Eval")
    dept_df = compute_department_summary(snapshot_df, prefix="Eval")

    # 1) Tira superior de 4 KPIs ejecutivos (cifras tabulares + acentos Empresas Polar)
    k1, k2, k3, k4 = st.columns(4, gap="medium")
    with k1:
        pct_str = f"{kpis['pct_cumplimiento']:.1f}%" if kpis["pct_cumplimiento"] is not None else "S/D"
        avg_str = (
            f"Promedio cump.: {kpis['avg_cumplimiento']:.1f}%"
            if kpis["avg_cumplimiento"] is not None
            else "Sin evaluables en corte"
        )
        render_kpi_card("% Cumplimiento Global", pct_str, avg_str, tone="sky", icon="%")
    with k2:
        render_kpi_card(
            "Indicadores En Meta",
            str(kpis["en_meta"]),
            f"De {kpis['evaluables']} evaluables en corte",
            tone="green",
            icon="✓",
        )
    with k3:
        render_kpi_card(
            "Fuera de Meta",
            str(kpis["fuera_meta"]),
            f"Alerta: {kpis['alerta']} · Crítico: {kpis['critico']}",
            tone="red",
            icon="!",
        )
    with k4:
        render_kpi_card(
            "Pendientes",
            str(kpis["pendientes"]),
            f"Total activos: {kpis['total']}",
            tone="slate",
            icon="◷",
        )

    st.markdown("<div style='height:12px;'></div>", unsafe_allow_html=True)

    # 2) Tarjetas de Desempeño por Coordinación con barra de progreso animada
    if not dept_df.empty:
        st.markdown("##### Desempeño por Coordinación")
        d_cols = st.columns(len(dept_df), gap="medium")
        for col, row in zip(d_cols, dept_df.to_dict("records")):
            with col:
                pct_val = float(row["Pct_Cumplimiento"]) if pd.notna(row["Pct_Cumplimiento"]) else 0.0
                pct_txt = f"{pct_val:.1f}%" if pd.notna(row["Pct_Cumplimiento"]) else "S/D"
                bar_w = max(0.0, min(pct_val, 100.0))
                if pd.isna(row["Pct_Cumplimiento"]):
                    bar_color = "#CBD5E1"
                elif pct_val >= 99.9:
                    bar_color = "#0F9D6E"
                elif pct_val >= 60.0:
                    bar_color = "#00A6FB"
                else:
                    bar_color = "#D92D4B"

                st.html(
                    f'<div class="coord-card">'
                    f'<div class="coord-top">'
                    f'<span class="coord-pill">{html.escape(str(row["Area_Code"]))}</span>'
                    f'<span class="coord-pct">{pct_txt}</span>'
                    f"</div>"
                    f'<div class="coord-name">{html.escape(str(row["Departamento"]))}</div>'
                    f'<div class="coord-bar-track">'
                    f'<div class="coord-bar-fill" style="width:{bar_w:.1f}%;background:{bar_color};"></div>'
                    f"</div>"
                    f'<div class="coord-chips">'
                    f'<span class="coord-chip chip-ok">En Meta: {int(row["En_Meta"])}</span>'
                    f'<span class="coord-chip chip-fail">Brecha: {int(row["Fuera_Meta"])}</span>'
                    f'<span class="coord-chip chip-pend">Pend.: {int(row["Pendientes"])}</span>'
                    f"</div>"
                    f"</div>"
                )
                if st.button(
                    f"Ver detalle {row['Area_Code']} →",
                    key=f"ov_drill_dept_{row['Area_Code']}",
                    width="stretch",
                ):
                    on_drill_department(row["Area_Code"])

    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)

    # 3) Gráficas principales (Izquierda) + Alertas Prioritarias con scroll interno (Derecha)
    left_col, right_col = st.columns([1.45, 1.0], gap="medium")

    with left_col:
        with st.container(border=True):
            st.markdown("###### Cumplimiento Semanal (Oct → Sep)")
            fig_ev = chart_weekly_compliance_evolution(
                wb,
                dept_code=dept_code,
                mes_filter=None if mes_selected == "Todos" else mes_selected,
                height=275,
            )
            st.plotly_chart(fig_ev, width="stretch", config={"displayModeBar": False})

        with st.container(border=True):
            st.markdown("###### Cumplimiento Mensual (Oct → Sep)")
            fig_mes = chart_monthly_compliance_evolution(
                wb,
                dept_code=dept_code,
                height=270,
            )
            st.plotly_chart(fig_mes, width="stretch", config={"displayModeBar": False})

        with st.container(border=True):
            st.markdown("###### Cumplimiento Consolidado por Coordinación")
            fig_dept = chart_department_compliance_bars(dept_df, height=230)
            st.plotly_chart(fig_dept, width="stretch", config={"displayModeBar": False})

    with right_col:
        with st.container(border=True):
            st.markdown("###### Alertas Prioritarias Fuera de Meta")
            fuera_df = (
                snapshot_df[snapshot_df["Eval_Estado"] == ESTADO_FUERA]
                .sort_values("Eval_Cumplimiento_Pct", ascending=True)
                .reset_index(drop=True)
            )
            if fuera_df.empty:
                st.success("Sin indicadores fuera de meta en el corte seleccionado.")
            else:
                st.caption(f"{len(fuera_df)} indicador(es) con brecha respecto a su meta")
                with st.container(height=580, border=False):
                    for idx, r in fuera_df.iterrows():
                        cump_txt = (
                            f"{float(r['Eval_Cumplimiento_Pct']):.1f}%"
                            if pd.notna(r["Eval_Cumplimiento_Pct"])
                            else "S/D"
                        )
                        a_col1, a_col2 = st.columns([3.2, 1.05], vertical_alignment="center")
                        with a_col1:
                            st.html(
                                f'<div class="alert-row">'
                                f'<div style="margin-bottom:4px;">'
                                f'<span class="alert-coord-pill">{html.escape(str(r["Area_Code"]))}</span>'
                                f'<strong style="font-size:0.87rem;color:#0A2463;">{html.escape(str(r["Indicador"]))}</strong>'
                                f"</div>"
                                f'<div style="font-size:0.79rem;color:#475569;display:flex;align-items:center;gap:8px;flex-wrap:wrap;">'
                                f'<span>Real: <strong>{html.escape(format_value(r["Eval_Real"], r["UM"]))}</strong></span>'
                                f'<span>· Meta: {html.escape(format_value(r["Eval_Meta"], r["UM"]))}</span>'
                                f'<span class="alert-gap-pill">{cump_txt}</span>'
                                f"</div>"
                                f"</div>"
                            )
                        with a_col2:
                            if st.button("Analizar", key=f"ov_alert_{idx}_{r['Indicador']}", width="stretch"):
                                on_drill_indicator(r["Indicador"])

    # 4) Comparativa Interanual (multi-ejercicio)
    if show_comparativa:
        st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown("##### Comparativa Interanual de Gestión")
            if prev_wb is not None:
                st.caption(
                    f"Comparando el mismo corte entre **{wb.ejercicio}** y **{prev_wb.ejercicio}**."
                )
                comp_df = compute_interannual_comparison(
                    wb_current=wb,
                    wb_previous=prev_wb,
                    mes=None if mes_selected == "Todos" else mes_selected,
                    semana=sem_selected,
                    dept_code=dept_code,
                )
                if comp_df.empty:
                    st.info("No hay indicadores coincidentes para comparar en el filtro actual.")
                else:
                    cc1, cc2 = st.columns([1.15, 1.0], gap="medium")
                    with cc1:
                        fig_comp = chart_interannual_comparison(
                            comp_df,
                            label_actual=wb.ejercicio,
                            label_anterior=prev_wb.ejercicio,
                            height=380,
                        )
                        st.plotly_chart(fig_comp, width="stretch", config={"displayModeBar": False})
                    with cc2:
                        disp = pd.DataFrame(
                            {
                                "Indicador": comp_df["Indicador"],
                                "Coord.": comp_df["Area_Code"],
                                prev_wb.ejercicio: [
                                    format_value(r["Real_Anterior"], r["UM"]) for _, r in comp_df.iterrows()
                                ],
                                wb.ejercicio: [
                                    format_value(r["Real_Actual"], r["UM"]) for _, r in comp_df.iterrows()
                                ],
                                "Δ Cump (pp)": [
                                    f"{float(v):+.1f} pp" if pd.notna(v) else "S/D"
                                    for v in comp_df["Delta_Cump_pp"]
                                ],
                                "Veredicto": comp_df["Veredicto"],
                            }
                        )
                        st.dataframe(disp, width="stretch", hide_index=True, height=360)
            else:
                if is_admin_user:
                    st.info(
                        "Para activar la **Comparativa Interanual Semana a Semana / Mes a Mes**, carga el archivo Excel "
                        "del ejercicio anterior desde **Panel Admin → C. Configuración y Excel**."
                    )
                else:
                    st.info("Aún no se ha cargado un ejercicio anterior para comparar semana a semana.")
                if not wb.historical_df.empty:
                    with st.expander("Ver cierres históricos anuales extraídos del libro actual", expanded=False):
                        h_df = wb.historical_df.copy()
                        if dept_code and dept_code != "Todos":
                            h_df = h_df[h_df["Area_Code"] == dept_code]
                        if not h_df.empty:
                            h_disp = pd.DataFrame(
                                {
                                    "Indicador": h_df["Indicador"],
                                    "Coord.": h_df["Area_Code"],
                                    "Período": h_df["Periodo"],
                                    "Meta": [format_value(r["Meta"], r["Unidad"]) for _, r in h_df.iterrows()],
                                    "Real": [format_value(r["Real"], r["Unidad"]) for _, r in h_df.iterrows()],
                                    "Estado": h_df["Estado"],
                                }
                            )
                            st.dataframe(h_disp, width="stretch", hide_index=True, height=280)
