"""Pruebas funcionales de humo sobre la aplicación Streamlit (todas las vistas, clics y PDF)."""

from __future__ import annotations

from pathlib import Path
from streamlit.testing.v1 import AppTest

APP_PATH = Path(__file__).resolve().parent.parent / "app.py"


def test_streamlit_all_sections_render_without_exception():
    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    assert not at.exception, f"Excepción inicial: {at.exception}"

    sections = [
        "Tablero Ejecutivo (TV)",
        "Desempeño por departamento",
        "Seguimiento de indicadores",
        "Evolución semanal y mensual",
        "Alertas y seguimiento",
        "Explorador de datos",
        "Exportar PDF y Correo",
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


def test_streamlit_click_interaction_department_and_back():
    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    # Pulsar botón de departamento AyT en la vista ejecutiva TV
    at.button(key="tv_dept_btn_AyT").click().run()
    assert not at.exception, f"Error al abrir detalle de departamento: {at.exception}"
    assert at.session_state["detail_target"]["type"] == "department"
    # Pulsar botón regresar al tablero ejecutivo
    at.button(key="btn_back_from_detail").click().run()
    assert not at.exception
    assert at.session_state["detail_target"] is None


def test_streamlit_click_interaction_indicator_detail():
    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    # Seleccionar un indicador en la gráfica principal y pulsar Ver detalle ->
    at.selectbox(key="tv_main_ind_select").set_value("Tiempo de Atención").run()
    at.button(key="tv_open_selected_ind").click().run()
    assert not at.exception, f"Error al abrir detalle de indicador: {at.exception}"
    assert at.session_state["detail_target"]["type"] == "indicator"
    assert at.session_state["detail_target"]["name"] == "Tiempo de Atención"
    # Regresar
    at.button(key="btn_back_from_detail").click().run()
    assert not at.exception
    assert at.session_state["detail_target"] is None


def test_streamlit_status_filter_and_empty_filter_safe():
    at = AppTest.from_file(str(APP_PATH), default_timeout=25)
    at.run()
    # Probar selector rápido de departamento en la vista ejecutiva y botón PDF y Correo
    at.selectbox(key="tv_dept_quick").set_value("Abastecimiento y Transporte").run()
    assert not at.exception
    at.button(key="tv_btn_share").click().run()
    assert not at.exception

    # Volver al tablero y probar filtro de estado + filtro vacío
    at.sidebar.radio(key="nav_section").set_value("Tablero Ejecutivo (TV)").run()
    at.sidebar.multiselect(key="flt_estados").set_value(["Fuera de meta"]).run()
    assert not at.exception
    at.sidebar.selectbox(key="flt_dept").set_value("Materiales Estratégicos").run()
    at.sidebar.multiselect(key="flt_semanas").set_value(["Sem 53"]).run()
    assert not at.exception, f"Error con filtro vacío: {at.exception}"
