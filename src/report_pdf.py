"""Generador de resumen ejecutivo en PDF mediante fpdf2."""

from __future__ import annotations

import datetime
import pandas as pd
from fpdf import FPDF
from fpdf.enums import XPos, YPos

from src.metrics import compute_department_summary, compute_indicator_summary, compute_kpis
from src.rules import format_value


def _pdf_safe(text: object) -> str:
    s = str(text if text is not None else "-")
    replacements = {
        "—": "-",
        "–": "-",
        "·": "|",
        "→": "->",
        "←": "<-",
        "≥": ">=",
        "≤": "<=",
        "•": "*",
        "“": '"',
        "”": '"',
        "’": "'",
    }
    for k, v in replacements.items():
        s = s.replace(k, v)
    return s.encode("latin-1", errors="replace").decode("latin-1")


class _ExecutivePDF(FPDF):
    def header(self) -> None:
        self.set_fill_color(27, 54, 93)  # Azul corporativo #1B365D
        self.rect(0, 0, 210, 20, "F")
        self.set_xy(12, 5)
        self.set_font("Helvetica", "B", 14)
        self.set_text_color(255, 255, 255)
        self.cell(0, 10, _pdf_safe("Tablero de Gestión Operativa - Resumen Ejecutivo"))
        self.ln(16)

    def footer(self) -> None:
        self.set_y(-13)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            8,
            _pdf_safe(f"Generado automáticamente | Página {self.page_no()}"),
            align="C",
        )


def build_executive_pdf(
    df: pd.DataFrame,
    period_label: str,
    filter_summary: str,
    eval_mode_label: str,
) -> bytes:
    """Genera un resumen ejecutivo en PDF en memoria (bytes) usando los datos filtrados."""
    pdf = _ExecutivePDF(orientation="P", unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()

    # Metadatos del reporte
    now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M")
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(51, 65, 85)
    pdf.cell(0, 5.5, _pdf_safe(f"Fecha de emisión: {now_str} | Periodo analizado: {period_label}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 5.5, _pdf_safe(f"Filtros aplicados: {filter_summary}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 5.5, _pdf_safe(f"Regla de evaluación: {eval_mode_label}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(4)

    kpis = compute_kpis(df)

    # Sección KPIs
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(27, 54, 93)
    pdf.cell(0, 7, _pdf_safe("1. Indicadores Clave Consolidados"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    tasa_txt = (
        f"{kpis['tasa_cumplimiento_pct']:.1f}% ({kpis['cumplen']} / {kpis['evaluables']} evaluables)"
        if kpis["tasa_cumplimiento_pct"] is not None
        else "Sin registros evaluables"
    )

    kpi_rows = [
        ("Total de registros", f"{kpis['total_registros']:,}"),
        ("Registros evaluables", f"{kpis['evaluables']:,}"),
        ("Registros que cumplen", f"{kpis['cumplen']:,}"),
        ("Registros fuera de meta", f"{kpis['fuera_de_meta']:,} (Alerta: {kpis['alerta']} | Crítico: {kpis['critico']})"),
        ("Registros pendientes", f"{kpis['pendientes']:,}"),
        ("% Cumplimiento sobre evaluables", tasa_txt),
    ]
    pdf.set_font("Helvetica", "", 9.5)
    pdf.set_text_color(15, 23, 42)
    for label, val in kpi_rows:
        pdf.set_fill_color(244, 246, 249)
        pdf.cell(80, 6.5, _pdf_safe(label), border=1, fill=True)
        pdf.cell(105, 6.5, _pdf_safe(val), border=1, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(5)

    # Sección Departamentos
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(27, 54, 93)
    pdf.cell(0, 7, _pdf_safe("2. Desempeño por Departamento"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    dept_df = compute_department_summary(df)
    if dept_df.empty:
        pdf.set_font("Helvetica", "I", 9.5)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(0, 6, _pdf_safe("Sin registros disponibles para departamentos en el filtro actual."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        pdf.set_font("Helvetica", "B", 8.5)
        pdf.set_fill_color(27, 54, 93)
        pdf.set_text_color(255, 255, 255)
        widths = [68, 22, 22, 22, 24, 27]
        headers = ["Departamento", "Total", "Eval.", "Cumplen", "Fuera Meta", "% Cumpl."]
        for w, h in zip(widths, headers):
            pdf.cell(w, 6.5, _pdf_safe(h), border=1, fill=True, align="C" if w < 50 else "L")
        pdf.ln()

        pdf.set_font("Helvetica", "", 8.5)
        pdf.set_text_color(15, 23, 42)
        for _, r in dept_df.iterrows():
            tasa_d = f"{r['Tasa_Cumplimiento_Pct']:.1f}%" if pd.notna(r["Tasa_Cumplimiento_Pct"]) else "Sin datos"
            vals = [
                str(r["Departamento"]),
                f"{r['Total_Registros']}",
                f"{r['Evaluables']}",
                f"{r['Cumplen']}",
                f"{r['Fuera_de_Meta']}",
                tasa_d,
            ]
            for w, v in zip(widths, vals):
                pdf.cell(w, 6, _pdf_safe(v), border=1, align="C" if w < 50 else "L")
            pdf.ln()
    pdf.ln(5)

    # Sección Detalle por Indicador
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(27, 54, 93)
    pdf.cell(0, 7, _pdf_safe("3. Resumen por Indicador (respetando unidad de medición)"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    ind_df = compute_indicator_summary(df)
    if ind_df.empty:
        pdf.set_font("Helvetica", "I", 9.5)
        pdf.cell(0, 6, _pdf_safe("Sin indicadores en el filtro actual."), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    else:
        pdf.set_font("Helvetica", "B", 8)
        pdf.set_fill_color(15, 76, 129)
        pdf.set_text_color(255, 255, 255)
        i_widths = [58, 16, 14, 18, 24, 24, 31]
        i_headers = ["Indicador", "Depto", "UM", "Eval.", "Últ. Meta", "Últ. Real", "Estado"]
        for w, h in zip(i_widths, i_headers):
            pdf.cell(w, 6, _pdf_safe(h), border=1, fill=True, align="C" if w < 40 else "L")
        pdf.ln()

        pdf.set_font("Helvetica", "", 7.8)
        pdf.set_text_color(15, 23, 42)
        for _, r in ind_df.iterrows():
            unit = str(r["Unidad"])
            vals = [
                str(r["Indicador"])[:34],
                str(r["Departamento_Cod"]),
                unit,
                f"{r['Evaluables']}/{r['Total_Registros']}",
                format_value(r["Ultimo_Meta"], unit),
                format_value(r["Ultimo_Real"], unit),
                str(r["Ultimo_Estado"]),
            ]
            for w, v in zip(i_widths, vals):
                pdf.cell(w, 5.5, _pdf_safe(v), border=1, align="C" if w < 40 else "L")
            pdf.ln()

    pdf.ln(4)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(71, 85, 105)
    pdf.multi_cell(
        0,
        4.5,
        _pdf_safe(
            "Nota: Este documento es un resumen estático generado desde el Tablero de Gestión Operativa. "
            "Los registros sin Meta o sin Real se clasifican como Pendiente y no se sustituyen por cero."
        ),
    )
    return bytes(pdf.output())
