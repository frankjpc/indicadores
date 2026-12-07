"""Persistencia multi-ejercicio (histórico de archivos Excel) y libreta de destinatarios."""
from __future__ import annotations

import datetime as dt
import json
import re
import uuid
from pathlib import Path
from typing import Any, Optional

from src.excel_parser import ParsedWorkbook, parse_excel_workbook

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
EJERCICIOS_DIR = DATA_DIR / "ejercicios"
INDEX_FILE = EJERCICIOS_DIR / "index.json"
RECIPIENTS_FILE = DATA_DIR / "destinatarios.json"
DEFAULT_SEED_FILE = DATA_DIR / "Indicadores  2026 - 2027.xlsx"

DEFAULT_RECIPIENTS: list[dict[str, Any]] = [
    {
        "id": "rec-gerencia-log",
        "nombre": "Gerencia de Operaciones Logísticas",
        "cargo": "Gerente de Planta / Operaciones",
        "departamento": "Todos",
        "email": "gerencia.operaciones@empresaspolar.com",
        "activo": True,
    },
    {
        "id": "rec-jefatura-ayt",
        "nombre": "Jefatura de Abastecimiento y Transporte",
        "cargo": "Jefe de Área (AyT)",
        "departamento": "AyT",
        "email": "jefatura.ayt@empresaspolar.com",
        "activo": True,
    },
    {
        "id": "rec-coord-ct",
        "nombre": "Coordinación de Operaciones Logística",
        "cargo": "Coordinador de Turno (CT)",
        "departamento": "CT",
        "email": "coordinacion.operaciones@empresaspolar.com",
        "activo": True,
    },
    {
        "id": "rec-jefatura-mei",
        "nombre": "Jefatura de Materiales Estratégicos",
        "cargo": "Jefe de Área (MEI)",
        "departamento": "MEI",
        "email": "jefatura.mei@empresaspolar.com",
        "activo": True,
    },
    {
        "id": "rec-control-gestion",
        "nombre": "Analista de Control de Gestión",
        "cargo": "Control de Indicadores",
        "departamento": "Todos",
        "email": "control.gestion@empresaspolar.com",
        "activo": False,
    },
]


def _slugify_ejercicio(ejercicio: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z]+", "_", ejercicio.strip()).strip("_")
    return slug or "ejercicio"


def _read_index(index_path: Path = INDEX_FILE) -> dict[str, dict[str, Any]]:
    if not index_path.exists():
        return {}
    try:
        data = json.loads(index_path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (json.JSONDecodeError, OSError):
        return {}
    return {}


def _write_index(index_data: dict[str, dict[str, Any]], index_path: Path = INDEX_FILE) -> None:
    index_path.parent.mkdir(parents=True, exist_ok=True)
    index_path.write_text(
        json.dumps(index_data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def ensure_storage_initialized(
    ejercicios_dir: Path = EJERCICIOS_DIR,
    index_path: Path = INDEX_FILE,
    recipients_path: Path = RECIPIENTS_FILE,
    seed_file: Path = DEFAULT_SEED_FILE,
) -> None:
    """Inicializa directorios de persistencia, siembra el ejercicio base y la libreta de destinatarios."""
    ejercicios_dir.mkdir(parents=True, exist_ok=True)
    recipients_path.parent.mkdir(parents=True, exist_ok=True)

    index_data = _read_index(index_path)
    # Limpiar entradas cuyo archivo físico ya no exista
    valid_index = {
        k: v for k, v in index_data.items() if Path(v.get("file_path", "")).exists()
    }
    if len(valid_index) != len(index_data):
        _write_index(valid_index, index_path)
        index_data = valid_index

    if not index_data and seed_file.exists():
        save_uploaded_exercise(
            file_bytes=seed_file.read_bytes(),
            original_name=seed_file.name,
            ejercicios_dir=ejercicios_dir,
            index_path=index_path,
        )

    if not recipients_path.exists():
        save_recipients(DEFAULT_RECIPIENTS, recipients_path=recipients_path)


def save_uploaded_exercise(
    file_bytes: bytes,
    original_name: str,
    ejercicio_override: Optional[str] = None,
    ejercicios_dir: Path = EJERCICIOS_DIR,
    index_path: Path = INDEX_FILE,
) -> tuple[dict[str, Any], ParsedWorkbook]:
    """Valida, parsea y guarda un archivo Excel bajo su Ejercicio Fiscal sin sobrescribir otros ejercicios."""
    parsed = parse_excel_workbook(file_bytes, source_name=original_name)
    ejercicio = (ejercicio_override or parsed.ejercicio).strip()
    parsed.ejercicio = ejercicio

    ejercicios_dir.mkdir(parents=True, exist_ok=True)
    slug = _slugify_ejercicio(ejercicio)
    target_path = ejercicios_dir / f"Indicadores_{slug}.xlsx"
    target_path.write_bytes(file_bytes)

    now_iso = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = {
        "ejercicio": ejercicio,
        "original_name": original_name,
        "file_path": str(target_path),
        "updated_at": now_iso,
        "indicadores_count": int(len(parsed.tablero_df)),
        "semanas_count": int(len(parsed.calendar_df)),
        "tablero_mes_ref": parsed.tablero_mes_ref,
        "tablero_sem_ref": parsed.tablero_sem_ref,
    }

    index_data = _read_index(index_path)
    index_data[ejercicio] = entry
    _write_index(index_data, index_path)
    return entry, parsed


def list_ejercicios(
    ejercicios_dir: Path = EJERCICIOS_DIR,
    index_path: Path = INDEX_FILE,
) -> list[dict[str, Any]]:
    """Lista los ejercicios almacenados ordenados del más reciente al más antiguo."""
    ensure_storage_initialized(ejercicios_dir=ejercicios_dir, index_path=index_path)
    index_data = _read_index(index_path)
    entries = [v for v in index_data.values() if Path(v.get("file_path", "")).exists()]
    entries.sort(key=lambda item: item.get("ejercicio", ""), reverse=True)
    return entries


def load_exercise_workbook(
    ejercicio: str,
    ejercicios_dir: Path = EJERCICIOS_DIR,
    index_path: Path = INDEX_FILE,
) -> ParsedWorkbook:
    """Carga y parsea el libro Excel persistido para el ejercicio indicado."""
    ensure_storage_initialized(ejercicios_dir=ejercicios_dir, index_path=index_path)
    index_data = _read_index(index_path)
    if ejercicio not in index_data:
        raise FileNotFoundError(f"No se encontró el ejercicio '{ejercicio}' en el almacenamiento local.")
    entry = index_data[ejercicio]
    fpath = Path(entry["file_path"])
    if not fpath.exists():
        raise FileNotFoundError(f"Archivo no encontrado para '{ejercicio}': {fpath}")
    parsed = parse_excel_workbook(fpath, source_name=entry.get("original_name", fpath.name))
    parsed.ejercicio = ejercicio
    return parsed


def delete_exercise(
    ejercicio: str,
    index_path: Path = INDEX_FILE,
) -> bool:
    """Elimina un ejercicio almacenado y su archivo asociado."""
    index_data = _read_index(index_path)
    if ejercicio not in index_data:
        return False
    fpath = Path(index_data[ejercicio].get("file_path", ""))
    if fpath.exists():
        try:
            fpath.unlink()
        except OSError:
            pass
    del index_data[ejercicio]
    _write_index(index_data, index_path)
    return True


# --- Libreta de Destinatarios Persistente ---


def load_recipients(recipients_path: Path = RECIPIENTS_FILE) -> list[dict[str, Any]]:
    """Carga la lista de destinatarios precargados y editables."""
    if not recipients_path.exists():
        save_recipients(DEFAULT_RECIPIENTS, recipients_path=recipients_path)
        return [dict(r) for r in DEFAULT_RECIPIENTS]
    try:
        data = json.loads(recipients_path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
    except (json.JSONDecodeError, OSError):
        pass
    return [dict(r) for r in DEFAULT_RECIPIENTS]


def save_recipients(
    recipients: list[dict[str, Any]],
    recipients_path: Path = RECIPIENTS_FILE,
) -> None:
    """Persiste la lista de destinatarios en JSON."""
    recipients_path.parent.mkdir(parents=True, exist_ok=True)
    recipients_path.write_text(
        json.dumps(recipients, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def upsert_recipient(
    nombre: str,
    cargo: str,
    departamento: str,
    email: str,
    activo: bool = True,
    rec_id: Optional[str] = None,
    recipients_path: Path = RECIPIENTS_FILE,
) -> list[dict[str, Any]]:
    """Agrega o actualiza un destinatario en la libreta persistente."""
    recipients = load_recipients(recipients_path=recipients_path)
    email_clean = email.strip()
    if rec_id:
        for rec in recipients:
            if rec.get("id") == rec_id:
                rec["nombre"] = nombre.strip()
                rec["cargo"] = cargo.strip()
                rec["departamento"] = departamento.strip() or "Todos"
                rec["email"] = email_clean
                rec["activo"] = bool(activo)
                save_recipients(recipients, recipients_path=recipients_path)
                return recipients

    new_rec = {
        "id": rec_id or f"rec-{uuid.uuid4().hex[:8]}",
        "nombre": nombre.strip(),
        "cargo": cargo.strip(),
        "departamento": departamento.strip() or "Todos",
        "email": email_clean,
        "activo": bool(activo),
    }
    recipients.append(new_rec)
    save_recipients(recipients, recipients_path=recipients_path)
    return recipients


def delete_recipient(
    rec_id: str,
    recipients_path: Path = RECIPIENTS_FILE,
) -> list[dict[str, Any]]:
    """Elimina un destinatario por su ID."""
    recipients = [r for r in load_recipients(recipients_path=recipients_path) if r.get("id") != rec_id]
    save_recipients(recipients, recipients_path=recipients_path)
    return recipients
