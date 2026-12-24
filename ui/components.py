"""Componentes visuales corporativos reutilizables (identidad Polar Navy/Gold)."""
from __future__ import annotations

import datetime as dt
import html
from typing import Any, Optional

import streamlit as st

from src.rules import ESTADO_EN_META, ESTADO_FUERA, ESTADO_PENDIENTE


def inject_corporate_css() -> None:
    """Inyecta estilos corporativos limpios y de alto contraste sobre el tema claro."""
    st.markdown(
        """
        <style>
        /* Contenedor principal equilibrado para TV 16:9 y PC */
        .block-container {
            padding-top: 2.8rem !important;
            padding-bottom: 1.6rem !important;
            max-width: 1600px !important;
        }
        /* Banner corporativo superior de alto impacto */
        .polar-banner {
            background: linear-gradient(105deg, #0B2559 0%, #163B82 65%, #1E4A9E 100%);
            border-bottom: 5px solid #F59E0B;
            border-radius: 14px;
            padding: 26px 32px;
            min-height: 118px;
            color: #FFFFFF;
            margin-top: 4px;
            margin-bottom: 16px;
            box-shadow: 0 6px 20px rgba(11, 37, 89, 0.18);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
        }
        .polar-banner-kicker {
            font-size: 0.80rem;
            font-weight: 800;
            letter-spacing: 0.10em;
            text-transform: uppercase;
            color: #FCD34D;
            margin-bottom: 6px;
        }
        .polar-banner-title {
            font-size: 1.95rem;
            font-weight: 800;
            color: #FFFFFF;
            margin: 0;
            line-height: 1.18;
            letter-spacing: -0.01em;
        }
        .polar-banner-sub {
            font-size: 0.96rem;
            color: #DBEAFE;
            margin-top: 6px;
        }
        .polar-banner-badges {
            display: flex;
            gap: 10px;
            flex-wrap: wrap;
            align-items: center;
        }
        .polar-badge {
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(255, 255, 255, 0.26);
            color: #F8FAFC;
            padding: 7px 14px;
            border-radius: 999px;
            font-size: 0.84rem;
            font-weight: 600;
        }
        /* Tarjetas KPI */
        .kpi-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-top: 4px solid #0B2559;
            border-radius: 10px;
            padding: 13px 16px;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
            height: 100%;
        }
        .kpi-card.green { border-top-color: #10B981; }
        .kpi-card.red { border-top-color: #EF4444; }
        .kpi-card.gold { border-top-color: #F59E0B; }
        .kpi-card.slate { border-top-color: #64748B; }
        .kpi-label {
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: #64748B;
            margin-bottom: 4px;
        }
        .kpi-value {
            font-size: 1.75rem;
            font-weight: 800;
            color: #0F172A;
            line-height: 1.15;
        }
        .kpi-sub {
            font-size: 0.78rem;
            color: #475569;
            margin-top: 4px;
        }
        /* Tarjetas de departamento */
        .dept-card {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 5px solid #0B2559;
            border-radius: 10px;
            padding: 12px 14px;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
            margin-bottom: 6px;
        }
        .dept-card-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 6px;
        }
        .dept-code-pill {
            background: #EFF6FF;
            color: #0B2559;
            font-weight: 800;
            font-size: 0.75rem;
            padding: 2px 8px;
            border-radius: 6px;
            border: 1px solid #BFDBFE;
        }
        .dept-pct {
            font-size: 1.2rem;
            font-weight: 800;
            color: #0F172A;
        }
        .dept-name {
            font-size: 0.88rem;
            font-weight: 700;
            color: #1E293B;
            margin-bottom: 4px;
        }
        .dept-meta {
            font-size: 0.77rem;
            color: #64748B;
        }
        /* Pills de estado */
        .status-pill {
            display: inline-block;
            padding: 2px 9px;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 700;
        }
        .status-en-meta { background: #DCFCE7; color: #166534; }
        .status-fuera { background: #FEE2E2; color: #991B1B; }
        .status-pendiente { background: #F1F5F9; color: #475569; }
        /* Ficha técnica de indicador */
        .meta-box {
            background: #FFFFFF;
            border: 1px solid #E2E8F0;
            border-left: 4px solid #F59E0B;
            border-radius: 10px;
            padding: 12px 16px;
            margin-bottom: 12px;
        }
        /* Pie de página discreto */
        .polar-footer {
            margin-top: 22px;
            padding-top: 10px;
            border-top: 1px solid #E2E8F0;
            display: flex;
            justify-content: space-between;
            font-size: 0.78rem;
            color: #64748B;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_polar_banner(
    title: str,
    subtitle: str,
    ejercicio: str,
    periodo_label: str,
    dept_label: str,
    organizacion: str = "Gerencia de Operaciones Logísticas",
    logo_base64: str = "",
) -> None:
    """Renderiza el encabezado corporativo superior con soporte de organización y logo."""
    now_str = dt.datetime.now().strftime("%d/%m/%Y")
    logo_html = (
        f'<img src="{logo_base64}" alt="Logo" '
        f'style="height:54px;max-width:140px;object-fit:contain;border-radius:8px;'
        f'background:rgba(255,255,255,0.94);padding:4px 8px;margin-right:14px;" />'
        if logo_base64
        else ""
    )
    st.html(
        f'<div class="polar-banner">'
        f'<div style="display:flex;align-items:center;">'
        f"{logo_html}"
        f"<div>"
        f'<div class="polar-banner-kicker">{html.escape(organizacion)} · Tablero de Gestión Operativa</div>'
        f'<div class="polar-banner-title">{html.escape(title)}</div>'
        f'<div class="polar-banner-sub">{html.escape(subtitle)}</div>'
        f"</div>"
        f"</div>"
        f'<div class="polar-banner-badges">'
        f'<span class="polar-badge">Ejercicio {html.escape(ejercicio)}</span>'
        f'<span class="polar-badge">{html.escape(periodo_label)}</span>'
        f'<span class="polar-badge">{html.escape(dept_label)}</span>'
        f'<span class="polar-badge">Act. {now_str}</span>'
        f"</div>"
        f"</div>"
    )


def render_kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    tone: str = "navy",
) -> None:
    """Renderiza una tarjeta KPI corporativa."""
    tone_cls = tone if tone in {"green", "red", "gold", "slate"} else ""
    st.markdown(
        f"""
        <div class="kpi-card {tone_cls}">
            <div class="kpi-label">{html.escape(label)}</div>
            <div class="kpi-value">{html.escape(value)}</div>
            <div class="kpi-sub">{html.escape(subtext)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def status_badge_html(estado: str) -> str:
    """Retorna un badge HTML limpio para el estado del indicador."""
    if estado == ESTADO_EN_META:
        return '<span class="status-pill status-en-meta">En Meta</span>'
    if estado == ESTADO_FUERA:
        return '<span class="status-pill status-fuera">Fuera de Meta</span>'
    return '<span class="status-pill status-pendiente">Pendiente / Sin Datos</span>'


def render_polar_footer(source_name: str, ejercicio: str) -> None:
    """Renderiza el pie de página informativo."""
    st.markdown(
        f"""
        <div class="polar-footer">
            <span>Operaciones Logísticas · Fuente activa: <strong>{html.escape(source_name)}</strong></span>
            <span>Ejercicio Fiscal {html.escape(ejercicio)} (Octubre – Septiembre)</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
