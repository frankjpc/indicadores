"""Componentes visuales reutilizables y estilo corporativo Polar (azul marino y oro, 16:9 TV)."""

from __future__ import annotations

import io
import pandas as pd
import streamlit as st

from src.rules import format_diff, format_value
from ui.backgrounds import get_department_background_css


def inject_corporate_css(active_department: str | None = None, tv_mode: bool = True) -> None:
    """Inyecta estilos corporativos inspirados en las láminas ejecutivas Polar."""
    bg_css = get_department_background_css(active_department)
    top_pad = "0.55rem" if tv_mode else "1.2rem"
    kpi_font = "1.85rem" if tv_mode else "1.7rem"

    st.markdown(bg_css, unsafe_allow_html=True)
    st.markdown(
        f"""
        <style>
        .block-container {{
            padding-top: {top_pad} !important;
            padding-bottom: 0.9rem !important;
            padding-left: 1.4rem !important;
            padding-right: 1.4rem !important;
            max-width: 100% !important;
        }}
        [data-testid="stHeader"] {{
            background-color: transparent !important;
            height: 2rem !important;
        }}
        section[data-testid="stSidebar"] {{
            background-color: #FFFFFF;
            border-right: 1px solid #CBD5E1;
        }}
        section[data-testid="stSidebar"] * {{
            color: #0F172A;
        }}
        section[data-testid="stSidebar"] .stCaption,
        section[data-testid="stSidebar"] small {{
            color: #475569 !important;
        }}

        /* Botones corporativos */
        .stButton > button, .stDownloadButton > button {{
            background-color: #0F2952 !important;
            color: #FFFFFF !important;
            border: 1px solid #0F2952 !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            padding: 0.35rem 0.75rem !important;
            font-size: 0.85rem !important;
        }}
        .stButton > button:hover, .stDownloadButton > button:hover {{
            background-color: #1B427D !important;
            border-color: #1B427D !important;
            color: #FFFFFF !important;
        }}
        .stButton > button *, .stDownloadButton > button * {{
            color: #FFFFFF !important;
        }}

        /* Banner Superior Polar Azul Marino con Borde Dorado Inferior */
        .polar-banner {{
            background: linear-gradient(90deg, #091E42 0%, #0F2D63 60%, #163F86 100%);
            border-bottom: 4px solid #F59E0B;
            border-radius: 12px;
            padding: 12px 22px;
            margin-bottom: 10px;
            box-shadow: 0 4px 14px rgba(9, 30, 66, 0.16);
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
            color: #FFFFFF;
        }}
        .polar-pill-tag {{
            display: inline-block;
            background-color: #F59E0B;
            color: #091E42;
            font-size: 0.72rem;
            font-weight: 800;
            letter-spacing: 0.05em;
            text-transform: uppercase;
            padding: 2px 10px;
            border-radius: 6px;
            margin-right: 8px;
        }}
        .polar-sub-tag {{
            font-size: 0.78rem;
            color: #CBD5E1;
            font-weight: 600;
        }}
        .polar-title {{
            margin: 3px 0 0 0;
            font-size: 1.55rem;
            font-weight: 800;
            color: #FFFFFF;
            line-height: 1.15;
        }}
        .polar-subtitle {{
            margin: 2px 0 0 0;
            font-size: 0.82rem;
            color: #DBEAFE;
            font-weight: 500;
        }}
        .polar-right-badge {{
            text-align: right;
            color: #FFFFFF;
        }}
        .polar-right-year {{
            color: #FBBF24;
            font-size: 0.92rem;
            font-weight: 800;
            letter-spacing: 0.04em;
        }}
        .polar-right-period {{
            color: #E2E8F0;
            font-size: 0.78rem;
            font-weight: 600;
        }}

        /* Tarjetas KPI estilo Lámina 01 */
        .kpi-card {{
            background: rgba(255, 255, 255, 0.96);
            border: 1px solid #DCE4EF;
            border-top: 4px solid #0F2D63;
            border-radius: 12px;
            padding: 11px 14px;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
            display: flex;
            justify-content: space-between;
            align-items: center;
            height: 100%;
        }}
        .kpi-card.cumple {{ border-top-color: #15803D; background: linear-gradient(180deg, #F0FDF4 0%, #FFFFFF 55%); }}
        .kpi-card.fuera {{ border-top-color: #B91C1C; background: linear-gradient(180deg, #FEF2F2 0%, #FFFFFF 55%); }}
        .kpi-card.pendiente {{ border-top-color: #64748B; }}
        .kpi-card.info {{ border-top-color: #F59E0B; background: linear-gradient(180deg, #FFFBEB 0%, #FFFFFF 55%); }}
        .kpi-label {{
            font-size: 0.72rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: #475569;
            margin-bottom: 2px;
        }}
        .kpi-value {{
            font-size: {kpi_font};
            font-weight: 800;
            color: #0F172A;
            line-height: 1.1;
        }}
        .kpi-sub {{
            font-size: 0.78rem;
            color: #475569;
            margin-top: 3px;
            font-weight: 600;
        }}
        .kpi-icon-box {{
            width: 34px;
            height: 34px;
            border-radius: 8px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: 800;
            font-size: 0.95rem;
            color: #FFFFFF;
            flex-shrink: 0;
        }}
        .kpi-icon-navy {{ background: #0F2D63; }}
        .kpi-icon-green {{ background: #16A34A; }}
        .kpi-icon-red {{ background: #DC2626; }}
        .kpi-icon-slate {{ background: #64748B; }}
        .kpi-icon-gold {{ background: #D97706; }}

        /* Tarjetas de Departamento (AyT, CT, MEI) */
        .dept-pill {{
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.72rem;
            font-weight: 800;
            color: #FFFFFF;
            margin-right: 6px;
        }}
        .dept-ayt {{ background: #B91C1C; }}
        .dept-ct {{ background: #0F4C81; }}
        .dept-mei {{ background: #D97706; }}

        /* Mini tarjetas de Logros y Brechas estilo Lámina 01 */
        .panel-box-green {{
            background: rgba(240, 253, 244, 0.75);
            border: 1px solid #BBF7D0;
            border-radius: 12px;
            padding: 10px 12px;
        }}
        .panel-box-red {{
            background: rgba(254, 242, 242, 0.75);
            border: 1px solid #FECACA;
            border-radius: 12px;
            padding: 10px 12px;
        }}
        .panel-title-green {{
            color: #15803D;
            font-size: 0.78rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 6px;
        }}
        .panel-title-red {{
            color: #B91C1C;
            font-size: 0.78rem;
            font-weight: 800;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            margin-bottom: 6px;
        }}

        /* Tarjetas por indicador en vista departamental */
        .ind-mini-header {{
            background-color: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 10px;
            padding: 10px 14px;
            margin-bottom: 8px;
        }}
        .ind-badge {{
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 700;
        }}
        .ind-badge.cumple {{ background: #DCFCE7; color: #15803D; }}
        .ind-badge.fuera {{ background: #FEE2E2; color: #B91C1C; }}
        .ind-badge.pendiente {{ background: #E2E8F0; color: #334155; }}

        /* Pie de lámina estilo Polar */
        .polar-footer {{
            margin-top: 8px;
            padding-top: 6px;
            border-top: 1px solid #CBD5E1;
            display: flex;
            justify-content: space-between;
            font-size: 0.75rem;
            color: #475569;
            font-weight: 600;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_polar_banner(
    title: str,
    subtitle: str,
    period_str: str,
    updated_str: str = "",
    badge_text: str = "OPERACIONES LOGÍSTICAS · GESTIÓN OPERATIVA",
    slide_label: str = "Lámina 01 / 05",
) -> None:
    right_sub = f"Act.: {updated_str}" if updated_str else slide_label
    st.markdown(
        f"""
        <div class="polar-banner">
            <div>
                <div>
                    <span class="polar-pill-tag">{badge_text}</span>
                    <span class="polar-sub-tag">{slide_label}</span>
                </div>
                <h1 class="polar-title">{title}</h1>
                <div class="polar-subtitle">{subtitle}</div>
            </div>
            <div class="polar-right-badge">
                <div class="polar-right-year">EJERCICIO 2026–2027</div>
                <div class="polar-right-period">{period_str} · {right_sub}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_header(title: str, subtitle: str) -> None:
    render_polar_banner(
        title=title,
        subtitle=subtitle,
        period_str="Año Fiscal 2026–2027",
        slide_label="Gestión Operativa",
    )


def render_kpi_card(
    label: str,
    value: str,
    subtitle: str = "",
    variant: str = "",
    icon_text: str = "•",
) -> None:
    cls = f"kpi-card {variant}".strip()
    icon_cls = (
        "kpi-icon-green"
        if variant == "cumple"
        else (
            "kpi-icon-red"
            if variant == "fuera"
            else (
                "kpi-icon-slate"
                if variant == "pendiente"
                else ("kpi-icon-gold" if variant == "info" else "kpi-icon-navy")
            )
        )
    )
    st.markdown(
        f"""
        <div class="{cls}">
            <div>
                <div class="kpi-label">{label}</div>
                <div class="kpi-value">{value}</div>
                <div class="kpi-sub">{subtitle}</div>
            </div>
            <div class="kpi-icon-box {icon_cls}">{icon_text}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_row(kpis: dict) -> None:
    """Renderiza las 5 tarjetas KPI principales con iconografía ejecutiva."""
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card(
            "Total de registros",
            f"{kpis['total_registros']:,}",
            f"Evaluables: {kpis['evaluables']:,}",
            icon_text="Σ",
        )
    with c2:
        render_kpi_card(
            "Registros que cumplen",
            f"{kpis['cumplen']:,}",
            "Dentro de meta",
            variant="cumple",
            icon_text="✓",
        )
    with c3:
        render_kpi_card(
            "Registros fuera de meta",
            f"{kpis['fuera_de_meta']:,}",
            f"Alerta: {kpis['alerta']} · Crítico: {kpis['critico']}",
            variant="fuera",
            icon_text="!",
        )
    with c4:
        render_kpi_card(
            "Registros pendientes",
            f"{kpis['pendientes']:,}",
            f"Sin real: {kpis['sin_real']} · Sin meta: {kpis['sin_meta'] + kpis['sin_datos']}",
            variant="pendiente",
            icon_text="◷",
        )
    with c5:
        tasa = (
            f"{kpis['tasa_cumplimiento_pct']:.1f}%"
            if kpis["tasa_cumplimiento_pct"] is not None
            else "Sin evaluables"
        )
        denom = f"{kpis['cumplen']} / {kpis['evaluables']} evaluables"
        render_kpi_card(
            "% Cumplimiento (Eval.)",
            tasa,
            denom,
            variant="info",
            icon_text="★",
        )


def render_polar_footer(slide_label: str = "Lámina 01 / 05") -> None:
    st.markdown(
        f"""
        <div class="polar-footer">
            <span>Gerencia de Operaciones Logísticas · Datos Oficiales (BD_Looker_Studio)</span>
            <span>{slide_label}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def format_status_pill(estado: str, subestado: str) -> str:
    if estado == "Cumple":
        return "✓ En Meta"
    if subestado == "Alerta":
        return "⚠ Alerta"
    if estado == "Fuera de meta":
        return "✗ Brecha"
    return "◷ Pendiente"


def format_records_for_display(df: pd.DataFrame) -> pd.DataFrame:
    """Prepara una tabla legible con formato de fecha, criterio ↑/↓ y valores según unidad."""
    if df.empty:
        return pd.DataFrame(
            columns=[
                "Departamento",
                "Indicador",
                "Criterio",
                "Fecha",
                "Semana",
                "Mes",
                "UM",
                "Meta",
                "Real",
                "Diferencia",
                "Estado",
            ]
        )

    out = pd.DataFrame()
    out["Departamento"] = df["Departamento"]
    out["Indicador"] = df["Indicador"]
    out["Criterio"] = ["↑ Directo" if t == "Directo" else "↓ Indirecto" for t in df["Tipo_Indicador"]]
    out["Fecha"] = df["Fecha_Inicio"].dt.strftime("%Y-%m-%d")
    out["Semana"] = df["Semana_Etiqueta"]
    out["Mes"] = df["Mes"]
    out["UM"] = df["Unidad"]
    out["Meta"] = [format_value(m, u) for m, u in zip(df["Meta"], df["Unidad"])]
    out["Real"] = [format_value(r, u) for r, u in zip(df["Real"], df["Unidad"])]
    out["Diferencia"] = [format_diff(d, u) for d, u in zip(df["diferencia"], df["Unidad"])]
    out["Estado"] = [format_status_pill(e, s) for e, s in zip(df["estado"], df["subestado"])]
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
