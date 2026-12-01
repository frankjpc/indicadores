"""Sección de exportación ejecutiva en PDF, enlace al dashboard y correo electrónico."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.email_helper import (
    build_email_content,
    build_eml_bytes,
    get_smtp_config,
    is_smtp_configured,
    send_email_via_smtp,
)
from src.report_pdf import build_executive_pdf
from ui.components import render_section_header


def render_share_and_email(
    df: pd.DataFrame,
    period_label: str,
    filter_summary: str,
    eval_mode_label: str,
) -> None:
    render_section_header(
        "Exportar PDF y Compartir por Correo",
        "Genera un resumen ejecutivo en PDF, comparte el enlace al dashboard interactivo o prepara el envío por correo electrónico.",
    )

    if df.empty:
        st.warning("No hay registros disponibles con los filtros actuales para generar el reporte.")
        return

    cfg = get_smtp_config()

    # ─── Opción 1 y Opción 2 en dos columnas ──────────────────────────────────
    col_link, col_pdf = st.columns(2)

    with col_link:
        with st.container(border=True):
            st.subheader("1. Compartir enlace al dashboard interactivo")
            dashboard_url = st.text_input(
                "URL del dashboard (definida por variable DASHBOARD_PUBLIC_URL o editable)",
                value=cfg["dashboard_url"],
                key="share_dashboard_url",
            )
            st.code(dashboard_url, language="text")
            st.caption(
                "El análisis interactivo se realiza al abrir este enlace en el navegador. "
                "Asegúrate de otorgar permisos de acceso adecuados en Streamlit Cloud o en tu red corporativa."
            )

    with col_pdf:
        with st.container(border=True):
            st.subheader("2. Resumen ejecutivo en PDF")
            pdf_bytes = build_executive_pdf(
                df,
                period_label=period_label,
                filter_summary=filter_summary,
                eval_mode_label=eval_mode_label,
            )
            st.write(
                f"PDF generado con **{len(df):,}** registros filtrados para el periodo **{period_label}**."
            )
            st.download_button(
                "Descargar Resumen Ejecutivo (.pdf)",
                data=pdf_bytes,
                file_name="Resumen_Ejecutivo_Gestion_Operativa.pdf",
                mime="application/pdf",
                width="stretch",
                key="btn_download_pdf",
            )

    st.divider()

    # ─── Preparación de Correo Electrónico ────────────────────────────────────
    st.subheader("3. Preparación de correo electrónico")

    include_pdf = st.checkbox(
        "Adjuntar el Resumen Ejecutivo en PDF al correo",
        value=True,
        key="email_attach_pdf",
    )

    default_subject, default_body = build_email_content(
        df,
        period_label=period_label,
        dashboard_url=dashboard_url,
        include_pdf=include_pdf,
    )

    e1, e2 = st.columns([1.2, 1.8])
    with e1:
        recipients_raw = st.text_input(
            "Destinatario(s) (separados por coma)",
            placeholder="direccion@empresa.com, gerencia@empresa.com",
            key="email_recipients",
        )
        subject = st.text_input("Asunto", value=default_subject, key="email_subject")

        st.markdown("**Estado del servicio SMTP (solo variables de entorno):**")
        if is_smtp_configured():
            st.success(f"SMTP configurado mediante variables de entorno (`{cfg['host']}`, remitente `{cfg['email_from']}`).")
        else:
            st.info(
                "El envío automático SMTP está en espera de configuración. Para activarlo sin guardar contraseñas en código, "
                "configura las variables de entorno: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` y `DASHBOARD_PUBLIC_URL`."
            )

    with e2:
        body = st.text_area(
            "Cuerpo del correo (resumen ejecutivo + enlace)",
            value=default_body,
            height=260,
            key="email_body",
        )

    recipients = [r.strip() for r in recipients_raw.split(",") if r.strip()]
    eml_bytes = build_eml_bytes(
        recipients=recipients,
        subject=subject,
        body=body,
        sender=cfg["email_from"] or "gestion.operativa@empresa.local",
        pdf_bytes=pdf_bytes if include_pdf else None,
    )

    b1, b2, _ = st.columns([1.3, 1.3, 2.4])
    with b1:
        st.download_button(
            "Descargar borrador de correo (.eml)",
            data=eml_bytes,
            file_name="Resumen_Gestion_Operativa.eml",
            mime="message/rfc822",
            width="stretch",
            key="btn_download_eml",
        )
    with b2:
        if is_smtp_configured():
            if st.button("Enviar correo ahora (SMTP)", key="btn_send_smtp", width="stretch"):
                try:
                    send_email_via_smtp(
                        recipients=recipients,
                        subject=subject,
                        body=body,
                        pdf_bytes=pdf_bytes if include_pdf else None,
                    )
                    st.success("Correo enviado correctamente.")
                except Exception as exc:
                    st.error(f"Error al enviar correo: {exc}")
        else:
            st.button(
                "Enviar correo (requiere configurar SMTP)",
                disabled=True,
                key="btn_send_smtp_disabled",
                width="stretch",
            )
