"""Pruebas de validación de datos, reglas de negocio, orden cronológico y casos límite."""

from __future__ import annotations

import math
import pandas as pd
import pytest

from src.data_loader import (
    DEFAULT_EXCEL_PATH,
    get_ordered_months,
    get_ordered_periods,
    load_processed_data,
)
from src.metrics import (
    compute_department_summary,
    compute_indicator_summary,
    compute_kpis,
    get_indicator_series,
)
from src.rules import (
    STATUS_CUMPLE,
    STATUS_FUERA,
    STATUS_PENDIENTE,
    SUBSTATUS_ALERTA,
    SUBSTATUS_CRITICO,
    SUBSTATUS_SIN_DATOS,
    SUBSTATUS_SIN_META,
    SUBSTATUS_SIN_REAL,
    classify_row,
    format_value,
)
from src.report_pdf import build_executive_pdf
from src.email_helper import build_email_content, build_eml_bytes, is_smtp_configured


def test_excel_totals_match_original():
    df = load_processed_data(DEFAULT_EXCEL_PATH, mode="corporativo")
    assert len(df) == 829
    assert df["Departamento_Cod"].nunique() == 3
    assert df["Indicador"].nunique() == 18

    # Verificar que no haya duplicados por (Fecha_Inicio, Indicador, Periodicidad)
    dups = df.duplicated(subset=["Fecha_Inicio", "Indicador", "Periodicidad"]).sum()
    assert dups == 0

    kpis = compute_kpis(df)
    assert kpis["total_registros"] == 829
    assert kpis["evaluables"] == 59
    assert kpis["pendientes"] == 770
    assert kpis["sin_real"] == 611
    assert kpis["sin_datos"] == 159
    assert kpis["sin_meta"] == 0
    assert kpis["cumplen"] == 34
    assert kpis["fuera_de_meta"] == 25
    assert kpis["alerta"] == 15
    assert kpis["critico"] == 10
    assert math.isclose(kpis["tasa_cumplimiento_pct"], 34 / 59 * 100.0, rel_tol=1e-6)


def test_simple_mode_counts_and_indirect_warning():
    df = load_processed_data(DEFAULT_EXCEL_PATH, mode="simple")
    kpis = compute_kpis(df)
    assert kpis["evaluables"] == 59
    assert kpis["cumplen"] == 36
    assert kpis["fuera_de_meta"] == 23
    assert kpis["pendientes"] == 770
    # Tiempo de Atención (Meta=83, Real=115) debe emitir advertencia en modo simple
    tiempo = df[(df["Indicador"] == "Tiempo de Atención") & (df["Real"].notna())]
    assert len(tiempo) == 6
    assert tiempo["advertencia_regla"].notna().all()


def test_null_handling_never_replaced_by_zero():
    # Ambos nulos
    r1 = classify_row(None, None, "Directo", mode="corporativo")
    assert r1["evaluable"] is False
    assert r1["estado"] == STATUS_PENDIENTE
    assert r1["subestado"] == SUBSTATUS_SIN_DATOS
    assert r1["diferencia"] is None

    # Meta presente, Real nulo (0 NO debe sustituir nulo)
    r2 = classify_row(0.91, float("nan"), "Directo", mode="corporativo")
    assert r2["evaluable"] is False
    assert r2["estado"] == STATUS_PENDIENTE
    assert r2["subestado"] == SUBSTATUS_SIN_REAL

    # Real presente, Meta nulo
    r3 = classify_row(None, 100.0, "Directo", mode="corporativo")
    assert r3["evaluable"] is False
    assert r3["estado"] == STATUS_PENDIENTE
    assert r3["subestado"] == SUBSTATUS_SIN_META


def test_direct_and_indirect_rules_and_zero_meta():
    # Directo cumple y no cumple
    assert classify_row(0.91, 0.91, "Directo", mode="corporativo")["estado"] == STATUS_CUMPLE
    assert classify_row(0.91, 0.842, "Directo", mode="corporativo")["subestado"] == SUBSTATUS_ALERTA
    assert classify_row(0.91, 0.50, "Directo", mode="corporativo")["subestado"] == SUBSTATUS_CRITICO

    # Indirecto: menor o igual cumple; mayor incumple
    assert classify_row(83, 80, "Indirecto", mode="corporativo")["estado"] == STATUS_CUMPLE
    assert classify_row(83, 130, "Indirecto", mode="corporativo")["estado"] == STATUS_FUERA
    assert classify_row(83, 130, "Indirecto", mode="corporativo")["subestado"] == SUBSTATUS_CRITICO

    # Meta = 0 en Indirecto (Errores en despacho de PT)
    assert classify_row(0, 0, "Indirecto", mode="corporativo")["estado"] == STATUS_CUMPLE
    assert classify_row(0, 8, "Indirecto", mode="corporativo")["estado"] == STATUS_FUERA


def test_chronological_order_months_and_weeks():
    df = load_processed_data(DEFAULT_EXCEL_PATH, mode="corporativo")
    months = get_ordered_months(df)
    assert months == [
        "Octubre",
        "Noviembre",
        "Diciembre",
        "Enero",
        "Febrero",
        "Marzo",
        "Abril",
        "Mayo",
        "Junio",
        "Julio",
        "Agosto",
        "Septiembre",
    ]

    periods = get_ordered_periods(df)
    weekly_only = [p for p in periods if p.startswith("Sem ")]
    assert weekly_only[0] == "Sem 40"
    assert weekly_only[-1] == "Sem 39"
    # Sem 53 debe ir justo antes de Sem 01
    idx_53 = weekly_only.index("Sem 53")
    idx_01 = weekly_only.index("Sem 01")
    assert idx_53 + 1 == idx_01


def test_empty_filter_safety():
    df = load_processed_data(DEFAULT_EXCEL_PATH, mode="corporativo")
    empty_df = df[df["Departamento_Cod"] == "INEXISTENTE"]
    k = compute_kpis(empty_df)
    assert k["total_registros"] == 0
    assert k["tasa_cumplimiento_pct"] is None
    assert compute_department_summary(empty_df).empty
    assert compute_indicator_summary(empty_df).empty
    assert get_indicator_series(empty_df, "FIFO").empty


def test_unit_formatting():
    assert format_value(None, "%") == "—"
    assert format_value(float("nan"), "Min") == "—"
    assert format_value(0.91, "%") == "91.00%"
    assert format_value(0.0002, "%") == "0.020%"
    assert format_value(83, "Min") == "83.0 Min"
    assert format_value(8, "UND") == "8 UND"
    assert format_value(12500, "L") == "12,500 L"
    assert format_value(420, "CJS") == "420 CJS"


def test_pdf_and_email_generation_without_credentials():
    df = load_processed_data(DEFAULT_EXCEL_PATH, mode="corporativo")
    pdf_bytes = build_executive_pdf(
        df,
        period_label="28/09/2026 al 03/10/2027",
        filter_summary="Depto: Todos | Año: Todos",
        eval_mode_label="Corporativo (Directo / Indirecto)",
    )
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1000

    # También debe funcionar con DataFrame vacío sin lanzar error
    empty_pdf = build_executive_pdf(
        df.iloc[0:0],
        period_label="Sin registros",
        filter_summary="Vacío",
        eval_mode_label="Corporativo",
    )
    assert empty_pdf.startswith(b"%PDF-")

    subj, body = build_email_content(
        df,
        period_label="28/09/2026 al 03/10/2027",
        dashboard_url="https://ejemplo.streamlit.app",
        include_pdf=True,
    )
    assert "Gestión Operativa" in subj
    assert "https://ejemplo.streamlit.app" in body
    assert "34 / 59 evaluables" in body

    eml = build_eml_bytes(
        recipients=["gerencia@empresa.com"],
        subject=subj,
        body=body,
        pdf_bytes=pdf_bytes,
    )
    assert b"Content-Type: application/pdf" in eml
    assert is_smtp_configured() is False
