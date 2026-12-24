"""Vista 1: Tablero Ejecutivo panorámico (KPIs, Departamentos, Evolución y Comparativa Interanual)."""
from __future__ import annotations

from typing import Any, Callable, Optional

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
)
from src.rules import ESTADO_FUERA, format_value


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
    """Renderiza el Tablero Ejecutivo principal."""
    dept_df = compute_department_summary(snapshot_df, prefix="Eval")

    # 1) Tarjetas clicables por Departamento
    if not dept_df.empty:
        st.markdown("##### Desempeño por Departamento")
        d_cols = st.columns(len(dept_df), gap="small")
        for col, row in zip(d_cols, dept_df.to_dict("records")):
            with col:
                pct_d = f"{row['Pct_Cumplimiento']:.1f}%" if pd.notna(row["Pct_Cumplimiento"]) else "S/D"
                st.markdown(
                    f"""
                    <div class="dept-card">
                        <div class="dept-card-header">
                            <span class="dept-code-pill">{row['Area_Code']}</span>
                            <span class="dept-pct">{pct_d}</span>
                        </div>
                        <div class="dept-name">{row['Departamento']}</div>
                        <div class="dept-meta">
                            En Meta: <strong>{int(row['En_Meta'])}</strong> ·
                            Brecha: <strong>{int(row['Fuera_Meta'])}</strong> ·
                            Pend.: <strong>{int(row['Pendientes'])}</strong>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )
                if st.button(
                    f"Ver {row['Area_Code']} →",
                    key=f"ov_drill_dept_{row['Area_Code']}",
                    width="stretch",
                ):
                    on_drill_department(row["Area_Code"])

    st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)

    # 3) Gráfica principal de Evolución Semanal + Alertas Prioritarias
    left_col, right_col = st.columns([1.45, 1.0], gap="medium")

    with left_col:
        with st.container(border=True):
            st.markdown("###### Evolución Semanal de Cumplimiento (Orden Fiscal Oct → Sep)")
            fig_ev = chart_weekly_compliance_evolution(
                wb,
                dept_code=dept_code,
                mes_filter=None if mes_selected == "Todos" else mes_selected,
                height=280,
            )
            st.plotly_chart(fig_ev, width="stretch", config={"displayModeBar": False})

        with st.container(border=True):
            st.markdown("###### Evolución Mensual de Cumplimiento (Orden Fiscal Oct → Sep)")
            fig_mes = chart_monthly_compliance_evolution(
                wb,
                dept_code=dept_code,
                height=280,
            )
            st.plotly_chart(fig_mes, width="stretch", config={"displayModeBar": False})

        with st.container(border=True):
            st.markdown("###### Cumplimiento Consolidado por Departamento")
            fig_dept = chart_department_compliance_bars(dept_df, height=240)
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
                st.success("No hay indicadores fuera de meta en el corte seleccionado.")
            else:
                for idx, r in fuera_df.head(8).iterrows():
                    cump_txt = (
                        f"{float(r['Eval_Cumplimiento_Pct']):.1f}%"
                        if pd.notna(r["Eval_Cumplimiento_Pct"])
                        else "S/D"
                    )
                    r_col1, r_col2 = st.columns([3.2, 1.1])
                    with r_col1:
                        st.markdown(
                            f"**[{r['Area_Code']}] {r['Indicador']}**  \n"
                            f"<span style='font-size:0.8rem;color:#475569;'>"
                            f"Real: **{format_value(r['Eval_Real'], r['UM'])}** · "
                            f"Meta: {format_value(r['Eval_Meta'], r['UM'])} · "
                            f"<span style='color:#DC2626;font-weight:700;'>{cump_txt}</span>"
                            f"</span>",
                            unsafe_allow_html=True,
                        )
                    with r_col2:
                        if st.button("Analizar", key=f"ov_alert_{idx}_{r['Indicador']}", width="stretch"):
                            on_drill_indicator(r["Indicador"])

    # 4) Comparativa Interanual (multi-ejercicio)
    if show_comparativa:
        st.markdown("<div style='height:6px;'></div>", unsafe_allow_html=True)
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
                                "Área": comp_df["Area_Code"],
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
                                    "Área": h_df["Area_Code"],
                                    "Período": h_df["Periodo"],
                                    "Meta": [format_value(r["Meta"], r["Unidad"]) for _, r in h_df.iterrows()],
                                    "Real": [format_value(r["Real"], r["Unidad"]) for _, r in h_df.iterrows()],
                                    "Estado": h_df["Estado"],
                                }
                            )
                            st.dataframe(h_disp, width="stretch", hide_index=True, height=280)
