"""Vista de Exportación (PDF General o por Departamento, Resumen PNG) y Envío de Correo SMTP."""
from __future__ import annotations

from typing import Optional

import pandas as pd
import streamlit as st

from src.email_sender import build_eml_bytes, get_smtp_config, send_executive_email
from src.excel_parser import ParsedWorkbook
from src.metrics import build_period_snapshot, compute_department_summary, compute_kpis
from src.report_generator import build_executive_pdf, build_summary_png
from src.rules import DEPT_DISPLAY_OPTIONS, dept_display_name, parse_dept_filter
from src.storage import delete_recipient, load_recipients, upsert_recipient


def render_share_view(
    wb: ParsedWorkbook,
    mes_selected: str,
    sem_selected: Optional[int],
    default_dept_display: str = "Todos",
    on_close: Optional[callable] = None,
) -> None:
    """Renderiza el centro de reportes PDF/PNG y distribución por correo con libreta editable."""
    top_c1, top_c2 = st.columns([3.5, 1.0])
    with top_c1:
        st.markdown("### Exportar Reporte Ejecutivo (PDF / PNG) y Envío por Correo")
        st.caption(
            "Genera un reporte general o filtrado por coordinación, previsualiza el resumen gráfico "
            "y envíalo directamente por correo SMTP con el PDF adjunto."
        )
    with top_c2:
        if on_close is not None:
            if st.button("← Volver al Tablero", key="share_back_btn", width="stretch"):
                on_close()

    # 1) Selector de alcance del reporte (General o Departamento específico)
    default_idx = (
        DEPT_DISPLAY_OPTIONS.index(default_dept_display)
        if default_dept_display in DEPT_DISPLAY_OPTIONS
        else 0
    )
    scope_display = st.selectbox(
        "Alcance del Reporte (General o por Coordinación)",
        options=DEPT_DISPLAY_OPTIONS,
        index=default_idx,
        key="share_scope_dept",
    )
    scope_code = parse_dept_filter(scope_display)
    scope_label = dept_display_name(scope_code) if scope_code else "General (Todas las Coordinaciones)"

    periodo_parts = []
    if mes_selected and mes_selected != "Todos":
        periodo_parts.append(mes_selected)
    if sem_selected is not None:
        periodo_parts.append(f"Sem {sem_selected}")
    periodo_label = " · ".join(periodo_parts) if periodo_parts else "Acumulado del Ejercicio"

    snapshot_df = build_period_snapshot(
        wb,
        mes=None if mes_selected == "Todos" else mes_selected,
        semana=sem_selected,
        dept_code=scope_code,
    )
    kpis = compute_kpis(snapshot_df, prefix="Eval")
    dept_df = compute_department_summary(snapshot_df, prefix="Eval")

    # Generar PNG y PDF en memoria
    png_bytes = build_summary_png(
        snapshot_df=snapshot_df,
        dept_df=dept_df,
        kpis=kpis,
        ejercicio=wb.ejercicio,
        periodo_label=periodo_label,
        dept_label=scope_label,
    )
    pdf_bytes = build_executive_pdf(
        snapshot_df=snapshot_df,
        dept_df=dept_df,
        kpis=kpis,
        ejercicio=wb.ejercicio,
        periodo_label=periodo_label,
        dept_label=scope_label,
        summary_png_bytes=png_bytes,
    )

    slug_dept = scope_code if scope_code else "General"
    slug_ej = wb.ejercicio.replace(" ", "")
    pdf_filename = f"Reporte_Indicadores_{slug_dept}_{slug_ej}.pdf"
    png_filename = f"Resumen_Ejecutivo_{slug_dept}_{slug_ej}.png"

    # 2) Previsualización y descargas directas
    prev_col, mail_col = st.columns([1.15, 1.0], gap="large")

    with prev_col:
        with st.container(border=True):
            st.markdown("##### Vista Previa del Resumen Ejecutivo (PNG)")
            st.image(
                png_bytes,
                caption=f"Resumen visual · {wb.ejercicio} · {periodo_label} · {scope_label}",
                width="stretch",
            )
            dl1, dl2 = st.columns(2, gap="small")
            with dl1:
                st.download_button(
                    "Descargar PDF Ejecutivo",
                    data=pdf_bytes,
                    file_name=pdf_filename,
                    mime="application/pdf",
                    type="primary",
                    width="stretch",
                    key="share_dl_pdf",
                )
            with dl2:
                st.download_button(
                    "Descargar Imagen PNG",
                    data=png_bytes,
                    file_name=png_filename,
                    mime="image/png",
                    width="stretch",
                    key="share_dl_png",
                )

    with mail_col:
        with st.container(border=True):
            st.markdown("##### Envío de Correo Ejecutivo")
            smtp_cfg = get_smtp_config()
            if smtp_cfg["configured"]:
                st.success(
                    f"SMTP listo ({smtp_cfg['host']}:{smtp_cfg['port']}) · Remitente: {smtp_cfg['email_from']}"
                )
            else:
                st.warning(
                    "SMTP aún no configurado. Agrega `SMTP_HOST`, `SMTP_USER` y `SMTP_PASSWORD` en "
                    "`.streamlit/secrets.toml` o en los secretos de Streamlit Cloud / Render. "
                    "Mientras tanto, puedes descargar el borrador `.eml` listo para enviar."
                )
            if smtp_cfg["app_public_url"]:
                st.caption(f"Enlace en correo: {smtp_cfg['app_public_url']}")
            else:
                st.caption(
                    "Sugerencia: configura `APP_PUBLIC_URL` en los secretos de despliegue para incluir "
                    "el botón directo al tablero en la nube."
                )

            # Libreta de destinatarios precargada y editable
            recipients = load_recipients()
            st.markdown("**Destinatarios sugeridos (marca quienes recibirán el reporte):**")
            selected_emails: list[str] = []
            for rec in recipients:
                rec_dept = rec.get("departamento", "Todos")
                default_checked = bool(rec.get("activo", True)) and (
                    scope_code is None or rec_dept in {"Todos", scope_code}
                )
                label = f"{rec['nombre']} ({rec['cargo']}) — `{rec['email']}`"
                checked = st.checkbox(
                    label,
                    value=default_checked,
                    key=f"share_rec_chk_{scope_code or 'ALL'}_{rec['id']}",
                )
                if checked:
                    selected_emails.append(rec["email"])

            extra_emails_raw = st.text_input(
                "Correos adicionales (separados por coma)",
                placeholder="director@empresa.com, analista@empresa.com",
                key="share_extra_emails",
            )
            if extra_emails_raw.strip():
                selected_emails.extend([e.strip() for e in extra_emails_raw.split(",") if e.strip()])

            default_subject = (
                f"Reporte de Gestión Operativa · {scope_label} · {wb.ejercicio} ({periodo_label})"
            )
            subject = st.text_input("Asunto", value=default_subject, key="share_subject")
            intro_text = st.text_area(
                "Mensaje introductorio",
                value=(
                    f"Estimado equipo, se comparte el resumen ejecutivo de indicadores operativos "
                    f"correspondiente a {periodo_label} del ejercicio {wb.ejercicio} ({scope_label})."
                ),
                height=90,
                key="share_intro",
            )

            btn_c1, btn_c2 = st.columns(2, gap="small")
            with btn_c1:
                if st.button(
                    "Enviar Correo Ahora",
                    type="primary",
                    width="stretch",
                    key="share_send_smtp_btn",
                ):
                    ok, feedback = send_executive_email(
                        to_emails=selected_emails,
                        subject=subject,
                        intro_text=intro_text,
                        kpis=kpis,
                        ejercicio=wb.ejercicio,
                        periodo_label=periodo_label,
                        dept_label=scope_label,
                        summary_png_bytes=png_bytes,
                        pdf_bytes=pdf_bytes,
                        pdf_filename=pdf_filename,
                    )
                    if ok:
                        st.success(feedback)
                    else:
                        st.error(feedback)

            with btn_c2:
                eml_bytes = build_eml_bytes(
                    to_emails=selected_emails or ["destinatario@empresa.com"],
                    subject=subject,
                    intro_text=intro_text,
                    kpis=kpis,
                    ejercicio=wb.ejercicio,
                    periodo_label=periodo_label,
                    dept_label=scope_label,
                    summary_png_bytes=png_bytes,
                    pdf_bytes=pdf_bytes,
                    pdf_filename=pdf_filename,
                    sender_email=smtp_cfg.get("email_from", ""),
                    app_public_url=smtp_cfg.get("app_public_url", ""),
                )
                st.download_button(
                    "Descargar Borrador (.eml)",
                    data=eml_bytes,
                    file_name=f"Borrador_{slug_dept}_{slug_ej}.eml",
                    mime="message/rfc822",
                    width="stretch",
                    key="share_dl_eml",
                )

    # 3) Administrador editable de la libreta de destinatarios
    with st.expander("Gestionar Libreta de Destinatarios (Agregar / Editar / Eliminar)", expanded=False):
        with st.form("add_recipient_form", clear_on_submit=True):
            fc1, fc2, fc3, fc4 = st.columns([1.4, 1.2, 0.9, 1.5])
            with fc1:
                new_nombre = st.text_input("Nombre / Área", placeholder="Ej. Gerencia de Planta")
            with fc2:
                new_cargo = st.text_input("Cargo", placeholder="Ej. Gerente")
            with fc3:
                new_dept = st.selectbox("Coordinación", options=["Todas", "AyT", "COL", "MEI"])
            with fc4:
                new_email = st.text_input("Correo electrónico", placeholder="usuario@empresa.com")
            submitted = st.form_submit_button("Agregar Destinatario", type="primary")
            if submitted:
                if new_nombre.strip() and new_email.strip() and "@" in new_email:
                    upsert_recipient(
                        nombre=new_nombre,
                        cargo=new_cargo or "Contacto",
                        departamento=new_dept,
                        email=new_email,
                        activo=True,
                    )
                    st.success(f"Destinatario '{new_nombre}' guardado en la libreta.")
                    st.rerun()
                else:
                    st.error("Ingresa un nombre y un correo electrónico válido.")

        st.markdown("**Contactos registrados actualmente:**")
        for rec in load_recipients():
            rc1, rc2, rc3, rc4 = st.columns([1.8, 1.6, 0.8, 0.8])
            with rc1:
                st.write(f"**{rec['nombre']}** ({rec['cargo']})")
            with rc2:
                st.code(rec["email"], language=None)
            with rc3:
                st.caption(f"Área: {rec['departamento']}")
            with rc4:
                if st.button("Eliminar", key=f"del_rec_{rec['id']}", width="stretch"):
                    delete_recipient(rec["id"])
                    st.rerun()
