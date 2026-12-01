"""Lámina 05: Matriz Completa / Explorador interactivo de datos y exportación."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.components import (
    format_records_for_display,
    render_polar_banner,
    render_polar_footer,
    to_csv_bytes,
    to_excel_bytes,
)


def render_explorer(df: pd.DataFrame) -> None:
    render_polar_banner(
        title="Matriz Completa y Explorador de Datos",
        subtitle="Detalle integral de registros, criterio ↑/↓, cumplimiento vs. meta y descarga en CSV o Excel.",
        period_str=f"{len(df):,} registros en filtro global",
        badge_text="MATRIZ DE DATOS · CONSULTA Y DESCARGA",
        slide_label="Lámina 05 / 05",
    )

    if df.empty:
        st.warning("No hay registros que coincidan con los filtros globales.")
        return

    c_area, c_status, c_search, c_sort = st.columns([1.2, 1.3, 1.7, 1.2])
    with c_area:
        area_opts = ["Todas"] + sorted(df["Departamento_Cod"].dropna().unique().tolist())
        chosen_area = st.selectbox("Área", options=area_opts, key="explorer_area")
    with c_status:
        status_opts = ["Todos", "Cumple", "Fuera de meta", "Pendiente"]
        chosen_status = st.selectbox("Estado vs. Meta", options=status_opts, key="explorer_status")
    with c_search:
        search = st.text_input(
            "Buscar",
            placeholder="Indicador, mes, semana...",
            key="explorer_search",
        )
    with c_sort:
        sort_col = st.selectbox(
            "Ordenar por",
            options=["Cronológico (Fecha)", "Departamento", "Indicador", "Estado"],
            key="explorer_sort",
        )

    sub = df.copy()
    if chosen_area != "Todas":
        sub = sub[sub["Departamento_Cod"] == chosen_area]

    if search.strip():
        q = search.strip().lower()
        mask = (
            sub["Indicador"].str.lower().str.contains(q, na=False)
            | sub["Departamento"].str.lower().str.contains(q, na=False)
            | sub["Mes"].str.lower().str.contains(q, na=False)
            | sub["Semana_Etiqueta"].str.lower().str.contains(q, na=False)
        )
        sub = sub[mask]

    if chosen_status != "Todos":
        sub = sub[sub["estado"] == chosen_status]

    if sort_col == "Departamento":
        sub = sub.sort_values(["Departamento", "Indicador", "Fecha_Inicio"])
    elif sort_col == "Indicador":
        sub = sub.sort_values(["Indicador", "Fecha_Inicio"])
    elif sort_col == "Estado":
        sub = sub.sort_values(["estado", "Fecha_Inicio", "Indicador"])
    else:
        sub = sub.sort_values(["Fecha_Inicio", "Orden_Periodo", "Departamento_Cod", "Indicador"])

    st.caption(
        f"Mostrando **{len(sub):,}** de **{len(df):,}** registros. Pulsa cualquier fila para abrir el detalle del indicador."
    )

    display_df = format_records_for_display(sub)[
        ["Departamento", "Indicador", "Criterio", "Fecha", "Semana", "Mes", "UM", "Meta", "Real", "Diferencia", "Estado"]
    ]
    evt = st.dataframe(
        display_df,
        width="stretch",
        hide_index=True,
        height=430,
        on_select="rerun",
        selection_mode="single-row",
        key="explorer_table_click",
    )

    sel_rows = evt.get("selection", {}).get("rows", []) if isinstance(evt, dict) else []
    if sel_rows:
        rec = sub.iloc[sel_rows[0]]
        st.session_state["detail_target"] = {
            "type": "indicator",
            "name": str(rec["Indicador"]),
            "period": str(rec["Semana_Etiqueta"]),
        }
        st.rerun()

    if not sub.empty:
        export_cols = [
            "Fecha_Inicio",
            "Fecha_Fin",
            "Anio_Fiscal",
            "Mes_Orden",
            "Mes",
            "Semana",
            "Semana_Etiqueta",
            "Periodicidad",
            "Departamento_Cod",
            "Departamento",
            "Indicador",
            "Unidad",
            "Tipo_Indicador",
            "GDD",
            "Meta",
            "Real",
            "diferencia",
            "cumplimiento_ratio",
            "estado",
            "subestado",
        ]
        export_df = sub[export_cols].rename(
            columns={
                "diferencia": "Diferencia_Real_vs_Meta",
                "cumplimiento_ratio": "Cumplimiento_Ratio",
                "estado": "Estado",
                "subestado": "Detalle_Estado",
            }
        )

        dl1, dl2, _ = st.columns([1, 1, 3])
        with dl1:
            st.download_button(
                "Descargar CSV",
                data=to_csv_bytes(export_df),
                file_name="indicadores_filtrados.csv",
                mime="text/csv",
                width="stretch",
            )
        with dl2:
            st.download_button(
                "Descargar Excel (.xlsx)",
                data=to_excel_bytes(export_df),
                file_name="indicadores_filtrados.xlsx",
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                width="stretch",
            )

    render_polar_footer("Lámina 05 / 05 · Matriz Comparativa Completa")
