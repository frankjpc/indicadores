"""Pruebas funcionales de humo sobre la aplicación Streamlit (todas las vistas)."""

from __future__ import annotations

from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def test_streamlit_all_sections_render_without_exception():
    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    assert not at.exception, f"Excepción inicial: {at.exception}"

    sections = [
        "Resumen ejecutivo",
        "Desempeño por departamento",
        "Seguimiento de indicadores",
        "Evolución semanal y mensual",
        "Alertas y seguimiento",
        "Explorador de datos",
    ]
    for sec in sections:
        at.sidebar.radio(key="nav_section").set_value(sec).run()
        assert not at.exception, f"Error al renderizar la sección '{sec}': {at.exception}"


def test_streamlit_all_three_departments_render():
    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    at.sidebar.radio(key="nav_section").set_value("Desempeño por departamento").run()
    for dept in [
        "Abastecimiento y Transporte",
        "Coordinación de Operaciones Logística",
        "Materiales Estratégicos",
    ]:
        at.selectbox(key="dept_selector").set_value(dept).run()
        assert not at.exception, f"Error al renderizar departamento '{dept}': {at.exception}"


def test_streamlit_empty_filter_does_not_crash():
    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    at.sidebar.selectbox(key="flt_dept").set_value("Materiales Estratégicos").run()
    at.sidebar.multiselect(key="flt_semanas").set_value(["Sem 53"]).run()
    assert not at.exception, f"Error con filtro vacío: {at.exception}"
