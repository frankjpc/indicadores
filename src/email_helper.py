"""Preparación de correos electrónicos ejecutivos usando variables de entorno."""

from __future__ import annotations

import os
import smtplib
from email.message import EmailMessage
from typing import Optional
import pandas as pd

from src.metrics import compute_department_summary, compute_kpis


def get_smtp_config() -> dict[str, str]:
    """Lee configuración SMTP desde variables de entorno (jamás credenciales en código)."""
    return {
        "host": os.environ.get("SMTP_HOST", "").strip(),
        "port": os.environ.get("SMTP_PORT", "587").strip(),
        "user": os.environ.get("SMTP_USER", "").strip(),
        "password": os.environ.get("SMTP_PASSWORD", "").strip(),
        "email_from": os.environ.get("EMAIL_FROM", "").strip(),
        "dashboard_url": os.environ.get("DASHBOARD_PUBLIC_URL", "http://localhost:8501").strip(),
    }


def is_smtp_configured() -> bool:
    cfg = get_smtp_config()
    return bool(cfg["host"] and cfg["user"] and cfg["password"] and cfg["email_from"])


def build_email_content(
    df: pd.DataFrame,
    period_label: str,
    dashboard_url: str,
    include_pdf: bool = True,
) -> tuple[str, str]:
    """Construye asunto y cuerpo del correo ejecutivo sin afirmar interactividad dentro del correo."""
    kpis = compute_kpis(df)
    dept_df = compute_department_summary(df)

    tasa_txt = (
        f"{kpis['tasa_cumplimiento_pct']:.1f}% ({kpis['cumplen']} / {kpis['evaluables']} evaluables)"
        if kpis["tasa_cumplimiento_pct"] is not None
        else "Sin registros evaluables"
    )

    subject = f"Resumen Ejecutivo - Gestión Operativa ({period_label})"

    lines = [
        "Estimado equipo,",
        "",
        f"Se comparte el resumen ejecutivo de Gestión Operativa correspondiente al periodo: {period_label}.",
        "",
        "RESUMEN CONSOLIDADO:",
        f"- Total de registros: {kpis['total_registros']:,}",
        f"- Registros que cumplen: {kpis['cumplen']:,}",
        f"- Registros fuera de meta: {kpis['fuera_de_meta']:,} (Alerta: {kpis['alerta']}, Crítico: {kpis['critico']})",
        f"- Registros pendientes de dato: {kpis['pendientes']:,}",
        f"- % Cumplimiento entre registros evaluables: {tasa_txt}",
        "",
        "DESEMPEÑO POR DEPARTAMENTO:",
    ]

    for _, r in dept_df.iterrows():
        t_d = (
            f"{r['Tasa_Cumplimiento_Pct']:.1f}% ({r['Cumplen']}/{r['Evaluables']} evaluables)"
            if pd.notna(r["Tasa_Cumplimiento_Pct"])
            else "Sin evaluables"
        )
        lines.append(
            f"- {r['Departamento']}: {t_d} | Fuera de meta: {r['Fuera_de_Meta']} | Pendientes: {r['Pendientes']}"
        )

    lines.extend(
        [
            "",
            f"Enlace para consultar el dashboard interactivo (requiere acceso autorizado): {dashboard_url}",
        ]
    )
    if include_pdf:
        lines.append("Se adjunta el resumen ejecutivo estático en formato PDF para lectura directa.")
    lines.extend(["", "Atentamente,", "Gestión Operativa"])

    return subject, "\n".join(lines)


def build_eml_bytes(
    recipients: list[str],
    subject: str,
    body: str,
    sender: str = "reportes@empresa.local",
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: str = "Resumen_Ejecutivo_Gestion_Operativa.pdf",
) -> bytes:
    """Construye un archivo .eml estándar listo para abrir en cualquier cliente de correo."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(recipients) if recipients else ""
    msg.set_content(body)
    if pdf_bytes:
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=pdf_filename,
        )
    return msg.as_bytes()


def send_email_via_smtp(
    recipients: list[str],
    subject: str,
    body: str,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: str = "Resumen_Ejecutivo_Gestion_Operativa.pdf",
) -> None:
    """Envía el correo usando exclusivamente variables de entorno SMTP."""
    cfg = get_smtp_config()
    if not is_smtp_configured():
        raise RuntimeError(
            "Faltan variables de entorno SMTP (SMTP_HOST, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM)."
        )
    if not recipients:
        raise ValueError("Debes indicar al menos un correo destinatario.")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = cfg["email_from"]
    msg["To"] = ", ".join(recipients)
    msg.set_content(body)
    if pdf_bytes:
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=pdf_filename,
        )

    port = int(cfg["port"] or 587)
    with smtplib.SMTP(cfg["host"], port, timeout=15) as server:
        server.starttls()
        server.login(cfg["user"], cfg["password"])
        server.send_message(msg)
