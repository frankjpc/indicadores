"""Vista 2: Desempeño por Departamento (vista integrada sin sub-pestañas aisladas)."""
from __future__ import annotations

from typing import Callable, Optional

import pandas as pd
import streamlit as st

from src.charts import (
    chart_department_indicators_bars,
    chart_interannual_comparison,
    chart_monthly_compliance_evolution,
    chart_weekly_compliance_evolution,
)
from src.excel_parser import ParsedWorkbook
from src.metrics import compute_interannual_comparison
from src.rules import (
    ESTADO_EN_META,
    ESTADO_FUERA,
    ESTADO_PENDIENTE,
    dept_display_name,
    format_value,
)


def render_departments(
    wb: ParsedWorkbook,
    snapshot_df: pd.DataFrame,
    mes_selected: str,
    sem_selected: Optional[int],
    dept_code: Optional[str],
    on_drill_indicator: Callable[[str], None],
    prev_wb: Optional[ParsedWorkbook] = None,
    show_comparativa: bool = True,
) -> None:
    """Renderiza la vista integrada de Desempeño por Departamento en una sola pantalla fluida."""
    area_title = dept_display_name(dept_code) if dept_code else "Todas las Coordinaciones"

    # 1) Gráficas integradas lado a lado (Cumplimiento por Indicador + Evolución Semanal)
    g1, g2 = st.columns([1.2, 1.0], gap="medium")
    with g1:
        with st.container(border=True):
            st.markdown(f"###### % Cumplimiento por Indicador — {area_title}")
            fig_bars = chart_department_indicators_bars(snapshot_df, prefix="Eval", height=360)
            st.plotly_chart(fig_bars, width="stretch", config={"displayModeBar": False})

    with g2:
        with st.container(border=True):
            st.markdown(f"###### Cumplimiento Semanal — {area_title}")
            fig_line = chart_weekly_compliance_evolution(
                wb,
                dept_code=dept_code,
                mes_filter=None if mes_selected == "Todos" else mes_selected,
                height=290,
            )
            st.plotly_chart(fig_line, width="stretch", config={"displayModeBar": False})

        with st.container(border=True):
            st.markdown(f"###### Cumplimiento Mensual — {area_title}")
            fig_monthly = chart_monthly_compliance_evolution(
                wb,
                dept_code=dept_code,
                height=290,
            )
            st.plotly_chart(fig_monthly, width="stretch", config={"displayModeBar": False})

    # 3) Filtro rápido de estado + Matriz completa de indicadores + acceso directo a detalle
    with st.container(border=True):
        f_col1, f_col2 = st.columns([2.0, 1.5])
        with f_col1:
            st.markdown("###### Matriz de Indicadores de la Coordinación")
        with f_col2:
            state_filter = st.segmented_control(
                "Filtrar por estado",
                options=["Todos", ESTADO_EN_META, ESTADO_FUERA, ESTADO_PENDIENTE],
                default="Todos",
                label_visibility="collapsed",
                key="dept_state_filter",
            )

        filtered = snapshot_df.copy()
        if state_filter and state_filter != "Todos":
            filtered = filtered[filtered["Eval_Estado"] == state_filter]

        if filtered.empty:
            st.info("No hay indicadores que coincidan con el filtro de estado seleccionado.")
        else:
            table_df = pd.DataFrame(
                {
                    "Indicador": [
                        f"{r['Indicador']} [Editado]" if r.get("Editado_Manual") else r["Indicador"]
                        for _, r in filtered.iterrows()
                    ],
                    "Área": filtered["Area_Code"],
                    "UM": filtered["UM"],
                    "Tipo": filtered["Tipo"],
                    "Corte": filtered["Eval_Fuente"],
                    "Meta": [format_value(r["Eval_Meta"], r["UM"]) for _, r in filtered.iterrows()],
                    "Real": [format_value(r["Eval_Real"], r["UM"]) for _, r in filtered.iterrows()],
                    "% Cump.": [
                        f"{float(v):.1f}%" if pd.notna(v) else "S/D"
                        for v in filtered["Eval_Cumplimiento_Pct"]
                    ],
                    "Estado": [
                        "Pendiente / Sin Datos" if e == ESTADO_PENDIENTE else e
                        for e in filtered["Eval_Estado"]
                    ],
                    "Responsable": filtered["Responsables"].replace("", "—"),
                }
            )
            st.dataframe(table_df, width="stretch", hide_index=True, height=340)

            # Selector rápido para saltar al seguimiento individual
            d_sel1, d_sel2 = st.columns([3.0, 1.0])
            with d_sel1:
                chosen_ind = st.selectbox(
                    "Inspeccionar indicador en detalle",
                    options=filtered["Indicador"].tolist(),
                    key="dept_jump_indicator_sel",
                )
            with d_sel2:
                st.markdown("<div style='height:27px;'></div>", unsafe_allow_html=True)
                if st.button("Abrir Seguimiento →", key="dept_jump_btn", type="primary", width="stretch"):
                    on_drill_indicator(chosen_ind)

    # 4) Comparativa Interanual integrada si existe otro ejercicio cargado
    if show_comparativa and prev_wb is not None:
        with st.container(border=True):
            st.markdown(f"###### Comparativa Interanual ({wb.ejercicio} vs {prev_wb.ejercicio}) — {area_title}")
            comp_df = compute_interannual_comparison(
                wb_current=wb,
                wb_previous=prev_wb,
                mes=None if mes_selected == "Todos" else mes_selected,
                semana=sem_selected,
                dept_code=dept_code,
            )
            if not comp_df.empty:
                fig_comp = chart_interannual_comparison(
                    comp_df,
                    label_actual=wb.ejercicio,
                    label_anterior=prev_wb.ejercicio,
                    height=340,
                )
                st.plotly_chart(fig_comp, width="stretch", config={"displayModeBar": False})
