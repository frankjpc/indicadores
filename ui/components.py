"""Sistema de Diseño Empresas Polar: tokens CSS, banner compacto, KPIs, tarjetas y empty states."""
from __future__ import annotations

import base64
import datetime as dt
import html
from pathlib import Path
from typing import Optional

import streamlit as st

from src.rules import ESTADO_EN_META, ESTADO_FUERA

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_POLAR_LOGO_PATH = PROJECT_ROOT / "assets" / "logo_polar.png"


def get_default_logo_data_uri() -> str:
    """Devuelve el logo oficial de Empresas Polar en Data URI Base64 si existe en assets/."""
    if DEFAULT_POLAR_LOGO_PATH.exists():
        b64 = base64.b64encode(DEFAULT_POLAR_LOGO_PATH.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    return ""


def inject_corporate_css() -> None:
    """Inyecta el sistema de diseño Empresas Polar con tokens :root y micro-interacciones Emil Kowalski."""
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');

        :root {
            --polar-navy: #0A2463;
            --polar-navy-deep: #061844;
            --polar-sky: #00A6FB;
            --polar-sky-soft: #E0F4FF;
            --polar-white: #FFFFFF;
            --polar-bg: #F4F7FA;
            --polar-silver: #D5DDE8;
            --polar-metal: #94A3B8;
            --polar-divider: #E2E8F0;
            --polar-ink: #0F172A;
            --polar-muted: #475569;
            --status-ok: #0F9D6E;
            --status-ok-bg: #ECFDF5;
            --status-fail: #D92D4B;
            --status-fail-bg: #FFF1F2;
            --status-pend: #64748B;
            --status-pend-bg: #F1F5F9;
            --ease-out-expo: cubic-bezier(0.22, 1, 0.36, 1);
            --radius-card: 12px;
            --radius-ctrl: 8px;
            --shadow-xs: 0 1px 2px rgba(6, 24, 68, 0.04);
            --shadow-sm: 0 4px 12px rgba(6, 24, 68, 0.06), 0 1px 2px rgba(6, 24, 68, 0.04);
            --shadow-md: 0 10px 26px rgba(6, 24, 68, 0.10), 0 2px 6px rgba(6, 24, 68, 0.05);
        }

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
            color: var(--polar-ink);
        }

        h1, h2, h3, h4, h5, h6, .polar-banner-title {
            font-family: 'Plus Jakarta Sans', 'Inter', sans-serif !important;
            letter-spacing: -0.015em;
        }

        /* Ocultar botón Deploy de Streamlit para apariencia 100% corporativa */
        [data-testid="stAppDeployButton"], #MainMenu {
            display: none !important;
        }
        header[data-testid="stHeader"] {
            background: transparent !important;
        }

        .block-container {
            padding-top: 3.4rem !important;
            padding-bottom: 1.8rem !important;
            max-width: 1560px !important;
        }

        /* Tabular nums en todas las cifras, KPIs y tablas */
        .kpi-value, .dept-pct, .metric-num, [data-testid="stDataFrame"], td, th {
            font-variant-numeric: tabular-nums !important;
        }

        /* Tarjetas nativas st.container(border=True) estilizadas */
        [data-testid="stVerticalBlockBorderWrapper"] {
            background: var(--polar-white) !important;
            border: 1px solid var(--polar-silver) !important;
            border-radius: var(--radius-card) !important;
            box-shadow: var(--shadow-xs) !important;
            transition: border-color 180ms var(--ease-out-expo), box-shadow 180ms var(--ease-out-expo) !important;
        }
        [data-testid="stVerticalBlockBorderWrapper"]:hover {
            border-color: #BCC8DA !important;
            box-shadow: var(--shadow-sm) !important;
        }

        /* Sidebar corporativa Polar (100% visible en 1366x768 sin scroll) */
        section[data-testid="stSidebar"] {
            background: var(--polar-white) !important;
            border-right: 1px solid var(--polar-silver) !important;
        }
        [data-testid="stSidebar"] > div:first-child {
            height: 100dvh;
            overflow: hidden;
        }
        @media (max-height: 560px) {
            [data-testid="stSidebar"] > div:first-child {
                overflow-y: auto;
            }
        }
        [data-testid="stSidebar"] [data-testid="stSidebarHeader"] {
            height: 2.0rem !important;
            padding: 0.35rem 0.9rem 0 0.9rem !important;
        }
        [data-testid="stSidebarContent"],
        [data-testid="stSidebarUserContent"] {
            padding-top: 0.9rem !important;
            padding-bottom: 0.9rem !important;
            padding-left: 0.95rem !important;
            padding-right: 0.95rem !important;
        }
        [data-testid="stSidebar"] [data-testid="stVerticalBlock"] {
            gap: 0.45rem !important;
        }
        [data-testid="stSidebar"] hr {
            margin: 0.55rem 0 !important;
            border-color: #E2E8F0 !important;
        }
        [data-testid="stSidebar"] .stButton > button,
        [data-testid="stSidebar"] .stDownloadButton > button {
            padding: 0.32rem 0.6rem !important;
            min-height: 2.3rem !important;
            font-size: 0.80rem !important;
            border: 1px solid #D5DDE8 !important;
            background: #FFFFFF !important;
            color: #0A2463 !important;
        }
        [data-testid="stSidebar"] .stButton > button:hover,
        [data-testid="stSidebar"] .stDownloadButton > button:hover {
            border-color: #00A6FB !important;
            background: #F4F7FA !important;
        }
        [data-testid="stSidebar"] .stRadio > label {
            font-size: 0.70rem !important;
            font-weight: 700 !important;
            text-transform: uppercase !important;
            letter-spacing: 0.08em !important;
            color: var(--polar-metal) !important;
            margin-bottom: 2px !important;
        }
        [data-testid="stSidebar"] .stRadio div[role="radiogroup"] {
            gap: 4px !important;
        }
        [data-testid="stSidebar"] div[data-testid="stRadio"] [data-baseweb="radio"],
        section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] > label {
            background: transparent !important;
            border-radius: 8px !important;
            padding: 0.5rem 0.75rem !important;
            border-left: 3px solid transparent !important;
            transition: all 180ms var(--ease-out-expo) !important;
            margin: 0 !important;
            width: 100% !important;
        }
        [data-testid="stSidebar"] div[data-testid="stRadio"] [data-baseweb="radio"] > div:first-child,
        section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] > label > div:first-child {
            display: none !important;
        }
        [data-testid="stSidebar"] div[data-testid="stRadio"] [data-baseweb="radio"]:hover,
        section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] > label:hover {
            background: #F4F7FA !important;
            transform: translateX(2px);
        }
        [data-testid="stSidebar"] div[data-testid="stRadio"] [data-baseweb="radio"]:has(input:checked),
        section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] > label:has(input:checked) {
            background: #E0F4FF !important;
            border-left: 3px solid #00A6FB !important;
        }
        [data-testid="stSidebar"] div[data-testid="stRadio"] [data-baseweb="radio"]:has(input:checked) p,
        section[data-testid="stSidebar"] .stRadio div[role="radiogroup"] > label:has(input:checked) p {
            color: #0A2463 !important;
            font-weight: 600 !important;
        }

        /* Botones táctiles (Emil Kowalski) */
        .stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
            border-radius: var(--radius-ctrl) !important;
            font-weight: 600 !important;
            font-size: 0.85rem !important;
            border: 1px solid var(--polar-silver) !important;
            transition: all 180ms var(--ease-out-expo) !important;
        }
        .stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover {
            transform: translateY(-1px);
            border-color: var(--polar-sky) !important;
            box-shadow: 0 4px 10px rgba(0, 166, 251, 0.14) !important;
        }
        .stButton > button:active, .stDownloadButton > button:active, .stFormSubmitButton > button:active {
            transform: scale(0.985) translateY(0px);
        }
        .stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
            background: linear-gradient(135deg, var(--polar-navy) 0%, #10368A 100%) !important;
            border-color: var(--polar-navy) !important;
            color: #FFFFFF !important;
        }
        .stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
            background: linear-gradient(135deg, var(--polar-navy-deep) 0%, var(--polar-navy) 100%) !important;
            box-shadow: 0 6px 14px rgba(10, 36, 99, 0.25) !important;
        }

        /* Inputs y Selectbox con foco Azul Celeste Polar */
        div[data-baseweb="select"] > div, input, textarea {
            border-radius: var(--radius-ctrl) !important;
            border-color: var(--polar-silver) !important;
            transition: border-color 180ms var(--ease-out-expo), box-shadow 180ms var(--ease-out-expo) !important;
        }
        div[data-baseweb="select"] > div:focus-within, input:focus, textarea:focus {
            border-color: var(--polar-sky) !important;
            box-shadow: 0 0 0 3px rgba(0, 166, 251, 0.16) !important;
        }

        /* Pestañas (Tabs) modernas en Panel Admin con indicador Azul Celeste */
        .stTabs [data-baseweb="tab-list"] {
            gap: 6px;
            background: var(--polar-white);
            padding: 5px;
            border-radius: 10px;
            border: 1px solid var(--polar-silver);
            margin-bottom: 14px;
        }
        .stTabs [data-baseweb="tab"] {
            border-radius: 7px !important;
            padding: 8px 16px !important;
            font-weight: 600 !important;
            font-size: 0.86rem !important;
            color: var(--polar-muted) !important;
            transition: all 180ms var(--ease-out-expo) !important;
        }
        .stTabs [aria-selected="true"] {
            background: var(--polar-sky-soft) !important;
            color: var(--polar-navy) !important;
            font-weight: 700 !important;
        }
        .stTabs [data-baseweb="tab-highlight"] {
            background-color: var(--polar-sky) !important;
            height: 3px !important;
            border-radius: 3px !important;
        }

        /* Banner superior compacto Empresas Polar (~35% más compacto, línea inferior celeste) */
        .polar-banner {
            position: relative;
            overflow: hidden;
            background: linear-gradient(110deg, var(--polar-navy-deep) 0%, var(--polar-navy) 68%, #123785 100%);
            border-bottom: 3px solid var(--polar-sky);
            border-radius: 14px;
            padding: 16px 24px;
            color: var(--polar-white);
            margin-bottom: 14px;
            box-shadow: 0 8px 22px rgba(6, 24, 68, 0.16);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
        }
        .polar-banner::after {
            content: "";
            position: absolute;
            right: -60px;
            top: -70px;
            width: 240px;
            height: 240px;
            background: radial-gradient(circle, rgba(0, 166, 251, 0.24) 0%, rgba(213, 221, 232, 0.05) 50%, transparent 72%);
            pointer-events: none;
        }
        .polar-banner-brand {
            display: flex;
            align-items: center;
            gap: 14px;
            z-index: 1;
        }
        .polar-banner-logo {
            height: 44px;
            width: auto;
            border-radius: 8px;
            border: 1px solid rgba(255, 255, 255, 0.18);
            box-shadow: 0 2px 8px rgba(0, 0, 0, 0.18);
        }
        .polar-banner-title {
            font-size: 1.52rem;
            font-weight: 800;
            color: #FFFFFF;
            margin: 0;
            line-height: 1.15;
        }
        .polar-banner-sub {
            font-size: 0.86rem;
            color: #CBD5E1;
            margin-top: 3px;
            font-weight: 500;
        }
        .polar-banner-badge {
            z-index: 1;
            background: rgba(255, 255, 255, 0.10);
            border: 1px solid rgba(0, 166, 251, 0.40);
            color: #E0F4FF;
            padding: 6px 14px;
            border-radius: 999px;
            font-size: 0.80rem;
            font-weight: 600;
            letter-spacing: 0.01em;
            backdrop-filter: blur(6px);
        }

        /* Tarjetas KPI ejecutivas */
        .kpi-card {
            background: var(--polar-white);
            border: 1px solid var(--polar-silver);
            border-radius: var(--radius-card);
            padding: 15px 18px;
            box-shadow: var(--shadow-xs);
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            transition: all 180ms var(--ease-out-expo);
            position: relative;
            overflow: hidden;
        }
        .kpi-card::before {
            content: "";
            position: absolute;
            left: 0;
            top: 0;
            bottom: 0;
            width: 4px;
            background: var(--polar-navy);
        }
        .kpi-card.sky::before { background: var(--polar-sky); }
        .kpi-card.green::before { background: var(--status-ok); }
        .kpi-card.red::before { background: var(--status-fail); }
        .kpi-card.slate::before { background: var(--status-pend); }
        .kpi-card:hover {
            transform: translateY(-2px);
            box-shadow: var(--shadow-sm);
            border-color: #BCC8DA;
        }
        .kpi-label {
            font-size: 0.72rem;
            font-weight: 700;
            text-transform: uppercase;
            letter-spacing: 0.06em;
            color: var(--polar-muted);
            margin-bottom: 4px;
        }
        .kpi-value {
            font-size: 1.82rem;
            font-weight: 800;
            color: var(--polar-navy);
            line-height: 1.1;
        }
        .kpi-sub {
            font-size: 0.77rem;
            color: var(--polar-metal);
            margin-top: 4px;
            font-weight: 500;
        }
        .kpi-icon {
            width: 42px;
            height: 42px;
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.15rem;
            font-weight: 800;
            flex-shrink: 0;
            background: var(--polar-sky-soft);
            color: var(--polar-navy);
        }
        .kpi-card.green .kpi-icon { background: var(--status-ok-bg); color: var(--status-ok); }
        .kpi-card.red .kpi-icon { background: var(--status-fail-bg); color: var(--status-fail); }
        .kpi-card.slate .kpi-icon { background: var(--status-pend-bg); color: var(--status-pend); }

        /* Tarjetas de Coordinación con barra de progreso animada */
        .coord-card {
            background: var(--polar-white);
            border: 1px solid var(--polar-silver);
            border-radius: var(--radius-card);
            padding: 16px 18px 12px 18px;
            box-shadow: var(--shadow-xs);
            transition: all 180ms var(--ease-out-expo);
            margin-bottom: 6px;
        }
        .coord-card:hover {
            transform: translateY(-2px);
            box-shadow: var(--shadow-sm);
            border-color: var(--polar-sky);
        }
        .coord-top {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 8px;
        }
        .coord-pill {
            background: var(--polar-navy);
            color: #FFFFFF;
            font-weight: 800;
            font-size: 0.74rem;
            letter-spacing: 0.05em;
            padding: 3px 10px;
            border-radius: 999px;
        }
        .coord-pct {
            font-size: 1.48rem;
            font-weight: 800;
            color: var(--polar-navy);
            font-variant-numeric: tabular-nums;
        }
        .coord-name {
            font-size: 0.92rem;
            font-weight: 700;
            color: var(--polar-ink);
            margin-bottom: 10px;
            min-height: 22px;
        }
        .coord-bar-track {
            position: relative;
            width: 100%;
            height: 8px;
            background: #E8EEF5;
            border-radius: 999px;
            overflow: hidden;
            margin-bottom: 10px;
        }
        .coord-bar-fill {
            height: 100%;
            border-radius: 999px;
            transition: width 420ms var(--ease-out-expo);
        }
        .coord-chips {
            display: flex;
            gap: 6px;
            flex-wrap: wrap;
        }
        .coord-chip {
            font-size: 0.73rem;
            font-weight: 600;
            padding: 2px 8px;
            border-radius: 6px;
            font-variant-numeric: tabular-nums;
        }
        .chip-ok { background: var(--status-ok-bg); color: var(--status-ok); }
        .chip-fail { background: var(--status-fail-bg); color: var(--status-fail); }
        .chip-pend { background: var(--status-pend-bg); color: var(--status-pend); }

        /* Filas de Alertas Prioritarias */
        .alert-row {
            background: #FAFCFF;
            border: 1px solid var(--polar-divider);
            border-left: 3px solid var(--status-fail);
            border-radius: 10px;
            padding: 10px 12px;
            margin-bottom: 6px;
            transition: all 180ms var(--ease-out-expo);
        }
        .alert-row:hover {
            background: #FFFFFF;
            border-color: var(--polar-silver);
            box-shadow: var(--shadow-xs);
        }
        .alert-coord-pill {
            display: inline-block;
            background: var(--polar-sky-soft);
            color: var(--polar-navy);
            font-size: 0.70rem;
            font-weight: 800;
            padding: 1px 7px;
            border-radius: 5px;
            margin-right: 6px;
        }
        .alert-gap-pill {
            display: inline-block;
            background: var(--status-fail-bg);
            color: var(--status-fail);
            font-size: 0.73rem;
            font-weight: 700;
            padding: 1px 7px;
            border-radius: 999px;
            font-variant-numeric: tabular-nums;
        }

        /* Pills de estado y ficha técnica */
        .status-pill {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 700;
        }
        .status-en-meta { background: var(--status-ok-bg); color: var(--status-ok); }
        .status-fuera { background: var(--status-fail-bg); color: var(--status-fail); }
        .status-pendiente { background: var(--status-pend-bg); color: var(--status-pend); }

        .meta-box {
            background: var(--polar-white);
            border: 1px solid var(--polar-silver);
            border-left: 4px solid var(--polar-sky);
            border-radius: var(--radius-card);
            padding: 14px 18px;
            margin-bottom: 12px;
            box-shadow: var(--shadow-xs);
        }

        /* Empty State elegante para indicadores pendientes */
        .empty-state-card {
            background: #FAFCFF;
            border: 1.5px dashed var(--polar-silver);
            border-radius: var(--radius-card);
            padding: 28px 24px;
            text-align: center;
            margin: 10px 0 14px 0;
        }
        .empty-state-icon {
            width: 48px;
            height: 48px;
            margin: 0 auto 10px auto;
            border-radius: 12px;
            background: var(--polar-sky-soft);
            color: var(--polar-navy);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.35rem;
        }
        .empty-state-title {
            font-size: 1.0rem;
            font-weight: 700;
            color: var(--polar-navy);
            margin-bottom: 4px;
        }
        .empty-state-desc {
            font-size: 0.85rem;
            color: var(--polar-muted);
            max-width: 520px;
            margin: 0 auto;
        }

        /* Pie de página discreto */
        .polar-footer {
            margin-top: 22px;
            padding-top: 12px;
            border-top: 1px solid var(--polar-divider);
            display: flex;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 8px;
            font-size: 0.77rem;
            color: var(--polar-metal);
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_polar_banner(
    title: str,
    subtitle: str,
    ejercicio: str,
    periodo_label: str = "",
    dept_label: str = "",
    organizacion: str = "Gerencia de Operaciones Logísticas | Planta San Joaquín",
    logo_base64: str = "",
    show_badge: bool = True,
) -> None:
    """Renderiza el banner corporativo compacto Empresas Polar con logo y acento celeste."""
    _ = (periodo_label, dept_label, organizacion)
    effective_logo = logo_base64 or get_default_logo_data_uri()
    logo_html = (
        f'<img src="{effective_logo}" alt="Empresas Polar" class="polar-banner-logo" />'
        if effective_logo
        else ""
    )
    now_str = dt.datetime.now().strftime("%d/%m/%Y")
    badge_html = (
        f'<span class="polar-banner-badge">Ejercicio {html.escape(ejercicio)} · Act. {now_str}</span>'
        if show_badge and ejercicio
        else ""
    )
    st.html(
        f'<div class="polar-banner">'
        f'<div class="polar-banner-brand">'
        f"{logo_html}"
        f"<div>"
        f'<div class="polar-banner-title">{html.escape(title)}</div>'
        f'<div class="polar-banner-sub">{html.escape(subtitle)}</div>'
        f"</div>"
        f"</div>"
        f"{badge_html}"
        f"</div>"
    )


def render_kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    tone: str = "navy",
    icon: str = "•",
) -> None:
    """Renderiza una tarjeta KPI ejecutiva con tipografía tabular y acento lateral."""
    tone_cls = tone if tone in {"sky", "green", "red", "slate"} else ""
    st.html(
        f'<div class="kpi-card {tone_cls}">'
        f"<div>"
        f'<div class="kpi-label">{html.escape(label)}</div>'
        f'<div class="kpi-value">{html.escape(value)}</div>'
        f'<div class="kpi-sub">{html.escape(subtext)}</div>'
        f"</div>"
        f'<div class="kpi-icon">{html.escape(icon)}</div>'
        f"</div>"
    )


def render_empty_state(title: str, description: str, icon: str = "◷") -> None:
    """Renderiza un estado vacío diseñado (empty state) para indicadores sin datos en el corte."""
    st.html(
        f'<div class="empty-state-card">'
        f'<div class="empty-state-icon">{html.escape(icon)}</div>'
        f'<div class="empty-state-title">{html.escape(title)}</div>'
        f'<div class="empty-state-desc">{html.escape(description)}</div>'
        f"</div>"
    )


def status_badge_html(estado: str) -> str:
    """Retorna un badge HTML armonizado para el estado del indicador."""
    if estado == ESTADO_EN_META:
        return '<span class="status-pill status-en-meta">En Meta</span>'
    if estado == ESTADO_FUERA:
        return '<span class="status-pill status-fuera">Fuera de Meta</span>'
    return '<span class="status-pill status-pendiente">Pendiente / Sin Datos</span>'


def render_polar_footer(source_name: str, ejercicio: str) -> None:
    """Renderiza el pie de página corporativo discreto."""
    st.html(
        f'<div class="polar-footer">'
        f"<span>Empresas Polar · Gerencia de Operaciones Logísticas · Planta San Joaquín</span>"
        f"<span>Ejercicio Fiscal {html.escape(ejercicio)} (Oct – Sep) · Fuente: {html.escape(source_name)}</span>"
        f"</div>"
    )
