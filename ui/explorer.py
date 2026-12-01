"""Sección F: Explorador interactivo de datos con búsqueda y exportación."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from ui.components import (
    format_records_for_display,
    render_section_header,
    to_csv_bytes,
    to_excel_bytes,
)


def render_explorer(df: pd.DataFrame) -> None:
    render_section_header(
        "Explorador de datos",
        "Búsqueda libre, ordenamiento, filtrado por estado y descarga de resultados filtrados en CSV o Excel.",
    )

    if df.empty:
        st.warning("No hay registros que coincidan con los filtros globales.")
        return

    c1, c2, c3 = st.columns([2, 1.2, 1.2])
    with c1:
        search = st.text_input(
            "Buscar por indicador, departamento, mes o semana",
            placeholder="Ej.: Frescura, Tiempo de Atención, Sem 43...",
            key="explorer_search",
        )
    with c2:
        status_opts = ["Todos", "Cumple", "Fuera de meta", "Pendiente"]
        chosen_status = st.selectbox("Filtrar por estado", options=status_opts, key="explorer_status")
    with c3:
        sort_col = st.selectbox(
            "Ordenar por",
            options=["Cronológico (Fecha)", "Departamento", "Indicador", "Estado"],
            key="explorer_sort",
        )

    sub = df.copy()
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

    st.caption(f"Registros visibles: **{len(sub):,}** de **{len(df):,}** filtrados.")

    display_df = format_records_for_display(sub)[
        ["Departamento", "Indicador", "Fecha", "Semana", "Mes", "Unidad", "Meta", "Real", "Estado"]
    ]
    st.dataframe(display_df, width="stretch", hide_index=True, height=460)

    # Exportación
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
