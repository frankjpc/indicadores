"""Fondos visuales vectoriales discretos por operación y departamento."""

from __future__ import annotations

import urllib.parse

# Ilustraciones SVG discretas (sin fotos ficticias) en trazo corporativo muy suave.
_SVG_GENERAL = """<svg xmlns="http://www.w3.org/2000/svg" width="900" height="520" viewBox="0 0 900 520" fill="none">
  <g opacity="0.065" stroke="#1B365D" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <path d="M40 420 H860" stroke-dasharray="10 10"/>
    <circle cx="150" cy="140" r="34"/>
    <circle cx="450" cy="95" r="28"/>
    <circle cx="740" cy="150" r="34"/>
    <path d="M184 135 L422 100 M478 100 L706 145"/>
    <rect x="110" y="320" width="160" height="75" rx="8"/>
    <rect x="270" y="345" width="58" height="50" rx="6"/>
    <circle cx="155" cy="405" r="16"/>
    <circle cx="295" cy="405" r="16"/>
    <rect x="610" y="290" width="170" height="105" rx="6"/>
    <path d="M610 330 H780 M665 290 V395 M725 290 V395"/>
  </g>
</svg>"""

_SVG_AYT = """<svg xmlns="http://www.w3.org/2000/svg" width="900" height="520" viewBox="0 0 900 520" fill="none">
  <g opacity="0.07" stroke="#0F4C81" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">
    <path d="M30 430 H870" stroke-dasharray="12 10"/>
    <rect x="90" y="290" width="220" height="105" rx="10"/>
    <path d="M310 325 H380 L405 360 V395 H310 Z"/>
    <circle cx="150" cy="408" r="20"/>
    <circle cx="265" cy="408" r="20"/>
    <circle cx="365" cy="408" r="20"/>
    <path d="M490 160 C560 90, 670 90, 740 160"/>
    <circle cx="490" cy="160" r="10"/>
    <circle cx="740" cy="160" r="10"/>
    <rect x="575" y="290" width="180" height="88" rx="8"/>
    <path d="M755 320 H810 L830 350 V378 H755 Z"/>
    <circle cx="625" cy="390" r="17"/>
    <circle cx="790" cy="390" r="17"/>
  </g>
</svg>"""

_SVG_CT = """<svg xmlns="http://www.w3.org/2000/svg" width="900" height="520" viewBox="0 0 900 520" fill="none">
  <g opacity="0.07" stroke="#1B365D" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <circle cx="190" cy="250" r="65"/>
    <circle cx="450" cy="170" r="55"/>
    <circle cx="710" cy="260" r="65"/>
    <path d="M250 225 L398 185 M502 185 L650 235"/>
    <path d="M160 250 H220 M190 220 V280"/>
    <rect x="380" y="320" width="140" height="90" rx="10"/>
    <path d="M405 350 H495 M405 375 H470"/>
    <path d="M90 435 H810" stroke-dasharray="8 8"/>
  </g>
</svg>"""

_SVG_MEI = """<svg xmlns="http://www.w3.org/2000/svg" width="900" height="520" viewBox="0 0 900 520" fill="none">
  <g opacity="0.07" stroke="#0369A1" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
    <path d="M110 190 L260 120 L410 190 V400 H110 Z"/>
    <rect x="155" y="245" width="90" height="70" rx="4"/>
    <rect x="275" y="245" width="90" height="70" rx="4"/>
    <rect x="155" y="330" width="210" height="50" rx="4"/>
    <rect x="520" y="210" width="260" height="190" rx="6"/>
    <path d="M520 270 H780 M520 335 H780 M605 210 V400 M695 210 V400"/>
    <path d="M70 430 H830" stroke-dasharray="8 8"/>
  </g>
</svg>"""


def _svg_data_uri(svg: str) -> str:
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg.strip())


def get_department_background_css(department_name: str | None) -> str:
    """Devuelve CSS de fondo discreto con capa translúcida según el departamento activo."""
    dept = (department_name or "Todos").lower()
    if "abastecimiento" in dept or "ayt" in dept:
        svg = _SVG_AYT
        tint = "rgba(248, 250, 252, 0.90)"
        accent = "#B91C1C"
    elif "coordinación" in dept or "operaciones" in dept or "logística" in dept or "ct" in dept or "col" in dept:
        svg = _SVG_CT
        tint = "rgba(244, 247, 251, 0.90)"
        accent = "#0F4C81"
    elif "materiales" in dept or "mei" in dept:
        svg = _SVG_MEI
        tint = "rgba(243, 248, 252, 0.90)"
        accent = "#0369A1"
    else:
        svg = _SVG_GENERAL
        tint = "rgba(244, 246, 249, 0.91)"
        accent = "#1B365D"

    uri = _svg_data_uri(svg)
    return f"""
    <style>
    .stApp, [data-testid="stAppViewContainer"] {{
        background-color: #F4F6F9;
        background-image: linear-gradient({tint}, {tint}), url("{uri}");
        background-repeat: no-repeat, no-repeat;
        background-position: center, right bottom;
        background-size: cover, 72% auto;
        background-attachment: fixed;
    }}
    .tv-header-accent {{
        border-left: 6px solid {accent} !important;
    }}
    </style>
    """


def inject_department_background(department_name: str | None) -> None:
    """Inyecta el CSS de fondo discreto según el departamento activo."""
    import streamlit as st

    st.markdown(get_department_background_css(department_name), unsafe_allow_html=True)

