"""Componentes visuales reutilizables y estilos corporativos para Streamlit."""

from __future__ import annotations

import io
import pandas as pd
import streamlit as st

from src.rules import format_diff, format_value


def inject_corporate_css() -> None:
    """Inyecta estilos corporativos claros y de alto contraste en toda la app."""
    st.markdown(
        """
        <style>
        /* Fondo y texto base de alto contraste */
        .stApp, [data-testid="stAppViewContainer"] {
            background-color: #F4F6F9;
            color: #0F172A;
        }
        [data-testid="stHeader"] {
            background-color: rgba(244, 246, 249, 0.9);
        }
        section[data-testid="stSidebar"] {
            background-color: #FFFFFF;
            border-right: 1px solid #E2E8F0;
        }
        section[data-testid="stSidebar"] * {
            color: #0F172A;
        }
        section[data-testid="stSidebar"] .stCaption,
        section[data-testid="stSidebar"] small {
            color: #475569 !important;
        }

        /* Botones primarios y secundarios legibles */
        .stButton > button, .stDownloadButton > button {
            background-color: #1B365D !important;
            color: #FFFFFF !important;
            border: 1px solid #1B365D !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
        }
        .stButton > button:hover, .stDownloadButton > button:hover {
            background-color: #0F4C81 !important;
            border-color: #0F4C81 !important;
            color: #FFFFFF !important;
        }
        .stButton > button *, .stDownloadButton > button * {
            color: #FFFFFF !important;
        }

        /* Contenedor de tarjetas KPI */
        .kpi-card {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 4px solid #1B365D;
            border-radius: 12px;
            padding: 16px 18px;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
            height: 100%;
        }
        .kpi-card.cumple { border-top-color: #15803D; }
        .kpi-card.fuera { border-top-color: #B91C1C; }
        .kpi-card.pendiente { border-top-color: #64748B; }
        .kpi-card.info { border-top-color: #0F4C81; }
        .kpi-label {
            font-size: 0.78rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #475569;
            margin-bottom: 6px;
        }
        .kpi-value {
            font-size: 1.85rem;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.15;
        }
        .kpi-sub {
            font-size: 0.82rem;
            color: #475569;
            margin-top: 6px;
            font-weight: 500;
        }

        /* Encabezados de sección */
        .section-header {
            background-color: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 5px solid #1B365D;
            border-radius: 10px;
            padding: 16px 20px;
            margin-bottom: 18px;
            box-shadow: 0 1px 4px rgba(15, 23, 42, 0.03);
        }
        .section-header h2 {
            margin: 0;
            font-size: 1.4rem;
            font-weight: 800;
            color: #1B365D;
        }
        .section-header p {
            margin: 5px 0 0 0;
            font-size: 0.9rem;
            color: #475569;
        }

        /* Tarjetas por indicador en vista departamental */
        .ind-mini-header {
            background-color: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 10px 14px;
            margin-bottom: 8px;
        }
        .ind-badge {
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 700;
        }
        .ind-badge.cumple { background: #DCFCE7; color: #15803D; }
        .ind-badge.fuera { background: #FEE2E2; color: #B91C1C; }
        .ind-badge.pendiente { background: #E2E8F0; color: #334155; }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_section_header(title: str, subtitle: str) -> None:
    st.markdown(
        f"""
        <div class="section-header">
            <h2>{title}</h2>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(label: str, value: str, subtitle: str = "", variant: str = "") -> None:
    cls = f"kpi-card {variant}".strip()
    st.markdown(
        f"""
        <div class="{cls}">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_row(kpis: dict) -> None:
    """Renderiza las 5 tarjetas KPI principales solicitadas en el resumen ejecutivo."""
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card(
            "Total de registros",
            f"{kpis['total_registros']:,}",
            f"Evaluables: {kpis['evaluables']:,}",
        )
    with c2:
        render_kpi_card(
            "Registros que cumplen",
            f"{kpis['cumplen']:,}",
            "Meta alcanzada",
            variant="cumple",
        )
    with c3:
        render_kpi_card(
            "Registros fuera de meta",
            f"{kpis['fuera_de_meta']:,}",
            f"Alerta: {kpis['alerta']} | Crítico: {kpis['critico']}",
            variant="fuera",
        )
    with c4:
        render_kpi_card(
            "Registros pendientes",
            f"{kpis['pendientes']:,}",
            f"Sin real: {kpis['sin_real']} | Sin meta: {kpis['sin_meta'] + kpis['sin_datos']}",
            variant="pendiente",
        )
    with c5:
        tasa = (
            f"{kpis['tasa_cumplimiento_pct']:.1f}%"
            if kpis["tasa_cumplimiento_pct"] is not None
            else "Sin evaluables"
        )
        denom = f"Denominador: {kpis['cumplen']} / {kpis['evaluables']} evaluables"
        render_kpi_card(
            "% Cumplimiento (Evaluables)",
            tasa,
            denom,
            variant="info",
        )


def format_records_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """Prepara una tabla legible con formato de fecha y valores según unidad."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "Departamento",
                "Indicador",
                "Fecha",
                "Semana",
                "Mes",
                "Unidad",
                "Tipo",
                "Meta",
                "Real",
                "Diferencia",
                "Estado",
                "Detalle_Estado",
            ]
        )

    out = pd.DataFrame()
    out["Departamento"] = df["Departamento"]
    out["Indicador"] = df["Indicador"]
    out["Fecha"] = df["Fecha_Inicio"].dt.strftime("%Y-%m-%d")
    out["Semana"] = df["Semana_Etiqueta"]
    out["Mes"] = df["Mes"]
    out["Unidad"] = df["Unidad"]
    out["Tipo"] = df["Tipo_Indicador"]
    out["Meta"] = [format_value(m, u) for m, u in zip(df["Meta"], df["Unidad"])]
    out["Real"] = [format_value(r, u) for r, u in zip(df["Real"], df["Unidad"])]
    out["Diferencia"] = [format_diff(d, u) for d, u in zip(df["diferencia"], df["Unidad"])]
    out["Estado"] = df["estado"]
    out["Detalle_Estado"] = df["subestado"]
    return out


def to_csv_bytes(df: pd.DataFrame) -> bytes:
    return df.to_csv(index=False).encode("utf-8-sig")


def to_excel_bytes(df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    export_df = df.copy()
    for col in ("Fecha_Inicio", "Fecha_Fin"):
        if col in export_df.columns and pd.api.types.is_datetime64_any_dtype(export_df[col]):
            export_df[col] = export_df[col].dt.strftime("%Y-%m-%d")
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        export_df.to_excel(writer, index=False, sheet_name="Datos_Filtrados")
    return buffer.getvalue()
