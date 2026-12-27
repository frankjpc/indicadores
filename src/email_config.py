"""Módulo de configuración de correos, libreta de destinatarios e historial en SQLite (exclusivo Admin)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from src.db import (
    DB_PATH,
    delete_recipient_db,
    get_dashboard_config,
    list_email_history,
    list_recipients_db,
    log_audit,
    record_email_history,
    save_dashboard_config,
    upsert_recipient_db,
)
from src.email_sender import (
    _sanitize_public_url,
    build_eml_bytes,
    get_smtp_config,
    send_executive_email,
)


def get_email_template_config(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Obtiene la configuración de plantillas de correo desde SQLite."""
    cfg = get_dashboard_config(db_path=db_path)
    smtp = get_smtp_config()
    public_url = _sanitize_public_url(
        cfg.get("email_app_public_url") or smtp.get("app_public_url", "")
    )
    return {
        "asunto_tpl": cfg.get("email_asunto_tpl", "Indicadores de la Gerencia de Operaciones Logística de Planta San Joaquín {ejercicio} ({periodo})"),
        "intro_tpl": cfg.get("email_intro_tpl", ""),
        "firma": cfg.get("email_firma", cfg.get("organizacion", "Gerencia de Operaciones Logísticas")),
        "app_public_url": public_url,
        "incluir_png": bool(cfg.get("email_incluir_png", True)),
        "incluir_pdf": bool(cfg.get("email_incluir_pdf", True)),
    }


def save_email_template_config(
    asunto_tpl: str,
    intro_tpl: str,
    firma: str,
    app_public_url: str,
    incluir_png: bool,
    incluir_pdf: bool,
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """Guarda la plantilla de correos en SQLite con trazabilidad en audit_log."""
    clean_url = _sanitize_public_url(app_public_url)
    save_dashboard_config(
        {
            "email_asunto_tpl": asunto_tpl.strip(),
            "email_intro_tpl": intro_tpl.strip(),
            "email_firma": firma.strip(),
            "email_app_public_url": clean_url,
            "email_incluir_png": bool(incluir_png),
            "email_incluir_pdf": bool(incluir_pdf),
        },
        usuario=usuario,
        db_path=db_path,
    )
    return get_email_template_config(db_path=db_path)


def render_email_template(
    template: str,
    ejercicio: str,
    mes: str,
    semana: Optional[int],
    periodo: str,
    departamento: str,
) -> str:
    """Reemplaza variables {ejercicio}, {mes}, {semana}, {periodo}, {departamento} de forma segura."""
    values = {
        "ejercicio": ejercicio or "",
        "mes": mes or "Todos",
        "semana": f"Sem {semana}" if semana is not None else "Todas",
        "periodo": periodo or "",
        "departamento": departamento or "General",
        "coordinacion": departamento or "General",
    }
    out = template or ""
    for k, v in values.items():
        out = out.replace(f"{{{k}}}", str(v))
    return out


def get_smtp_status_safe() -> dict[str, Any]:
    """Retorna el estado SMTP sin exponer nunca la contraseña."""
    cfg = get_smtp_config()
    return {
        "configured": bool(cfg["configured"]),
        "host": cfg["host"],
        "port": cfg["port"],
        "email_from": cfg["email_from"],
        "app_public_url": cfg["app_public_url"],
    }


def list_recipients(only_active: bool = False, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    return list_recipients_db(only_active=only_active, db_path=db_path)


def save_recipient(
    nombre: str,
    cargo: str,
    departamento: str,
    email: str,
    enviar_por_defecto: bool = True,
    activo: bool = True,
    rec_id: Optional[str] = None,
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> str:
    return upsert_recipient_db(
        nombre=nombre,
        cargo=cargo,
        departamento=departamento,
        email=email,
        enviar_por_defecto=enviar_por_defecto,
        activo=activo,
        rec_id=rec_id,
        usuario=usuario,
        db_path=db_path,
    )


def remove_recipient(rec_id: str, usuario: str = "admin", db_path: Path = DB_PATH) -> bool:
    return delete_recipient_db(rec_id=rec_id, usuario=usuario, db_path=db_path)


def get_email_history(
    estado: Optional[str] = None,
    limit: int = 100,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    return list_email_history(estado=estado, limit=limit, db_path=db_path)


def send_and_log_report(
    to_emails: list[str],
    subject: str,
    intro_text: str,
    kpis: dict[str, Any],
    ejercicio: str,
    periodo_label: str,
    dept_label: str,
    usuario: str = "admin",
    summary_png_bytes: Optional[bytes] = None,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: str = "Reporte_Gestion_Operativa.pdf",
    app_public_url: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> tuple[bool, str]:
    """Envía el correo por SMTP y registra el resultado en historial_envios y audit_log."""
    tpl_cfg = get_email_template_config(db_path=db_path)
    smtp_cfg = get_smtp_config()
    effective_url = _sanitize_public_url(
        app_public_url if app_public_url is not None else tpl_cfg["app_public_url"]
    )
    smtp_override = dict(smtp_cfg)
    smtp_override["app_public_url"] = effective_url

    firma = tpl_cfg.get("firma", "").strip()
    full_intro = f"{intro_text.strip()}\n\n— {firma}" if firma and firma not in intro_text else intro_text

    ok, feedback = send_executive_email(
        to_emails=to_emails,
        subject=subject,
        intro_text=full_intro,
        kpis=kpis,
        ejercicio=ejercicio,
        periodo_label=periodo_label,
        dept_label=dept_label,
        summary_png_bytes=summary_png_bytes if tpl_cfg["incluir_png"] else None,
        pdf_bytes=pdf_bytes if tpl_cfg["incluir_pdf"] else None,
        pdf_filename=pdf_filename,
        smtp_override=smtp_override,
    )

    record_email_history(
        usuario=usuario,
        periodo=f"{ejercicio} · {periodo_label} ({dept_label})",
        asunto=subject,
        destinatarios=to_emails,
        estado="OK" if ok else "ERROR",
        detalle=feedback,
        db_path=db_path,
    )
    log_audit(
        usuario=usuario,
        modulo="correos",
        accion="enviar_reporte",
        valor_anterior="",
        valor_nuevo=f"{'OK' if ok else 'ERROR'} -> {len(to_emails)} dest.: {subject[:100]}",
        db_path=db_path,
    )
    return ok, feedback


def build_draft_eml(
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
    db_path: Path = DB_PATH,
) -> bytes:
    """Construye borrador .eml respetando las preferencias de plantilla en SQLite."""
    tpl_cfg = get_email_template_config(db_path=db_path)
    smtp_cfg = get_smtp_config()
    return build_eml_bytes(
        to_emails=to_emails or ["destinatario@empresa.com"],
        subject=subject,
        intro_text=intro_text,
        kpis=kpis,
        ejercicio=ejercicio,
        periodo_label=periodo_label,
        dept_label=dept_label,
        summary_png_bytes=summary_png_bytes if tpl_cfg["incluir_png"] else None,
        pdf_bytes=pdf_bytes if tpl_cfg["incluir_pdf"] else None,
        pdf_filename=pdf_filename,
        sender_email=smtp_cfg.get("email_from", ""),
        app_public_url=tpl_cfg["app_public_url"],
    )
