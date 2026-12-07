"""Suite integral de pruebas: reglas, parser Excel, storage, gráficos pendientes, PDF/PNG, SMTP y AppTest."""
from __future__ import annotations

import copy
from pathlib import Path

import pandas as pd
import pytest

from src.charts import chart_indicator_trend
from src.email_sender import build_email_message, get_smtp_config, validate_emails
from src.excel_parser import parse_excel_workbook
from src.metrics import (
    build_period_snapshot,
    compute_department_summary,
    compute_interannual_comparison,
    compute_kpis,
    get_indicator_series,
)
from src.report_generator import build_executive_pdf, build_summary_png
from src.rules import (
    ESTADO_EN_META,
    ESTADO_FUERA,
    ESTADO_PENDIENTE,
    FISCAL_MONTH_ORDER,
    classify_compliance,
    clean_numeric,
    compute_compliance_ratio,
)
from src.storage import (
    delete_recipient,
    list_ejercicios,
    load_recipients,
    save_uploaded_exercise,
    upsert_recipient,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WORKBOOK_PATH = PROJECT_ROOT / "data" / "Indicadores  2026 - 2027.xlsx"


def test_compliance_rules_direct_and_indirect():
    # Directo: Real / Meta
    assert compute_compliance_ratio(0.91, 0.91, "Directo") == pytest.approx(1.0)
    assert compute_compliance_ratio(0.91, 0.842, "Directo") == pytest.approx(0.842 / 0.91)
    est, _, _ = classify_compliance(0.91, 0.92, "Directo")
    assert est == ESTADO_EN_META

    # Indirecto: Real <= Meta -> 1.0, else max(0, 1 - (Real - Meta)/Meta)
    assert compute_compliance_ratio(83, 80, "Indirecto") == pytest.approx(1.0)
    assert compute_compliance_ratio(83, 83, "Indirecto") == pytest.approx(1.0)
    assert compute_compliance_ratio(83, 130, "Indirecto") == pytest.approx(max(0.0, 1.0 - (130 - 83) / 83))
    est_f, _, _ = classify_compliance(83, 130, "Indirecto")
    assert est_f == ESTADO_FUERA

    # Excel errors and nulls -> Pendiente
    assert clean_numeric("#REF!") is None
    assert clean_numeric("#DIV/0!") is None
    assert clean_numeric("-") is None
    est_p, _, ratio_p = classify_compliance(0.91, "#REF!", "Directo")
    assert est_p == ESTADO_PENDIENTE
    assert ratio_p is None


def test_dynamic_excel_parser_on_real_workbook():
    assert WORKBOOK_PATH.exists(), f"No se encontró el archivo base en {WORKBOOK_PATH}"
    wb = parse_excel_workbook(WORKBOOK_PATH)

    assert wb.ejercicio == "2026 - 2027"
    assert len(wb.calendar_df) >= 52
    # Orden fiscal Octubre -> Septiembre
    months_seen = list(dict.fromkeys(wb.calendar_df["Mes"].tolist()))
    assert months_seen == FISCAL_MONTH_ORDER
    assert int(wb.calendar_df.iloc[0]["Semana"]) == 40
    assert int(wb.calendar_df.iloc[-1]["Semana"]) == 39

    # Tablero sin #REF! expuestos
    assert len(wb.tablero_df) >= 30
    assert not wb.tablero_df["Indicador"].str.contains("#REF!", na=False).any()
    assert not wb.weekly_df.empty
    assert not wb.monthly_df.empty
    # Desgloses complementarios detectados
    assert "Tiempo de Atención" in wb.breakdowns
    assert "Cumplimiento del Presupuesto" in wb.breakdowns
    assert "Cumplimiento de Auditorias de Proceso" in wb.breakdowns


def test_pending_indicator_chart_always_plots_meta_and_annotation():
    wb = parse_excel_workbook(WORKBOOK_PATH)
    # CAT de Distribución PCV o CAT de Botellas no tienen reales en 2026-2027 aún
    series_df, per = get_indicator_series(wb, "CAT de Distribución PCV", periodicity="Semanal")
    assert not series_df.empty
    assert series_df["Real"].notna().sum() == 0
    assert series_df["Meta"].notna().sum() > 0

    fig = chart_indicator_trend(
        series_df=series_df,
        indicador="CAT de Distribución PCV",
        unidad="%",
        tipo="Directo",
        periodicity=per,
    )
    trace_names = [t.name for t in fig.data]
    assert "Meta" in trace_names
    annotations = [a.text for a in fig.layout.annotations]
    assert any("Sin valores reales registrados" in txt for txt in annotations)


def test_storage_multi_exercise_and_recipients(tmp_path):
    ej_dir = tmp_path / "ejercicios"
    idx_file = ej_dir / "index.json"
    rec_file = tmp_path / "destinatarios.json"

    raw = WORKBOOK_PATH.read_bytes()
    e1, wb1 = save_uploaded_exercise(
        raw, "Indicadores 2026 - 2027.xlsx", ejercicio_override="2026 - 2027", ejercicios_dir=ej_dir, index_path=idx_file
    )
    e2, wb2 = save_uploaded_exercise(
        raw, "Indicadores 2025 - 2026.xlsx", ejercicio_override="2025 - 2026", ejercicios_dir=ej_dir, index_path=idx_file
    )
    ejs = list_ejercicios(ejercicios_dir=ej_dir, index_path=idx_file)
    assert [e["ejercicio"] for e in ejs] == ["2026 - 2027", "2025 - 2026"]
    assert e1["file_path"] != e2["file_path"]

    # Comparativa interanual entre dos ejercicios
    comp = compute_interannual_comparison(wb1, wb2, mes="Octubre", semana=43)
    assert not comp.empty
    assert "Delta_Cump_pp" in comp.columns

    # Libreta de destinatarios CRUD
    recs = load_recipients(recipients_path=rec_file)
    initial_count = len(recs)
    recs_after = upsert_recipient(
        nombre="Prueba Dirección",
        cargo="Director",
        departamento="AyT",
        email="director.prueba@empresa.com",
        recipients_path=rec_file,
    )
    assert len(recs_after) == initial_count + 1
    added_id = recs_after[-1]["id"]
    recs_del = delete_recipient(added_id, recipients_path=rec_file)
    assert len(recs_del) == initial_count


def test_report_png_pdf_and_email_builder():
    wb = parse_excel_workbook(WORKBOOK_PATH)
    snap = build_period_snapshot(wb, mes="Octubre", semana=43, dept_code="AyT")
    kpis = compute_kpis(snap, prefix="Eval")
    dept_df = compute_department_summary(snap, prefix="Eval")

    png_bytes = build_summary_png(
        snapshot_df=snap,
        dept_df=dept_df,
        kpis=kpis,
        ejercicio=wb.ejercicio,
        periodo_label="Sem 43 (19/10 - 25/10)",
        dept_label="Abastecimiento y Transporte",
    )
    assert png_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(png_bytes) > 10_000

    pdf_bytes = build_executive_pdf(
        snapshot_df=snap,
        dept_df=dept_df,
        kpis=kpis,
        ejercicio=wb.ejercicio,
        periodo_label="Sem 43 (19/10 - 25/10)",
        dept_label="Abastecimiento y Transporte",
        summary_png_bytes=png_bytes,
    )
    assert pdf_bytes[:4] == b"%PDF"
    assert len(pdf_bytes) > 15_000

    # Email MIME: nunca expone localhost:8501, incluye CID PNG y PDF adjunto
    msg = build_email_message(
        to_emails=["gerencia@empresa.com"],
        subject="Test Reporte",
        intro_text="Resumen semanal",
        kpis=kpis,
        ejercicio=wb.ejercicio,
        periodo_label="Sem 43",
        dept_label="AyT",
        summary_png_bytes=png_bytes,
        pdf_bytes=pdf_bytes,
        pdf_filename="Reporte_AyT.pdf",
        app_public_url="http://localhost:8501",
    )
    raw_msg = msg.as_string()
    assert "localhost:8501" not in raw_msg
    assert "cid:" in raw_msg
    assert "Reporte_AyT.pdf" in raw_msg

    # Con URL pública en la nube sí la incluye
    msg_cloud = build_email_message(
        to_emails=["gerencia@empresa.com"],
        subject="Test Cloud",
        intro_text="Resumen semanal",
        kpis=kpis,
        ejercicio=wb.ejercicio,
        periodo_label="Sem 43",
        dept_label="AyT",
        app_public_url="https://indicadores.streamlit.app",
    )
    html_cloud = msg_cloud.get_body(preferencelist=("html",)).get_content()
    assert "https://indicadores.streamlit.app" in html_cloud

    valid, invalid = validate_emails(["ok@empresa.com", "malo", "ok@empresa.com"])
    assert valid == ["ok@empresa.com"]
    assert invalid == ["malo"]

    cfg = get_smtp_config()
    assert "localhost" not in cfg["app_public_url"]


def test_streamlit_apptest_smoke_all_views():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=45)
    at.run()
    assert not at.exception, f"Error en Tablero Ejecutivo: {at.exception}"

    # Verificar que no existe ningún date_input (filtro de rango de fechas eliminado)
    assert len(at.date_input) == 0

    # Cambiar a Desempeño por Departamento
    at.sidebar.radio[0].set_value("Desempeño por Departamento").run()
    assert not at.exception, f"Error en Desempeño por Departamento: {at.exception}"

    # Cambiar a Seguimiento de Indicadores
    at.sidebar.radio[0].set_value("Seguimiento de Indicadores").run()
    assert not at.exception, f"Error en Seguimiento de Indicadores: {at.exception}"

    # Abrir vista de Exportar PDF / Correo
    at.sidebar.button[0].click().run()
    assert not at.exception, f"Error en Exportar PDF / Correo: {at.exception}"
