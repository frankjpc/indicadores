"""Generador de reportes ejecutivos: Resumen visual PNG (Matplotlib) y PDF corporativo (fpdf2)."""
from __future__ import annotations

import datetime as dt
import io
from pathlib import Path
from typing import Any, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import pandas as pd
from fpdf import FPDF

from src.rules import DEPT_ORDER, ESTADO_EN_META, ESTADO_FUERA, format_value

PROJECT_ROOT = Path(__file__).resolve().parent.parent
POLAR_LOGO_PATH = PROJECT_ROOT / "assets" / "logo_polar.png"

# Colores institucionales Empresas Polar
HEX_NAVY = "#0A2463"
HEX_BLUE = "#00A6FB"
HEX_GOLD = "#00A6FB"
HEX_GREEN = "#0F9D6E"
HEX_RED = "#D92D4B"
HEX_SLATE = "#64748B"
HEX_BG = "#F4F7FA"
HEX_BORDER = "#D5DDE8"


def _safe_latin1(text: Any) -> str:
    """Convierte texto a Latin-1 seguro para fuentes estándar de FPDF."""
    s = str(text if text is not None else "")
    replacements = {
        "—": "-",
        "–": "-",
        "•": "-",
        "·": "|",
        "→": "->",
        "…": "...",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "≥": ">=",
        "≤": "<=",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.encode("latin-1", "replace").decode("latin-1")


def build_summary_png(
    snapshot_df: pd.DataFrame,
    dept_df: pd.DataFrame,
    kpis: dict[str, Any],
    ejercicio: str,
    periodo_label: str,
    dept_label: str = "Todas las Coordinaciones",
    prefix: str = "Eval",
) -> bytes:
    """Genera una imagen PNG ejecutiva de alta resolución (180 DPI) lista para incrustar en correos."""
    fig = plt.figure(figsize=(12, 6.8), dpi=180, facecolor="#FFFFFF")

    # 1) Encabezado corporativo Navy + barra dorada
    header_ax = fig.add_axes([0.0, 0.84, 1.0, 0.16])
    header_ax.set_facecolor(HEX_NAVY)
    header_ax.set_xticks([])
    header_ax.set_yticks([])
    for spine in header_ax.spines.values():
        spine.set_visible(False)

    header_ax.text(
        0.03,
        0.64,
        "TABLERO DE INDICADORES — RESUMEN",
        color="#FFFFFF",
        fontsize=15.5,
        fontweight="bold",
        va="center",
    )
    header_ax.text(
        0.03,
        0.26,
        f"Ejercicio: {ejercicio}   |   Período: {periodo_label}   |   Alcance: {dept_label}",
        color="#CBD5E1",
        fontsize=10.5,
        va="center",
    )
    # Línea dorada inferior del banner
    header_ax.axhline(0.02, color=HEX_GOLD, linewidth=5)

    # 2) Tarjetas KPI (4 bloques)
    pct_str = f"{kpis['pct_cumplimiento']:.1f}%" if kpis.get("pct_cumplimiento") is not None else "S/D"
    kpi_cards = [
        ("INDICADORES ACTIVOS", str(kpis.get("total", 0)), f"Evaluables: {kpis.get('evaluables', 0)}", HEX_NAVY),
        ("EN META", str(kpis.get("en_meta", 0)), "Cumplimiento >= 100%", HEX_GREEN),
        ("FUERA DE META", str(kpis.get("fuera_meta", 0)), f"Pendientes: {kpis.get('pendientes', 0)}", HEX_RED),
        ("% CUMPLIMIENTO", pct_str, "Sobre evaluables", HEX_GOLD),
    ]
    card_w = 0.215
    gap = 0.022
    start_x = 0.03
    for idx, (title, val, sub, accent) in enumerate(kpi_cards):
        cx = start_x + idx * (card_w + gap)
        ax_c = fig.add_axes([cx, 0.65, card_w, 0.15])
        ax_c.set_facecolor(HEX_BG)
        ax_c.set_xlim(0, 1)
        ax_c.set_ylim(0, 1)
        ax_c.set_xticks([])
        ax_c.set_yticks([])
        for sp in ax_c.spines.values():
            sp.set_edgecolor(HEX_BORDER)
            sp.set_linewidth(1.0)
        # Franja superior de color
        ax_c.add_patch(mpatches.Rectangle((0, 0.90), 1.0, 0.10, color=accent, transform=ax_c.transAxes))
        ax_c.text(0.07, 0.72, title, fontsize=8.2, fontweight="bold", color=HEX_SLATE)
        ax_c.text(0.07, 0.36, val, fontsize=20, fontweight="bold", color=HEX_NAVY)
        ax_c.text(0.07, 0.11, sub, fontsize=8.0, color=HEX_SLATE)

    # 3) Gráfica inferior izquierda: Cumplimiento por Departamento
    ax_bar = fig.add_axes([0.05, 0.12, 0.43, 0.45])
    ax_bar.set_facecolor("#FFFFFF")
    ax_bar.set_title("Cumplimiento por Coordinación (%)", loc="left", fontsize=11, fontweight="bold", color=HEX_NAVY, pad=10)

    if dept_df is not None and not dept_df.empty:
        d_plot = dept_df.copy()
        labels = [f"{r['Area_Code']}" for _, r in d_plot.iterrows()]
        vals = [float(r["Pct_Cumplimiento"]) if pd.notna(r["Pct_Cumplimiento"]) else 0.0 for _, r in d_plot.iterrows()]
        colors = [
            "#CBD5E1" if pd.isna(r["Pct_Cumplimiento"])
            else (HEX_GREEN if float(r["Pct_Cumplimiento"]) >= 99.9 else (HEX_BLUE if float(r["Pct_Cumplimiento"]) >= 60.0 else HEX_RED))
            for _, r in d_plot.iterrows()
        ]
        y_pos = list(range(len(labels)))
        bars = ax_bar.barh(y_pos, vals, color=colors, height=0.55)
        ax_bar.set_yticks(y_pos)
        ax_bar.set_yticklabels(labels, fontsize=10, fontweight="bold", color=HEX_NAVY)
        ax_bar.invert_yaxis()
        ax_bar.set_xlim(0, 120)
        ax_bar.axvline(100, color=HEX_GOLD, linestyle="--", linewidth=1.6)
        ax_bar.grid(axis="x", color=HEX_BORDER, linestyle="-", linewidth=0.6)
        ax_bar.set_axisbelow(True)
        ax_bar.spines["top"].set_visible(False)
        ax_bar.spines["right"].set_visible(False)
        ax_bar.spines["left"].set_color(HEX_BORDER)
        ax_bar.spines["bottom"].set_color(HEX_BORDER)
        for bar, (_, r) in zip(bars, d_plot.iterrows()):
            lbl = (
                f" {float(r['Pct_Cumplimiento']):.1f}% ({int(r['En_Meta'])}/{int(r['Evaluables'])})"
                if pd.notna(r["Pct_Cumplimiento"])
                else " Sin evaluables"
            )
            ax_bar.text(bar.get_width() + 1.5, bar.get_y() + bar.get_height() / 2, lbl, va="center", fontsize=8.8, color="#1E293B")
    else:
        ax_bar.text(0.5, 0.5, "Sin datos de coordinaciones", ha="center", va="center", color=HEX_SLATE)
        ax_bar.set_xticks([])
        ax_bar.set_yticks([])

    # 4) Panel inferior derecho: Alertas Fuera de Meta
    ax_alerts = fig.add_axes([0.53, 0.12, 0.44, 0.45])
    ax_alerts.set_facecolor(HEX_BG)
    ax_alerts.set_xlim(0, 1)
    ax_alerts.set_ylim(0, 1)
    ax_alerts.set_xticks([])
    ax_alerts.set_yticks([])
    for sp in ax_alerts.spines.values():
        sp.set_edgecolor(HEX_BORDER)
        sp.set_linewidth(1.0)

    ax_alerts.text(0.03, 0.91, "Principales Alertas Fuera de Meta", fontsize=11, fontweight="bold", color=HEX_NAVY)
    ax_alerts.axhline(0.84, color=HEX_BORDER, linewidth=1.0)

    est_col = f"{prefix}_Estado"
    pct_col = f"{prefix}_Cumplimiento_Pct"
    meta_col = f"{prefix}_Meta"
    real_col = f"{prefix}_Real"

    fuera_df = pd.DataFrame()
    if snapshot_df is not None and not snapshot_df.empty and est_col in snapshot_df.columns:
        fuera_df = snapshot_df[snapshot_df[est_col] == ESTADO_FUERA].sort_values(pct_col, ascending=True)

    if fuera_df.empty:
        ax_alerts.text(
            0.5,
            0.46,
            "Sin indicadores fuera de meta en este corte.",
            ha="center",
            va="center",
            fontsize=10.5,
            color=HEX_GREEN,
            fontweight="bold",
        )
    else:
        y_cursor = 0.74
        for _, r in fuera_df.head(7).iterrows():
            ind_txt = str(r["Indicador"])
            if len(ind_txt) > 30:
                ind_txt = ind_txt[:29] + "…"
            cump_txt = f"{float(r[pct_col]):.1f}%" if pd.notna(r[pct_col]) else "S/D"
            detail = (
                f"[{r['Area_Code']}] {ind_txt}  —  "
                f"Real: {format_value(r[real_col], r['UM'])} vs Meta: {format_value(r[meta_col], r['UM'])} ({cump_txt})"
            )
            ax_alerts.add_patch(mpatches.Circle((0.035, y_cursor + 0.012), 0.010, color=HEX_RED))
            ax_alerts.text(0.06, y_cursor, detail, fontsize=8.3, color="#1E293B", va="center")
            y_cursor -= 0.105
        if len(fuera_df) > 7:
            ax_alerts.text(
                0.06,
                0.04,
                f"... y {len(fuera_df) - 7} indicador(es) adicional(es) fuera de meta.",
                fontsize=8.0,
                color=HEX_SLATE,
                style="italic",
            )

    # 5) Pie de página
    now_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")
    fig.text(
        0.03,
        0.035,
        f"Gerencia de Operaciones Logísticas · Reporte generado automáticamente el {now_str}",
        fontsize=8.5,
        color=HEX_SLATE,
    )

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180)
    plt.close(fig)
    return buf.getvalue()


def build_pdf_visual_panel_png(
    snapshot_df: pd.DataFrame,
    dept_df: pd.DataFrame,
    prefix: str = "Eval",
) -> bytes:
    """Genera solo el panel visual (Barras por Coordinación + Alertas) sin repetir banner ni KPIs en el PDF."""
    fig = plt.figure(figsize=(12, 4.4), dpi=180, facecolor="#FFFFFF")

    # Panel izquierdo: Cumplimiento por Coordinación (%)
    ax_bar = fig.add_axes([0.06, 0.14, 0.43, 0.74])
    ax_bar.set_facecolor("#FFFFFF")
    ax_bar.set_title(
        "Cumplimiento por Coordinación (%)",
        loc="left",
        fontsize=11.5,
        fontweight="bold",
        color=HEX_NAVY,
        pad=10,
    )

    if dept_df is not None and not dept_df.empty:
        d_plot = dept_df.copy()
        labels = [f"{r['Area_Code']}" for _, r in d_plot.iterrows()]
        vals = [float(r["Pct_Cumplimiento"]) if pd.notna(r["Pct_Cumplimiento"]) else 0.0 for _, r in d_plot.iterrows()]
        colors = [
            "#CBD5E1" if pd.isna(r["Pct_Cumplimiento"])
            else (HEX_GREEN if float(r["Pct_Cumplimiento"]) >= 99.9 else (HEX_BLUE if float(r["Pct_Cumplimiento"]) >= 60.0 else HEX_RED))
            for _, r in d_plot.iterrows()
        ]
        y_pos = list(range(len(labels)))
        bars = ax_bar.barh(y_pos, vals, color=colors, height=0.52)
        ax_bar.set_yticks(y_pos)
        ax_bar.set_yticklabels(labels, fontsize=10.5, fontweight="bold", color=HEX_NAVY)
        ax_bar.invert_yaxis()
        ax_bar.set_xlim(0, 122)
        ax_bar.axvline(100, color=HEX_NAVY, linestyle="--", linewidth=1.4, alpha=0.8)
        ax_bar.grid(axis="x", color=HEX_BORDER, linestyle="-", linewidth=0.6)
        ax_bar.set_axisbelow(True)
        ax_bar.spines["top"].set_visible(False)
        ax_bar.spines["right"].set_visible(False)
        ax_bar.spines["left"].set_color(HEX_BORDER)
        ax_bar.spines["bottom"].set_color(HEX_BORDER)
        for bar, (_, r) in zip(bars, d_plot.iterrows()):
            lbl = (
                f" {float(r['Pct_Cumplimiento']):.1f}% ({int(r['En_Meta'])}/{int(r['Evaluables'])})"
                if pd.notna(r["Pct_Cumplimiento"])
                else " Sin evaluables"
            )
            ax_bar.text(bar.get_width() + 1.8, bar.get_y() + bar.get_height() / 2, lbl, va="center", fontsize=9.2, color="#1E293B", fontweight="bold")
    else:
        ax_bar.text(0.5, 0.5, "Sin datos de coordinaciones", ha="center", va="center", color=HEX_SLATE)
        ax_bar.set_xticks([])
        ax_bar.set_yticks([])

    # Panel derecho: Principales Alertas Fuera de Meta
    ax_alerts = fig.add_axes([0.53, 0.10, 0.45, 0.80])
    ax_alerts.set_facecolor(HEX_BG)
    ax_alerts.set_xlim(0, 1)
    ax_alerts.set_ylim(0, 1)
    ax_alerts.set_xticks([])
    ax_alerts.set_yticks([])
    for sp in ax_alerts.spines.values():
        sp.set_edgecolor(HEX_BORDER)
        sp.set_linewidth(1.0)

    ax_alerts.text(0.035, 0.90, "Principales Alertas Fuera de Meta", fontsize=11, fontweight="bold", color=HEX_NAVY)
    ax_alerts.axhline(0.82, color=HEX_BORDER, linewidth=1.0)

    est_col = f"{prefix}_Estado"
    pct_col = f"{prefix}_Cumplimiento_Pct"
    meta_col = f"{prefix}_Meta"
    real_col = f"{prefix}_Real"

    fuera_df = pd.DataFrame()
    if snapshot_df is not None and not snapshot_df.empty and est_col in snapshot_df.columns:
        fuera_df = snapshot_df[snapshot_df[est_col] == ESTADO_FUERA].sort_values(pct_col, ascending=True)

    if fuera_df.empty:
        ax_alerts.text(
            0.5,
            0.44,
            "Sin indicadores fuera de meta en este corte.",
            ha="center",
            va="center",
            fontsize=10.5,
            color=HEX_GREEN,
            fontweight="bold",
        )
    else:
        y_cursor = 0.72
        for _, r in fuera_df.head(6).iterrows():
            ind_txt = str(r["Indicador"])
            if len(ind_txt) > 29:
                ind_txt = ind_txt[:28] + "…"
            cump_txt = f"{float(r[pct_col]):.1f}%" if pd.notna(r[pct_col]) else "S/D"
            detail = (
                f"[{r['Area_Code']}] {ind_txt} — "
                f"Real: {format_value(r[real_col], r['UM'])} vs Meta: {format_value(r[meta_col], r['UM'])} ({cump_txt})"
            )
            ax_alerts.add_patch(mpatches.Circle((0.035, y_cursor + 0.012), 0.011, color=HEX_RED))
            ax_alerts.text(0.062, y_cursor, detail, fontsize=8.4, color="#1E293B", va="center")
            y_cursor -= 0.115
        if len(fuera_df) > 6:
            ax_alerts.text(
                0.062,
                0.05,
                f"... y {len(fuera_df) - 6} indicador(es) adicional(es) fuera de meta.",
                fontsize=8.0,
                color=HEX_SLATE,
                style="italic",
            )

    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=180)
    plt.close(fig)
    return buf.getvalue()


class _PolarPDF(FPDF):
    """Plantilla PDF corporativa con encabezado Navy/Gold y pie de página numerado."""

    def __init__(self, title: str, subtitle: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self._doc_title = _safe_latin1(title)
        self._doc_subtitle = _safe_latin1(subtitle)
        self.set_auto_page_break(auto=True, margin=15)

    def header(self) -> None:
        self.set_fill_color(10, 36, 99)
        self.rect(0, 0, 210, 24, "F")
        self.set_fill_color(0, 166, 251)
        self.rect(0, 24, 210, 1.5, "F")
        if POLAR_LOGO_PATH.exists():
            self.image(str(POLAR_LOGO_PATH), x=181, y=3.5, h=17)
        self.set_xy(10, 5.5)
        self.set_font("Helvetica", "B", 13)
        self.set_text_color(255, 255, 255)
        self.cell(165, 7, self._doc_title, ln=True)
        self.set_x(10)
        self.set_font("Helvetica", "", 8.5)
        self.set_text_color(210, 224, 248)
        self.cell(165, 5, self._doc_subtitle, ln=True)
        self.set_y(30)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "I", 7.5)
        self.set_text_color(100, 116, 139)
        now_str = dt.datetime.now().strftime("%d/%m/%Y %H:%M")
        self.cell(
            0,
            6,
            _safe_latin1(
                f"Tablero de Indicadores Gerencia de Operaciones Logística | Generado el {now_str} | Página {self.page_no()}"
            ),
            align="C",
        )


def build_executive_pdf(
    snapshot_df: pd.DataFrame,
    dept_df: pd.DataFrame,
    kpis: dict[str, Any],
    ejercicio: str,
    periodo_label: str,
    dept_label: str = "Todas las Coordinaciones",
    prefix: str = "Eval",
    summary_png_bytes: Optional[bytes] = None,
) -> bytes:
    """Genera un PDF ejecutivo bien estructurado (General o filtrado por Departamento)."""
    subtitle = f"Ejercicio: {ejercicio}  |  Período: {periodo_label}  |  Alcance: {dept_label}"
    pdf = _PolarPDF("TABLERO DE INDICADORES — DETALLE", subtitle)
    pdf.add_page()

    # 1) Tarjetas KPI
    pct_str = f"{kpis['pct_cumplimiento']:.1f}%" if kpis.get("pct_cumplimiento") is not None else "S/D"
    cards = [
        ("Activos", str(kpis.get("total", 0)), (10, 36, 99)),
        ("Evaluables", str(kpis.get("evaluables", 0)), (0, 166, 251)),
        ("En Meta", str(kpis.get("en_meta", 0)), (15, 157, 110)),
        ("Fuera de Meta", str(kpis.get("fuera_meta", 0)), (217, 45, 75)),
        ("% Cumplim.", pct_str, (10, 36, 99)),
    ]
    start_x = 10
    card_w = 36
    gap = 2.5
    y0 = pdf.get_y()
    for i, (lbl, val, rgb) in enumerate(cards):
        cx = start_x + i * (card_w + gap)
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(226, 232, 240)
        pdf.rect(cx, y0, card_w, 18, "DF")
        pdf.set_fill_color(*rgb)
        pdf.rect(cx, y0, card_w, 2.0, "F")
        pdf.set_xy(cx + 2, y0 + 3.5)
        pdf.set_font("Helvetica", "B", 7.5)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(card_w - 4, 4, _safe_latin1(lbl.upper()), ln=True)
        pdf.set_x(cx + 2)
        pdf.set_font("Helvetica", "B", 13)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(card_w - 4, 8, _safe_latin1(val))

    pdf.set_y(y0 + 23)

    # 2) Panel visual limpio (Barras por Coordinación + Alertas, sin duplicar encabezado ni KPIs)
    panel_png = build_pdf_visual_panel_png(snapshot_df=snapshot_df, dept_df=dept_df, prefix=prefix)
    img_stream = io.BytesIO(panel_png)
    pdf.image(img_stream, x=10, y=pdf.get_y(), w=190)
    pdf.ln(74)

    # 3) Resumen por Coordinación (Siglas + Coordinación agrupadas en una sola columna)
    if dept_df is not None and not dept_df.empty:
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(11, 37, 89)
        pdf.cell(0, 7, _safe_latin1("Resumen de Cumplimiento por Coordinación"), ln=True)

        headers = ["Coordinación", "Activos", "Eval.", "En Meta", "Fuera", "Pend.", "% Cump."]
        widths = [85, 16, 15, 18, 16, 16, 24]
        pdf.set_fill_color(11, 37, 89)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 8)
        for h, w in zip(headers, widths):
            pdf.cell(w, 7, _safe_latin1(h), border=0, fill=True, align="L" if w > 30 else "C")
        pdf.ln()

        pdf.set_font("Helvetica", "", 8)
        for idx, r in dept_df.iterrows():
            fill = idx % 2 == 1
            pdf.set_fill_color(248, 250, 252) if fill else pdf.set_fill_color(255, 255, 255)
            pdf.set_text_color(15, 23, 42)
            pct_d = f"{float(r['Pct_Cumplimiento']):.1f}%" if pd.notna(r["Pct_Cumplimiento"]) else "S/D"
            coord_lbl = f"{r['Area_Code']} - {r['Departamento']}"
            vals = [
                coord_lbl[:48],
                str(int(r["Total"])),
                str(int(r["Evaluables"])),
                str(int(r["En_Meta"])),
                str(int(r["Fuera_Meta"])),
                str(int(r["Pendientes"])),
                pct_d,
            ]
            for v, w in zip(vals, widths):
                pdf.cell(w, 6.5, _safe_latin1(v), border="B", fill=True, align="L" if w > 30 else "C")
            pdf.ln()
        pdf.ln(4)

    # 4) Detalle de Indicadores en página dedicada y agrupados por Coordinación (AyT -> COL -> MEI)
    if snapshot_df is not None and not snapshot_df.empty:
        # Salto de página para que todos los indicadores queden juntos en la misma hoja
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(11, 37, 89)
        pdf.cell(0, 7, _safe_latin1("Detalle de Indicadores"), ln=True)

        headers = ["Indicador", "Coord.", "UM", "Meta", "Real", "% Cump.", "Estado"]
        widths = [64, 15, 16, 24, 24, 19, 28]
        pdf.set_fill_color(11, 37, 89)
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 7.8)
        for h, w in zip(headers, widths):
            pdf.cell(w, 6.5, _safe_latin1(h), border=0, fill=True, align="L" if w > 30 else "C")
        pdf.ln()

        meta_col = f"{prefix}_Meta"
        real_col = f"{prefix}_Real"
        pct_col = f"{prefix}_Cumplimiento_Pct"
        est_col = f"{prefix}_Estado"

        # Agrupar ordenadamente por Coordinación preservando el orden interno
        order_map = {code: i for i, code in enumerate(DEPT_ORDER)}
        grouped_df = snapshot_df.copy()
        grouped_df["_orig_idx"] = range(len(grouped_df))
        grouped_df["_dept_ord"] = grouped_df["Area_Code"].map(lambda c: order_map.get(c, 99))
        grouped_df = grouped_df.sort_values(["_dept_ord", "_orig_idx"]).reset_index(drop=True)

        # Ajustar alto de fila dinámicamente para que entren todos en la misma hoja
        n_rows = len(grouped_df)
        row_h = 6.0 if n_rows <= 36 else max(4.6, 225.0 / max(n_rows, 1))
        font_sz = 7.6 if row_h >= 5.5 else 6.8

        pdf.set_font("Helvetica", "", font_sz)
        prev_coord: Optional[str] = None
        for idx, r in grouped_df.iterrows():
            if pdf.get_y() > 274:
                pdf.add_page()
                pdf.set_fill_color(10, 36, 99)
                pdf.set_text_color(255, 255, 255)
                pdf.set_font("Helvetica", "B", 7.8)
                for h, w in zip(headers, widths):
                    pdf.cell(w, 6.5, _safe_latin1(h), border=0, fill=True, align="L" if w > 30 else "C")
                pdf.ln()
                pdf.set_font("Helvetica", "", font_sz)

            cur_coord = str(r["Area_Code"])
            if prev_coord is not None and cur_coord != prev_coord:
                # Línea divisoria sutil al iniciar una nueva coordinación
                y_line = pdf.get_y()
                pdf.set_draw_color(148, 163, 184)
                pdf.set_line_width(0.35)
                pdf.line(10, y_line, 200, y_line)
                pdf.set_line_width(0.2)
                pdf.set_draw_color(226, 232, 240)
            prev_coord = cur_coord

            fill = idx % 2 == 1
            pdf.set_fill_color(248, 250, 252) if fill else pdf.set_fill_color(255, 255, 255)
            est = str(r[est_col])
            cump_txt = f"{float(r[pct_col]):.1f}%" if pd.notna(r[pct_col]) else "S/D"
            um_txt = str(r["UM"]).strip() or "-"
            vals = [
                str(r["Indicador"])[:38],
                cur_coord,
                um_txt[:8],
                format_value(r[meta_col], r["UM"]),
                format_value(r[real_col], r["UM"]),
                cump_txt,
                est,
            ]
            for j, (v, w) in enumerate(zip(vals, widths)):
                if j == 6:
                    if est == ESTADO_EN_META:
                        pdf.set_text_color(15, 157, 110)
                    elif est == ESTADO_FUERA:
                        pdf.set_text_color(217, 45, 75)
                    else:
                        pdf.set_text_color(100, 116, 139)
                else:
                    pdf.set_text_color(15, 23, 42)
                pdf.cell(w, row_h, _safe_latin1(v), border="B", fill=True, align="L" if w > 30 else "C")
            pdf.ln()

    return bytes(pdf.output())
