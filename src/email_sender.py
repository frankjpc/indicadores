"""Módulo de envío real de correos ejecutivos por SMTP con resumen PNG embebido (CID) y PDF adjunto."""
from __future__ import annotations

import base64
import json
import os
import re
import smtplib
import ssl
import urllib.error
import urllib.request
from email.message import EmailMessage
from email.utils import make_msgid
from typing import Any, Optional

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _read_secret_or_env(key: str, default: str = "") -> str:
    """Lee una credencial desde st.secrets (priorizando sección [smtp]) o variables de entorno."""
    try:
        import streamlit as st

        if "smtp" in st.secrets and key in st.secrets["smtp"]:
            return str(st.secrets["smtp"][key]).strip()
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return os.environ.get(key, default).strip()


def _sanitize_public_url(url: str) -> str:
    """Garantiza que nunca se expongan enlaces localhost:8501 en correos salientes."""
    cleaned = (url or "").strip()
    if not cleaned:
        return ""
    low = cleaned.lower()
    if "localhost" in low or "127.0.0.1" in low or "0.0.0.0" in low:
        return ""
    return cleaned


def get_smtp_config() -> dict[str, Any]:
    """Obtiene la configuración SMTP y URL pública en la nube sin exponer credenciales."""
    host = _read_secret_or_env("SMTP_HOST")
    port_raw = _read_secret_or_env("SMTP_PORT", "587")
    try:
        port = int(port_raw)
    except ValueError:
        port = 587
    user = _read_secret_or_env("SMTP_USER")
    password = _read_secret_or_env("SMTP_PASSWORD") or _read_secret_or_env("SMTP_PASS")
    email_from = _read_secret_or_env("EMAIL_FROM") or user
    use_ssl_raw = _read_secret_or_env("SMTP_USE_SSL", "")
    use_ssl = use_ssl_raw.lower() in {"1", "true", "yes", "si"} or port == 465
    app_public_url = _sanitize_public_url(
        _read_secret_or_env("APP_PUBLIC_URL") or _read_secret_or_env("DASHBOARD_PUBLIC_URL")
    )
    webhook_url = _read_secret_or_env("GMAIL_WEBHOOK_URL")
    webhook_token = _read_secret_or_env("GMAIL_WEBHOOK_TOKEN")

    configured = bool(webhook_url or (host and user and password))
    return {
        "host": host,
        "port": port,
        "user": user,
        "password": password,
        "email_from": email_from,
        "use_ssl": use_ssl,
        "app_public_url": app_public_url,
        "webhook_url": webhook_url,
        "webhook_token": webhook_token,
        "configured": configured,
    }


def validate_emails(emails: list[str]) -> tuple[list[str], list[str]]:
    """Separa direcciones de correo válidas e inválidas."""
    valid: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()
    for raw in emails:
        e = raw.strip()
        if not e:
            continue
        if _EMAIL_RE.match(e):
            low = e.lower()
            if low not in seen:
                seen.add(low)
                valid.append(e)
        else:
            invalid.append(e)
    return valid, invalid


def build_email_message(
    to_emails: list[str],
    subject: str,
    intro_text: str,
    kpis: dict[str, Any],
    ejercicio: str,
    periodo_label: str,
    dept_label: str,
    summary_png_bytes: Optional[bytes] = None,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: str = "Reporte_Gestion_Operativa.pdf",
    sender_email: str = "",
    app_public_url: str = "",
) -> EmailMessage:
    """Construye un EmailMessage MIME con HTML corporativo, PNG embebido vía CID y PDF adjunto."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender_email or "notificaciones@tablero-operativo.local"
    msg["To"] = ", ".join(to_emails)

    public_url = _sanitize_public_url(app_public_url)
    pct_txt = f"{kpis['pct_cumplimiento']:.1f}%" if kpis.get("pct_cumplimiento") is not None else "S/D"

    plain_lines = [
        f"Tablero de Gestión Operativa — {ejercicio}",
        f"Período: {periodo_label} | Alcance: {dept_label}",
        "",
        intro_text,
        "",
        f"Resumen KPI: {kpis.get('en_meta', 0)} En Meta | {kpis.get('fuera_meta', 0)} Fuera de Meta | "
        f"{kpis.get('pendientes', 0)} Pendientes | Cumplimiento: {pct_txt}",
    ]
    if public_url:
        plain_lines.append("")
        plain_lines.append(f"Acceder al Tablero Interactivo: {public_url}")
    msg.set_content("\n".join(plain_lines))

    img_cid = make_msgid(domain="tablero.operativo")
    img_cid_clean = img_cid[1:-1]

    img_html = ""
    if summary_png_bytes:
        img_html = (
            f'<div style="margin:18px 0;text-align:center;">'
            f'<img src="cid:{img_cid_clean}" alt="Resumen Ejecutivo de Indicadores" '
            f'style="max-width:100%;height:auto;border:1px solid #E2E8F0;border-radius:8px;" />'
            f"</div>"
        )

    cta_html = ""
    if public_url:
        cta_html = (
            f'<div style="text-align:center;margin:22px 0;">'
            f'<a href="{public_url}" target="_blank" '
            f'style="display:inline-block;background-color:#0B2559;color:#FFFFFF;'
            f'text-decoration:none;font-weight:700;padding:12px 26px;border-radius:8px;'
            f'border-bottom:3px solid #F59E0B;font-size:14px;">'
            f"Abrir Tablero Interactivo en la Nube &rarr;</a>"
            f"</div>"
        )

    html_body = f"""<!DOCTYPE html>
<html lang="es">
<body style="margin:0;padding:0;background-color:#F4F6F9;font-family:Segoe UI,Arial,sans-serif;color:#0F172A;">
  <div style="max-width:740px;margin:20px auto;background:#FFFFFF;border-radius:10px;overflow:hidden;border:1px solid #E2E8F0;">
    <div style="background:#0B2559;padding:20px 24px;border-bottom:4px solid #F59E0B;">
      <div style="color:#F59E0B;font-size:11px;font-weight:700;letter-spacing:1px;text-transform:uppercase;">
        Gerencia de Operaciones Logísticas
      </div>
      <h2 style="margin:6px 0 4px 0;color:#FFFFFF;font-size:20px;">Tablero de Gestión Operativa</h2>
      <div style="color:#CBD5E1;font-size:13px;">
        Ejercicio: <strong>{ejercicio}</strong> &nbsp;|&nbsp; Período: <strong>{periodo_label}</strong> &nbsp;|&nbsp; Alcance: <strong>{dept_label}</strong>
      </div>
    </div>
    <div style="padding:22px 24px;">
      <p style="margin-top:0;font-size:14px;line-height:1.55;color:#334155;">{intro_text}</p>
      <table width="100%" cellpadding="10" cellspacing="0" style="border-collapse:collapse;margin:14px 0;background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px;">
        <tr>
          <td align="center" style="border-right:1px solid #E2E8F0;">
            <div style="font-size:11px;color:#64748B;text-transform:uppercase;font-weight:700;">Activos</div>
            <div style="font-size:20px;font-weight:800;color:#0B2559;">{kpis.get('total', 0)}</div>
          </td>
          <td align="center" style="border-right:1px solid #E2E8F0;">
            <div style="font-size:11px;color:#64748B;text-transform:uppercase;font-weight:700;">En Meta</div>
            <div style="font-size:20px;font-weight:800;color:#10B981;">{kpis.get('en_meta', 0)}</div>
          </td>
          <td align="center" style="border-right:1px solid #E2E8F0;">
            <div style="font-size:11px;color:#64748B;text-transform:uppercase;font-weight:700;">Fuera de Meta</div>
            <div style="font-size:20px;font-weight:800;color:#EF4444;">{kpis.get('fuera_meta', 0)}</div>
          </td>
          <td align="center">
            <div style="font-size:11px;color:#64748B;text-transform:uppercase;font-weight:700;">% Cumplimiento</div>
            <div style="font-size:20px;font-weight:800;color:#D97706;">{pct_txt}</div>
          </td>
        </tr>
      </table>
      {img_html}
      {cta_html}
      <p style="font-size:12px;color:#64748B;margin-bottom:0;">
        Se adjunta el reporte ejecutivo completo en formato PDF con el detalle de indicadores y departamentos.
      </p>
    </div>
  </div>
</body>
</html>"""

    msg.add_alternative(html_body, subtype="html")
    html_part = msg.get_payload()[-1]
    if summary_png_bytes:
        html_part.add_related(
            summary_png_bytes,
            maintype="image",
            subtype="png",
            cid=img_cid,
            filename="resumen_ejecutivo.png",
        )

    if pdf_bytes:
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=pdf_filename,
        )

    return msg


def build_eml_bytes(**kwargs: Any) -> bytes:
    """Genera un archivo borrador .eml listo para abrir en Outlook/Mail."""
    msg = build_email_message(**kwargs)
    return msg.as_bytes()


def _send_via_gmail_webhook(
    webhook_url: str,
    webhook_token: str,
    to_emails: list[str],
    subject: str,
    plain_body: str,
    html_body: str,
    summary_png_bytes: Optional[bytes],
    pdf_bytes: Optional[bytes],
    pdf_filename: str,
) -> tuple[bool, str]:
    """Envía el correo por HTTPS (puerto 443) usando Google Apps Script de la propia cuenta Gmail."""
    payload: dict[str, Any] = {
        "token": webhook_token,
        "to": ", ".join(to_emails),
        "subject": subject,
        "plainBody": plain_body,
        "htmlBody": html_body,
        "pdfFilename": pdf_filename,
        "pngBase64": base64.b64encode(summary_png_bytes).decode("ascii") if summary_png_bytes else "",
        "pdfBase64": base64.b64encode(pdf_bytes).decode("ascii") if pdf_bytes else "",
    }
    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                data = json.loads(raw)
                if data.get("ok"):
                    return True, f"Correo enviado exitosamente vía Gmail HTTPS a {len(to_emails)} destinatario(s)."
                return False, f"Error en Gmail Apps Script: {data.get('error', raw[:200])}"
            except json.JSONDecodeError:
                if resp.status == 200:
                    return True, f"Correo enviado exitosamente vía Gmail HTTPS a {len(to_emails)} destinatario(s)."
                return False, f"Respuesta inesperada de Gmail Apps Script ({resp.status})."
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        return False, f"Error HTTP al conectar con Gmail Apps Script ({exc.code}): {detail[:200]}"
    except Exception as exc:
        return False, f"Error al conectar con Gmail Apps Script: {exc}"


def send_executive_email(
    to_emails: list[str],
    subject: str,
    intro_text: str,
    kpis: dict[str, Any],
    ejercicio: str,
    periodo_label: str,
    dept_label: str,
    summary_png_bytes: Optional[bytes] = None,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: str = "Reporte_Gestion_Operativa.pdf",
    smtp_override: Optional[dict[str, Any]] = None,
) -> tuple[bool, str]:
    """Envía el correo vía Gmail Apps Script (HTTPS 443) si está configurado, o vía SMTP."""
    valid_to, invalid_to = validate_emails(to_emails)
    if not valid_to:
        return False, "No se indicaron correos destinatarios válidos."

    cfg = smtp_override if smtp_override is not None else get_smtp_config()
    if not cfg.get("configured"):
        return (
            False,
            "Falta configurar las credenciales de correo en .streamlit/secrets.toml.",
        )

    msg = build_email_message(
        to_emails=valid_to,
        subject=subject,
        intro_text=intro_text,
        kpis=kpis,
        ejercicio=ejercicio,
        periodo_label=periodo_label,
        dept_label=dept_label,
        summary_png_bytes=summary_png_bytes,
        pdf_bytes=pdf_bytes,
        pdf_filename=pdf_filename,
        sender_email=cfg.get("email_from") or cfg.get("user", ""),
        app_public_url=cfg.get("app_public_url", ""),
    )

    # Priorizar envío por HTTPS (Google Apps Script) si está configurado (100% compatible con Streamlit Cloud)
    webhook_url = str(cfg.get("webhook_url", "")).strip()
    if webhook_url:
        plain_part = msg.get_body(preferencelist=("plain",))
        html_part = msg.get_body(preferencelist=("html",))
        plain_txt = plain_part.get_content() if plain_part else intro_text
        html_txt = html_part.get_content() if html_part else ""
        # Normalizar el CID dinámico a 'resumen_semanal' para inlineImages de Apps Script
        html_txt = re.sub(r'src="cid:[^"]+"', 'src="cid:resumen_semanal"', html_txt)
        ok, fb = _send_via_gmail_webhook(
            webhook_url=webhook_url,
            webhook_token=str(cfg.get("webhook_token", "")).strip(),
            to_emails=valid_to,
            subject=subject,
            plain_body=plain_txt,
            html_body=html_txt,
            summary_png_bytes=summary_png_bytes,
            pdf_bytes=pdf_bytes,
            pdf_filename=pdf_filename,
        )
        if ok and invalid_to:
            fb += f" (Se omitieron direcciones inválidas: {', '.join(invalid_to)})"
        return ok, fb

    def _attempt_send(use_ssl_mode: bool, target_port: int) -> None:
        ctx = ssl.create_default_context()
        if use_ssl_mode:
            with smtplib.SMTP_SSL(host, target_port, timeout=25, context=ctx) as server:
                server.ehlo()
                server.login(cfg["user"], password_clean)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, target_port, timeout=25) as server:
                server.ehlo()
                server.starttls(context=ctx)
                server.ehlo()
                server.login(cfg["user"], password_clean)
                server.send_message(msg)

    try:
        host = cfg["host"]
        port = int(cfg.get("port", 587))
        password_clean = str(cfg["password"]).replace(" ", "")
        primary_ssl = bool(cfg.get("use_ssl") or port == 465)
        try:
            _attempt_send(primary_ssl, port)
        except (smtplib.SMTPServerDisconnected, OSError):
            # Reintento automático alternando 587 (STARTTLS) <-> 465 (SSL)
            fallback_ssl = not primary_ssl
            fallback_port = 465 if fallback_ssl else 587
            _attempt_send(fallback_ssl, fallback_port)
    except Exception as exc:
        user_domain = cfg["user"].split("@")[-1] if "@" in str(cfg.get("user", "")) else "sin-dominio"
        return False, f"Error al enviar correo SMTP ({host}:{port}, @{user_domain}): {exc}"

    warn = f" (Se omitieron direcciones inválidas: {', '.join(invalid_to)})" if invalid_to else ""
    return True, f"Correo enviado exitosamente a {len(valid_to)} destinatario(s).{warn}"
