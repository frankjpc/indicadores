"""Capa de persistencia centralizada en SQLite (data/app_state.db) desacoplada para futura migración."""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import tomllib
import urllib.error
import urllib.request
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "app_state.db"
LEGACY_RECIPIENTS_JSON = DATA_DIR / "destinatarios.json"
SECRETS_TOML_PATH = PROJECT_ROOT / ".streamlit" / "secrets.toml"

_INITIALIZED_TARGETS: set[str] = set()

DEFAULT_DASHBOARD_CONFIG: dict[str, Any] = {
    "titulo_principal": "Tablero Ejecutivo de Gestión Operativa",
    "subtitulo": "Visión consolidada de cumplimiento, alertas prioritarias y evolución semanal",
    "organizacion": "Gerencia de Operaciones Logísticas",
    "logo_base64": "",
    "umbral_verde": 100.0,
    "umbral_amarillo": 90.0,
    "mostrar_comparativa": True,
    "mostrar_acumulados": True,
    "permitir_pdf_publico": True,
    "permitir_csv_publico": True,
    "periodo_default_modo": "ultimo_con_datos",  # "ultimo_con_datos" | "manual"
    "periodo_default_ejercicio": "",
    "periodo_default_mes": "Todos",
    "periodo_default_semana": "Todas",
    "ejercicio_principal": "",
    "email_asunto_tpl": "Indicadores de la Gerencia de Operaciones Logística de Planta San Joaquín {ejercicio} ({periodo})",
    "email_intro_tpl": (
        "Estimado equipo, se comparte el resumen de Indicadores de Gestión correspondiente a "
        "{periodo} del ejercicio {ejercicio} — Gerencia de Operaciones Logísticas de Planta San Joaquín"
    ),
    "email_firma": "Gerencia de Operaciones Logísticas de Planta San Joaquín",
    "email_app_public_url": "",
    "email_incluir_png": True,
    "email_incluir_pdf": True,
}


def _now_str() -> str:
    return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _read_turso_credentials() -> tuple[str, str]:
    """Lee TURSO_DATABASE_URL y TURSO_AUTH_TOKEN desde st.secrets, secrets.toml o env."""
    url = ""
    token = ""
    try:
        import streamlit as st

        if "turso" in st.secrets:
            url = str(st.secrets["turso"].get("TURSO_DATABASE_URL", "")).strip()
            token = str(st.secrets["turso"].get("TURSO_AUTH_TOKEN", "")).strip()
        if not url and "TURSO_DATABASE_URL" in st.secrets:
            url = str(st.secrets["TURSO_DATABASE_URL"]).strip()
        if not token and "TURSO_AUTH_TOKEN" in st.secrets:
            token = str(st.secrets["TURSO_AUTH_TOKEN"]).strip()
    except Exception:
        pass

    # Fallback para scripts / pruebas locales fuera de Streamlit runtime
    if (not url or not token) and SECRETS_TOML_PATH.exists():
        try:
            parsed = tomllib.loads(SECRETS_TOML_PATH.read_text(encoding="utf-8"))
            turso_sec = parsed.get("turso", {}) if isinstance(parsed, dict) else {}
            if not url:
                url = str(turso_sec.get("TURSO_DATABASE_URL") or parsed.get("TURSO_DATABASE_URL") or "").strip()
            if not token:
                token = str(turso_sec.get("TURSO_AUTH_TOKEN") or parsed.get("TURSO_AUTH_TOKEN") or "").strip()
        except Exception:
            pass

    if not url:
        url = os.environ.get("TURSO_DATABASE_URL", "").strip()
    if not token:
        token = os.environ.get("TURSO_AUTH_TOKEN", "").strip()

    return url, token


def get_db_backend_info(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Informa qué motor de persistencia está activo (Turso nube vs SQLite local)."""
    url, token = _read_turso_credentials()
    if db_path == DB_PATH and url and token:
        host = url.replace("libsql://", "").replace("https://", "").split("/")[0]
        return {"backend": "turso", "label": f"Turso Cloud ({host})", "configured": True}
    return {"backend": "sqlite", "label": f"SQLite Local ({db_path.name})", "configured": False}


def _encode_hrana_arg(val: Any) -> dict[str, Any]:
    if val is None:
        return {"type": "null"}
    if isinstance(val, bool):
        return {"type": "integer", "value": "1" if val else "0"}
    if isinstance(val, int):
        return {"type": "integer", "value": str(val)}
    if isinstance(val, float):
        return {"type": "float", "value": val}
    return {"type": "text", "value": str(val)}


def _decode_hrana_cell(cell: dict[str, Any]) -> Any:
    ctype = cell.get("type")
    if ctype == "null" or "value" not in cell:
        return None
    val = cell["value"]
    if ctype == "integer":
        return int(val)
    if ctype == "float":
        return float(val)
    return val


class _TursoRow(dict):
    """Fila compatible con acceso por nombre (row['col']) e índice (row[0]) como sqlite3.Row."""

    def __init__(self, cols: list[str], values: list[Any]) -> None:
        super().__init__(zip(cols, values))
        self._values = values

    def __getitem__(self, key: Any) -> Any:
        if isinstance(key, int):
            return self._values[key]
        return super().__getitem__(key)


class _TursoCursor:
    """Cursor liviano sobre la API HTTP Hrana v2 de Turso (cero dependencias nativas)."""

    def __init__(self, endpoint: str, token: str) -> None:
        self._endpoint = endpoint
        self._token = token
        self._rows: list[_TursoRow] = []
        self.rowcount: int = 0

    def execute(self, sql: str, params: Any = ()) -> "_TursoCursor":
        args = [_encode_hrana_arg(p) for p in (params or ())]
        payload = {
            "requests": [
                {"type": "execute", "stmt": {"sql": sql, "args": args}},
                {"type": "close"},
            ]
        }
        req = urllib.request.Request(
            self._endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self._token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Error HTTP Turso ({exc.code}): {detail}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Error de conexión con Turso: {exc.reason}") from exc

        results = body.get("results", [])
        if not results:
            raise RuntimeError("Respuesta vacía del servidor Turso.")
        first = results[0]
        if first.get("type") == "error":
            err_msg = first.get("error", {}).get("message", "Error SQL en Turso")
            raise RuntimeError(f"Turso SQL error: {err_msg}")

        res_obj = first.get("response", {}).get("result", {})
        cols = [c.get("name", f"col_{i}") for i, c in enumerate(res_obj.get("cols", []))]
        raw_rows = res_obj.get("rows", [])
        self._rows = [
            _TursoRow(cols, [_decode_hrana_cell(cell) for cell in r])
            for r in raw_rows
        ]
        self.rowcount = int(res_obj.get("affected_row_count", 0))
        return self

    def fetchone(self) -> Optional[_TursoRow]:
        return self._rows[0] if self._rows else None

    def fetchall(self) -> list[_TursoRow]:
        return list(self._rows)


class _TursoConnection:
    """Conexión compatible con sqlite3.Connection sobre Turso HTTP v2."""

    def __init__(self, database_url: str, auth_token: str) -> None:
        base = database_url.strip()
        if base.startswith("libsql://"):
            base = "https://" + base[len("libsql://") :]
        elif not base.startswith("http"):
            base = "https://" + base
        self._endpoint = base.rstrip("/") + "/v2/pipeline"
        self._token = auth_token.strip()

    def cursor(self) -> _TursoCursor:
        return _TursoCursor(self._endpoint, self._token)

    def execute(self, sql: str, params: Any = ()) -> _TursoCursor:
        return self.cursor().execute(sql, params)

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass

    def close(self) -> None:
        pass


@contextmanager
def get_connection(db_path: Path = DB_PATH) -> Iterator[Any]:
    """Abre conexión a Turso Cloud si está configurado para DB_PATH; si no, SQLite local."""
    url, token = _read_turso_credentials()
    if db_path == DB_PATH and url and token:
        conn = _TursoConnection(url, token)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
        return

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn_sq = sqlite3.connect(str(db_path), timeout=15)
    conn_sq.row_factory = sqlite3.Row
    try:
        yield conn_sq
        conn_sq.commit()
    except Exception:
        conn_sq.rollback()
        raise
    finally:
        conn_sq.close()


def init_db(db_path: Path = DB_PATH, migrate_legacy_json: bool = True) -> None:
    """Inicializa las 7 tablas del estado de la aplicación y migra destinatarios legados si aplica."""
    info = get_db_backend_info(db_path)
    target_key = f"{info['backend']}:{db_path}"
    if target_key in _INITIALIZED_TARGETS:
        return

    with get_connection(db_path) as conn:
        cur = conn.cursor()

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS overrides_indicadores (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ejercicio TEXT NOT NULL,
                indicador TEXT NOT NULL,
                periodo_tipo TEXT NOT NULL,
                periodo_valor TEXT NOT NULL,
                campo TEXT NOT NULL,
                valor_nuevo TEXT,
                nota TEXT DEFAULT '',
                usuario TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(ejercicio, indicador, periodo_tipo, periodo_valor, campo)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS indicadores_custom (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ejercicio TEXT NOT NULL,
                indicador TEXT NOT NULL,
                area_code TEXT NOT NULL DEFAULT 'AyT',
                um TEXT NOT NULL DEFAULT '%',
                tipo TEXT NOT NULL DEFAULT 'Directo',
                activo TEXT NOT NULL DEFAULT 'Si',
                gdd TEXT NOT NULL DEFAULT 'No',
                responsables TEXT DEFAULT '',
                observaciones TEXT DEFAULT '',
                meta_general REAL,
                oculto INTEGER NOT NULL DEFAULT 0,
                es_nuevo INTEGER NOT NULL DEFAULT 1,
                usuario TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(ejercicio, indicador)
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS config_dashboard (
                clave TEXT PRIMARY KEY,
                valor TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS destinatarios (
                id TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                cargo TEXT DEFAULT '',
                departamento TEXT DEFAULT 'Todos',
                email TEXT NOT NULL,
                enviar_por_defecto INTEGER NOT NULL DEFAULT 1,
                activo INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS historial_envios (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_hora TEXT NOT NULL,
                usuario TEXT NOT NULL,
                periodo TEXT NOT NULL,
                asunto TEXT NOT NULL,
                destinatarios TEXT NOT NULL,
                estado TEXT NOT NULL,
                detalle TEXT DEFAULT ''
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS usuarios_admin (
                usuario TEXT PRIMARY KEY,
                nombre TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                rol TEXT NOT NULL DEFAULT 'admin',
                activo INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL
            )
            """
        )

        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS audit_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                fecha_hora TEXT NOT NULL,
                usuario TEXT NOT NULL,
                modulo TEXT NOT NULL,
                accion TEXT NOT NULL,
                valor_anterior TEXT DEFAULT '',
                valor_nuevo TEXT DEFAULT ''
            )
            """
        )

        # Sembrar configuración por defecto si faltan claves
        now = _now_str()
        for k, v in DEFAULT_DASHBOARD_CONFIG.items():
            cur.execute(
                "INSERT OR IGNORE INTO config_dashboard (clave, valor, updated_at) VALUES (?, ?, ?)",
                (k, json.dumps(v, ensure_ascii=False), now),
            )

        # Migrar destinatarios.json legado una sola vez si aplica
        if migrate_legacy_json and db_path == DB_PATH:
            migrated_flag = cur.execute(
                "SELECT valor FROM config_dashboard WHERE clave = '_legacy_recipients_migrated'"
            ).fetchone()
            if migrated_flag is None:
                count = cur.execute("SELECT COUNT(*) FROM destinatarios").fetchone()[0]
                if count == 0 and LEGACY_RECIPIENTS_JSON.exists():
                    try:
                        legacy_data = json.loads(LEGACY_RECIPIENTS_JSON.read_text(encoding="utf-8"))
                        if isinstance(legacy_data, list):
                            for rec in legacy_data:
                                cur.execute(
                                    """
                                    INSERT OR IGNORE INTO destinatarios
                                    (id, nombre, cargo, departamento, email, enviar_por_defecto, activo, updated_at)
                                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                                    """,
                                    (
                                        str(rec.get("id") or f"rec-{uuid.uuid4().hex[:8]}"),
                                        str(rec.get("nombre", "")).strip(),
                                        str(rec.get("cargo", "")).strip(),
                                        str(rec.get("departamento", "Todos")).strip() or "Todos",
                                        str(rec.get("email", "")).strip(),
                                        1 if rec.get("activo", True) else 0,
                                        1,
                                        now,
                                    ),
                                )
                    except (json.JSONDecodeError, OSError):
                        pass
                cur.execute(
                    "INSERT OR IGNORE INTO config_dashboard (clave, valor, updated_at) VALUES (?, ?, ?)",
                    ("_legacy_recipients_migrated", "true", now),
                )
    _INITIALIZED_TARGETS.add(target_key)


# ==============================================================================
# 1. AUDIT LOG
# ==============================================================================


def log_audit(
    usuario: str,
    modulo: str,
    accion: str,
    valor_anterior: Any = "",
    valor_nuevo: Any = "",
    db_path: Path = DB_PATH,
) -> None:
    """Registra una entrada en la bitácora de auditoría."""
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                _now_str(),
                str(usuario or "sistema"),
                str(modulo),
                str(accion),
                str(valor_anterior) if valor_anterior is not None else "",
                str(valor_nuevo) if valor_nuevo is not None else "",
            ),
        )


def list_audit_log(
    modulo: Optional[str] = None,
    usuario: Optional[str] = None,
    limit: int = 200,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if modulo and modulo != "Todos":
        clauses.append("modulo = ?")
        params.append(modulo)
    if usuario and usuario != "Todos":
        clauses.append("usuario = ?")
        params.append(usuario)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    params.append(int(limit))
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM audit_log {where_sql} ORDER BY id DESC LIMIT ?",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


# ==============================================================================
# 2. CONFIGURACIÓN DEL DASHBOARD
# ==============================================================================


def get_dashboard_config(db_path: Path = DB_PATH) -> dict[str, Any]:
    """Devuelve el diccionario completo de configuración del dashboard con valores por defecto."""
    init_db(db_path)
    cfg = dict(DEFAULT_DASHBOARD_CONFIG)
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT clave, valor FROM config_dashboard").fetchall()
    for r in rows:
        k = r["clave"]
        try:
            cfg[k] = json.loads(r["valor"])
        except (json.JSONDecodeError, TypeError):
            cfg[k] = r["valor"]
    return cfg


def save_dashboard_config(
    updates: dict[str, Any],
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    """Actualiza una o varias claves de configuración y registra la auditoría."""
    init_db(db_path)
    current = get_dashboard_config(db_path)
    now = _now_str()
    with get_connection(db_path) as conn:
        for k, v in updates.items():
            old_v = current.get(k)
            if old_v == v:
                continue
            conn.execute(
                """
                INSERT INTO config_dashboard (clave, valor, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor, updated_at = excluded.updated_at
                """,
                (k, json.dumps(v, ensure_ascii=False), now),
            )
            old_str = "[logo]" if k == "logo_base64" and old_v else str(old_v)
            new_str = "[logo actualizado]" if k == "logo_base64" and v else str(v)
            conn.execute(
                """
                INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now, usuario, "config_dashboard", f"actualizar:{k}", old_str[:300], new_str[:300]),
            )
    return get_dashboard_config(db_path)


# ==============================================================================
# 3. OVERRIDES DE INDICADORES E INDICADORES CUSTOM
# ==============================================================================


def list_overrides(
    ejercicio: Optional[str] = None,
    indicador: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    init_db(db_path)
    clauses: list[str] = []
    params: list[Any] = []
    if ejercicio:
        clauses.append("ejercicio = ?")
        params.append(ejercicio)
    if indicador:
        clauses.append("indicador = ?")
        params.append(indicador)
    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            f"SELECT * FROM overrides_indicadores {where_sql} ORDER BY updated_at DESC",
            params,
        ).fetchall()
    return [dict(r) for r in rows]


def upsert_override(
    ejercicio: str,
    indicador: str,
    periodo_tipo: str,
    periodo_valor: str,
    campo: str,
    valor_nuevo: Any,
    usuario: str,
    nota: str = "",
    db_path: Path = DB_PATH,
) -> None:
    """Guarda o actualiza un override manual sobre un indicador sin tocar el Excel."""
    init_db(db_path)
    now = _now_str()
    val_str = "" if valor_nuevo is None else str(valor_nuevo)
    with get_connection(db_path) as conn:
        prev = conn.execute(
            """
            SELECT valor_nuevo FROM overrides_indicadores
            WHERE ejercicio=? AND indicador=? AND periodo_tipo=? AND periodo_valor=? AND campo=?
            """,
            (ejercicio, indicador, periodo_tipo, str(periodo_valor), campo),
        ).fetchone()
        old_val = prev["valor_nuevo"] if prev else "(valor Excel)"
        conn.execute(
            """
            INSERT INTO overrides_indicadores
            (ejercicio, indicador, periodo_tipo, periodo_valor, campo, valor_nuevo, nota, usuario, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(ejercicio, indicador, periodo_tipo, periodo_valor, campo)
            DO UPDATE SET valor_nuevo=excluded.valor_nuevo, nota=excluded.nota,
                          usuario=excluded.usuario, updated_at=excluded.updated_at
            """,
            (ejercicio, indicador, periodo_tipo, str(periodo_valor), campo, val_str, nota, usuario, now),
        )
        conn.execute(
            """
            INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                now,
                usuario,
                "indicadores",
                f"override:{indicador}[{periodo_tipo}:{periodo_valor}].{campo}",
                str(old_val),
                val_str,
            ),
        )


def delete_overrides(
    ejercicio: str,
    indicador: Optional[str] = None,
    periodo_tipo: Optional[str] = None,
    periodo_valor: Optional[str] = None,
    campo: Optional[str] = None,
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> int:
    """Revierte overrides al valor original del Excel (individual, por semana o global)."""
    init_db(db_path)
    clauses = ["ejercicio = ?"]
    params: list[Any] = [ejercicio]
    if indicador:
        clauses.append("indicador = ?")
        params.append(indicador)
    if periodo_tipo:
        clauses.append("periodo_tipo = ?")
        params.append(periodo_tipo)
    if periodo_valor is not None:
        clauses.append("periodo_valor = ?")
        params.append(str(periodo_valor))
    if campo:
        clauses.append("campo = ?")
        params.append(campo)

    where_sql = " AND ".join(clauses)
    with get_connection(db_path) as conn:
        cur = conn.execute(f"DELETE FROM overrides_indicadores WHERE {where_sql}", params)
        deleted = cur.rowcount
        if deleted > 0:
            conn.execute(
                """
                INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    _now_str(),
                    usuario,
                    "indicadores",
                    f"revertir_overrides:{indicador or 'TODOS'}",
                    f"{deleted} override(s)",
                    "Valores originales del Excel",
                ),
            )
    return int(deleted)


def list_custom_indicators(
    ejercicio: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        if ejercicio:
            rows = conn.execute(
                "SELECT * FROM indicadores_custom WHERE ejercicio = ? ORDER BY indicador",
                (ejercicio,),
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM indicadores_custom ORDER BY ejercicio, indicador").fetchall()
    return [dict(r) for r in rows]


def upsert_custom_indicator(
    ejercicio: str,
    indicador: str,
    area_code: str,
    um: str,
    tipo: str,
    activo: str = "Si",
    gdd: str = "No",
    responsables: str = "",
    observaciones: str = "",
    meta_general: Optional[float] = None,
    oculto: bool = False,
    es_nuevo: bool = True,
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> None:
    """Agrega un nuevo indicador desde la UI o marca oculto/visible un indicador del Excel."""
    init_db(db_path)
    now = _now_str()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO indicadores_custom
            (ejercicio, indicador, area_code, um, tipo, activo, gdd, responsables, observaciones,
             meta_general, oculto, es_nuevo, usuario, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(ejercicio, indicador) DO UPDATE SET
                area_code=excluded.area_code, um=excluded.um, tipo=excluded.tipo,
                activo=excluded.activo, gdd=excluded.gdd, responsables=excluded.responsables,
                observaciones=excluded.observaciones, meta_general=excluded.meta_general,
                oculto=excluded.oculto, usuario=excluded.usuario, updated_at=excluded.updated_at
            """,
            (
                ejercicio,
                indicador.strip(),
                area_code,
                um.strip() or "%",
                tipo,
                activo,
                gdd,
                responsables.strip(),
                observaciones.strip(),
                meta_general,
                1 if oculto else 0,
                1 if es_nuevo else 0,
                usuario,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                now,
                usuario,
                "indicadores",
                f"custom_indicador:{indicador}",
                "",
                f"area={area_code}, um={um}, oculto={oculto}, nuevo={es_nuevo}",
            ),
        )


def delete_custom_indicator(
    ejercicio: str,
    indicador: str,
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> bool:
    init_db(db_path)
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "DELETE FROM indicadores_custom WHERE ejercicio = ? AND indicador = ?",
            (ejercicio, indicador),
        )
        if cur.rowcount > 0:
            conn.execute(
                """
                INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_now_str(), usuario, "indicadores", f"eliminar_custom:{indicador}", indicador, ""),
            )
            return True
    return False


# ==============================================================================
# 4. DESTINATARIOS E HISTORIAL DE ENVÍOS
# ==============================================================================


def list_recipients_db(
    only_active: bool = False,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    init_db(db_path)
    sql = "SELECT * FROM destinatarios"
    if only_active:
        sql += " WHERE activo = 1"
    sql += " ORDER BY nombre"
    with get_connection(db_path) as conn:
        rows = conn.execute(sql).fetchall()
    result = []
    for r in rows:
        d = dict(r)
        d["enviar_por_defecto"] = bool(d["enviar_por_defecto"])
        d["activo"] = bool(d["activo"])
        result.append(d)
    return result


def upsert_recipient_db(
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
    init_db(db_path)
    rid = rec_id or f"rec-{uuid.uuid4().hex[:8]}"
    now = _now_str()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO destinatarios
            (id, nombre, cargo, departamento, email, enviar_por_defecto, activo, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                nombre=excluded.nombre, cargo=excluded.cargo, departamento=excluded.departamento,
                email=excluded.email, enviar_por_defecto=excluded.enviar_por_defecto,
                activo=excluded.activo, updated_at=excluded.updated_at
            """,
            (
                rid,
                nombre.strip(),
                cargo.strip(),
                departamento.strip() or "Todos",
                email.strip(),
                1 if enviar_por_defecto else 0,
                1 if activo else 0,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (now, usuario, "correos", f"upsert_destinatario:{email.strip()}", "", f"{nombre} ({departamento})"),
        )
    return rid


def delete_recipient_db(
    rec_id: str,
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> bool:
    init_db(db_path)
    with get_connection(db_path) as conn:
        prev = conn.execute("SELECT email FROM destinatarios WHERE id = ?", (rec_id,)).fetchone()
        cur = conn.execute("DELETE FROM destinatarios WHERE id = ?", (rec_id,))
        if cur.rowcount > 0:
            conn.execute(
                """
                INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_now_str(), usuario, "correos", "eliminar_destinatario", prev["email"] if prev else rec_id, ""),
            )
            return True
    return False


def record_email_history(
    usuario: str,
    periodo: str,
    asunto: str,
    destinatarios: list[str],
    estado: str,
    detalle: str = "",
    db_path: Path = DB_PATH,
) -> None:
    init_db(db_path)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO historial_envios (fecha_hora, usuario, periodo, asunto, destinatarios, estado, detalle)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                _now_str(),
                usuario,
                periodo,
                asunto,
                ", ".join(destinatarios),
                estado,
                detalle[:500],
            ),
        )


def list_email_history(
    estado: Optional[str] = None,
    limit: int = 100,
    db_path: Path = DB_PATH,
) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        if estado and estado != "Todos":
            rows = conn.execute(
                "SELECT * FROM historial_envios WHERE estado = ? ORDER BY id DESC LIMIT ?",
                (estado, int(limit)),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM historial_envios ORDER BY id DESC LIMIT ?",
                (int(limit),),
            ).fetchall()
    return [dict(r) for r in rows]


# ==============================================================================
# 5. USUARIOS ADMIN
# ==============================================================================


def list_admin_users(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT usuario, nombre, rol, activo, created_at FROM usuarios_admin ORDER BY usuario"
        ).fetchall()
    res = []
    for r in rows:
        d = dict(r)
        d["activo"] = bool(d["activo"])
        res.append(d)
    return res


def get_admin_user_with_hash(usuario: str, db_path: Path = DB_PATH) -> Optional[dict[str, Any]]:
    init_db(db_path)
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM usuarios_admin WHERE LOWER(usuario) = LOWER(?)",
            (usuario.strip(),),
        ).fetchone()
    if not row:
        return None
    d = dict(row)
    d["activo"] = bool(d["activo"])
    return d


def upsert_admin_user(
    usuario: str,
    nombre: str,
    password_hash: str,
    rol: str = "admin",
    activo: bool = True,
    actor: str = "sistema",
    db_path: Path = DB_PATH,
) -> None:
    init_db(db_path)
    now = _now_str()
    u_clean = usuario.strip().lower()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO usuarios_admin (usuario, nombre, password_hash, rol, activo, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(usuario) DO UPDATE SET
                nombre=excluded.nombre,
                password_hash=excluded.password_hash,
                rol=excluded.rol,
                activo=excluded.activo
            """,
            (u_clean, nombre.strip(), password_hash, rol, 1 if activo else 0, now),
        )
        conn.execute(
            """
            INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (now, actor, "usuarios_admin", f"upsert_admin:{u_clean}", "", f"nombre={nombre}, activo={activo}"),
        )


def set_admin_user_active(
    usuario: str,
    activo: bool,
    actor: str = "admin",
    db_path: Path = DB_PATH,
) -> bool:
    init_db(db_path)
    u_clean = usuario.strip().lower()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "UPDATE usuarios_admin SET activo = ? WHERE LOWER(usuario) = LOWER(?)",
            (1 if activo else 0, u_clean),
        )
        if cur.rowcount > 0:
            conn.execute(
                """
                INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (_now_str(), actor, "usuarios_admin", f"estado_admin:{u_clean}", "", f"activo={activo}"),
            )
            return True
    return False


# ==============================================================================
# 6. RESPALDO Y RESTAURACIÓN (JSON)
# ==============================================================================


def export_backup_json(db_path: Path = DB_PATH) -> str:
    """Exporta overrides, indicadores custom, config del dashboard y destinatarios en JSON."""
    init_db(db_path)
    payload = {
        "schema_version": 1,
        "exported_at": _now_str(),
        "config_dashboard": get_dashboard_config(db_path),
        "overrides_indicadores": list_overrides(db_path=db_path),
        "indicadores_custom": list_custom_indicators(db_path=db_path),
        "destinatarios": list_recipients_db(db_path=db_path),
    }
    return json.dumps(payload, indent=2, ensure_ascii=False)


def restore_backup_json(
    raw_json: str,
    usuario: str = "admin",
    db_path: Path = DB_PATH,
) -> dict[str, int]:
    """Restaura un respaldo JSON en SQLite y registra la operación en auditoría."""
    init_db(db_path)
    data = json.loads(raw_json)
    if not isinstance(data, dict):
        raise ValueError("El archivo de respaldo no tiene un formato JSON válido.")

    now = _now_str()
    counts = {"config": 0, "overrides": 0, "custom": 0, "destinatarios": 0}

    with get_connection(db_path) as conn:
        cfg = data.get("config_dashboard", {})
        if isinstance(cfg, dict):
            for k, v in cfg.items():
                conn.execute(
                    """
                    INSERT INTO config_dashboard (clave, valor, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor, updated_at=excluded.updated_at
                    """,
                    (k, json.dumps(v, ensure_ascii=False), now),
                )
                counts["config"] += 1

        overrides = data.get("overrides_indicadores", [])
        if isinstance(overrides, list):
            for ov in overrides:
                conn.execute(
                    """
                    INSERT INTO overrides_indicadores
                    (ejercicio, indicador, periodo_tipo, periodo_valor, campo, valor_nuevo, nota, usuario, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(ejercicio, indicador, periodo_tipo, periodo_valor, campo)
                    DO UPDATE SET valor_nuevo=excluded.valor_nuevo, nota=excluded.nota,
                                  usuario=excluded.usuario, updated_at=excluded.updated_at
                    """,
                    (
                        ov["ejercicio"],
                        ov["indicador"],
                        ov["periodo_tipo"],
                        str(ov["periodo_valor"]),
                        ov["campo"],
                        str(ov.get("valor_nuevo", "")),
                        str(ov.get("nota", "")),
                        str(ov.get("usuario", usuario)),
                        str(ov.get("updated_at", now)),
                    ),
                )
                counts["overrides"] += 1

        customs = data.get("indicadores_custom", [])
        if isinstance(customs, list):
            for ci in customs:
                conn.execute(
                    """
                    INSERT INTO indicadores_custom
                    (ejercicio, indicador, area_code, um, tipo, activo, gdd, responsables, observaciones,
                     meta_general, oculto, es_nuevo, usuario, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(ejercicio, indicador) DO UPDATE SET
                        area_code=excluded.area_code, um=excluded.um, tipo=excluded.tipo,
                        activo=excluded.activo, gdd=excluded.gdd, responsables=excluded.responsables,
                        observaciones=excluded.observaciones, meta_general=excluded.meta_general,
                        oculto=excluded.oculto, usuario=excluded.usuario, updated_at=excluded.updated_at
                    """,
                    (
                        ci["ejercicio"],
                        ci["indicador"],
                        ci.get("area_code", "AyT"),
                        ci.get("um", "%"),
                        ci.get("tipo", "Directo"),
                        ci.get("activo", "Si"),
                        ci.get("gdd", "No"),
                        ci.get("responsables", ""),
                        ci.get("observaciones", ""),
                        ci.get("meta_general"),
                        1 if ci.get("oculto") else 0,
                        1 if ci.get("es_nuevo", True) else 0,
                        str(ci.get("usuario", usuario)),
                        str(ci.get("updated_at", now)),
                    ),
                )
                counts["custom"] += 1

        recs = data.get("destinatarios", [])
        if isinstance(recs, list):
            for rec in recs:
                conn.execute(
                    """
                    INSERT INTO destinatarios
                    (id, nombre, cargo, departamento, email, enviar_por_defecto, activo, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(id) DO UPDATE SET
                        nombre=excluded.nombre, cargo=excluded.cargo, departamento=excluded.departamento,
                        email=excluded.email, enviar_por_defecto=excluded.enviar_por_defecto,
                        activo=excluded.activo, updated_at=excluded.updated_at
                    """,
                    (
                        str(rec.get("id") or f"rec-{uuid.uuid4().hex[:8]}"),
                        rec.get("nombre", ""),
                        rec.get("cargo", ""),
                        rec.get("departamento", "Todos"),
                        rec.get("email", ""),
                        1 if rec.get("enviar_por_defecto", True) else 0,
                        1 if rec.get("activo", True) else 0,
                        now,
                    ),
                )
                counts["destinatarios"] += 1

        conn.execute(
            """
            INSERT INTO audit_log (fecha_hora, usuario, modulo, accion, valor_anterior, valor_nuevo)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (now, usuario, "respaldo", "restaurar_backup", "", json.dumps(counts)),
        )
    return counts
