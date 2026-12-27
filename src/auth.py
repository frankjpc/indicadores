"""Autenticación RBAC (viewer / admin) con PBKDF2-HMAC-SHA256, expiración y bloqueo por intentos."""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path
from typing import Any, Optional

from src.db import (
    DB_PATH,
    get_admin_user_with_hash,
    init_db,
    log_audit,
    upsert_admin_user,
)

ROLE_VIEWER = "viewer"
ROLE_ADMIN = "admin"

PBKDF2_ITERATIONS = 260_000
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 120
DEFAULT_TIMEOUT_MINUTES = 60


def hash_password(password: str, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Genera un hash seguro usando librería estándar (PBKDF2-HMAC-SHA256 con salt aleatorio)."""
    if not password:
        raise ValueError("La contraseña no puede estar vacía.")
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        iterations,
    )
    return f"pbkdf2_sha256${iterations}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica una contraseña contra su hash en tiempo constante (hmac.compare_digest)."""
    if not password or not stored_hash:
        return False
    try:
        parts = stored_hash.strip().split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return False
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected_hex = parts[3]
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def _read_auth_setting(key: str, default: str = "") -> str:
    """Lee configuración de [auth] en st.secrets o variables de entorno."""
    try:
        import streamlit as st

        if "auth" in st.secrets and key in st.secrets["auth"]:
            return str(st.secrets["auth"][key]).strip()
        if key in st.secrets:
            return str(st.secrets[key]).strip()
    except Exception:
        pass
    return os.environ.get(key, default).strip()


def get_auth_bootstrap_config() -> dict[str, Any]:
    """Obtiene la configuración inicial del administrador desde secrets/env."""
    admin_user = _read_auth_setting("ADMIN_USER").lower()
    admin_hash = _read_auth_setting("ADMIN_PASSWORD_HASH")
    admin_name = _read_auth_setting("ADMIN_NAME", "Administrador")
    timeout_raw = _read_auth_setting("SESSION_TIMEOUT_MINUTES", str(DEFAULT_TIMEOUT_MINUTES))
    try:
        timeout_min = max(5, int(timeout_raw))
    except ValueError:
        timeout_min = DEFAULT_TIMEOUT_MINUTES
    return {
        "admin_user": admin_user,
        "admin_hash": admin_hash,
        "admin_name": admin_name,
        "timeout_minutes": timeout_min,
        "configured": bool(admin_user and admin_hash),
    }


def ensure_bootstrap_admin(db_path: Path = DB_PATH) -> bool:
    """Si hay credenciales iniciales en secrets/env y el usuario no existe en SQLite, lo registra."""
    init_db(db_path)
    cfg = get_auth_bootstrap_config()
    if not cfg["configured"]:
        return False
    existing = get_admin_user_with_hash(cfg["admin_user"], db_path=db_path)
    if existing is None or (
        not str(existing.get("password_hash", "")).startswith("pbkdf2_sha256$")
        and cfg["admin_hash"].startswith("pbkdf2_sha256$")
    ):
        upsert_admin_user(
            usuario=cfg["admin_user"],
            nombre=cfg["admin_name"],
            password_hash=cfg["admin_hash"],
            rol=ROLE_ADMIN,
            activo=True,
            actor="bootstrap_secrets",
            db_path=db_path,
        )
    return True


def authenticate_credentials(
    username: str,
    password: str,
    db_path: Path = DB_PATH,
) -> tuple[bool, Optional[dict[str, Any]], str]:
    """Valida credenciales contra SQLite (incluyendo el admin bootstrap de secrets.toml)."""
    ensure_bootstrap_admin(db_path=db_path)
    u_clean = (username or "").strip().lower()
    if not u_clean or not password:
        return False, None, "Ingresa usuario y contraseña."

    user_row = get_admin_user_with_hash(u_clean, db_path=db_path)
    if user_row is not None:
        if not user_row.get("activo", False):
            return False, None, "Esta cuenta de administrador está desactivada."
        if verify_password(password, user_row["password_hash"]):
            return True, user_row, "Autenticación exitosa."
        return False, None, "Usuario o contraseña incorrectos."

    # Respaldo directo si aún no se sincronizó en DB
    cfg = get_auth_bootstrap_config()
    if cfg["configured"] and hmac.compare_digest(u_clean, cfg["admin_user"]):
        if verify_password(password, cfg["admin_hash"]):
            return (
                True,
                {"usuario": cfg["admin_user"], "nombre": cfg["admin_name"], "rol": ROLE_ADMIN},
                "Autenticación exitosa.",
            )

    return False, None, "Usuario o contraseña incorrectos."


# ==============================================================================
# GESTIÓN DE SESIÓN EN STREAMLIT
# ==============================================================================


def init_auth_session(db_path: Path = DB_PATH) -> None:
    """Inicializa el estado de sesión RBAC, valida expiración por inactividad y procesa ?admin=1."""
    import streamlit as st

    ensure_bootstrap_admin(db_path=db_path)

    st.session_state.setdefault("auth_role", ROLE_VIEWER)
    st.session_state.setdefault("auth_user", "")
    st.session_state.setdefault("auth_name", "")
    st.session_state.setdefault("auth_last_activity", 0.0)
    st.session_state.setdefault("auth_failed_attempts", 0)
    st.session_state.setdefault("auth_lockout_until", 0.0)
    st.session_state.setdefault("show_admin_login", False)

    # Verificar timeout de sesión por inactividad
    if st.session_state["auth_role"] == ROLE_ADMIN:
        cfg = get_auth_bootstrap_config()
        timeout_sec = cfg["timeout_minutes"] * 60
        last_ts = float(st.session_state.get("auth_last_activity", 0.0))
        now = time.time()
        if last_ts > 0 and (now - last_ts) > timeout_sec:
            prev_user = st.session_state.get("auth_user", "admin")
            logout_admin(reason="Expiración por inactividad", db_path=db_path)
            st.warning(
                f"La sesión de administrador ({prev_user}) expiró por inactividad. "
                "Vuelve a iniciar sesión para acceder al Panel Admin."
            )
        else:
            st.session_state["auth_last_activity"] = now

    # Soportar ?admin=1 mediante st.query_params (API actual de Streamlit)
    try:
        admin_param = str(st.query_params.get("admin", "")).strip().lower()
        if admin_param in {"1", "true", "yes"}:
            if st.session_state["auth_role"] == ROLE_ADMIN:
                st.query_params.pop("admin", None)
            else:
                st.session_state["show_admin_login"] = True
    except Exception:
        pass


def current_role() -> str:
    import streamlit as st

    return str(st.session_state.get("auth_role", ROLE_VIEWER))


def is_admin() -> bool:
    return current_role() == ROLE_ADMIN


def current_user() -> str:
    import streamlit as st

    return str(st.session_state.get("auth_user", ""))


def current_user_name() -> str:
    import streamlit as st

    return str(st.session_state.get("auth_name", ""))


def logout_admin(reason: str = "Cierre manual", db_path: Path = DB_PATH) -> None:
    import streamlit as st

    prev_user = st.session_state.get("auth_user", "")
    if prev_user:
        try:
            log_audit(prev_user, "auth", "logout", "", reason, db_path=db_path)
        except Exception:
            pass
    st.session_state["auth_role"] = ROLE_VIEWER
    st.session_state["auth_user"] = ""
    st.session_state["auth_name"] = ""
    st.session_state["auth_last_activity"] = 0.0
    st.session_state["show_admin_login"] = False
    st.session_state["show_share"] = False
    if st.session_state.get("nav_view") == "Panel Admin":
        st.session_state["pending_nav"] = "Tablero Resumen"


def render_admin_login_view(db_path: Path = DB_PATH) -> None:
    """Renderiza un formulario limpio de inicio de sesión para el rol Admin."""
    import streamlit as st

    cfg = get_auth_bootstrap_config()
    now = time.time()
    lock_until = float(st.session_state.get("auth_lockout_until", 0.0))
    remaining_lock = int(max(0, lock_until - now))

    _, center, _ = st.columns([1.15, 1.35, 1.15])
    with center:
        with st.container(border=True):
            st.html(
                '<div style="text-align:center;margin-bottom:10px;">'
                '<div style="width:48px;height:48px;margin:0 auto 10px auto;border-radius:12px;'
                'background:#E0F4FF;color:#0A2463;display:flex;align-items:center;justify-content:center;'
                'font-size:1.35rem;border:1px solid #BAE6FD;">🔒</div>'
                '<div style="font-family:Plus Jakarta Sans,Inter,sans-serif;font-size:1.32rem;'
                'font-weight:800;color:#0A2463;">Acceso de Administrador</div>'
                '<div style="font-size:0.84rem;color:#64748B;margin-top:4px;">'
                'Inicia sesión para gestionar indicadores, cargar archivos Excel, enviar reportes y configurar el tablero.'
                "</div></div>"
            )

            if remaining_lock > 0:
                st.error(
                    f"Demasiados intentos fallidos. Espera **{remaining_lock} segundos** "
                    "antes de volver a intentarlo."
                )
            else:
                with st.form("admin_login_form"):
                    username = st.text_input("Usuario o correo", placeholder="admin")
                    password = st.text_input("Contraseña", type="password")
                    c_btn1, c_btn2 = st.columns(2, gap="small")
                    with c_btn1:
                        submit = st.form_submit_button("Iniciar sesión", type="primary", width="stretch")
                    with c_btn2:
                        cancel = st.form_submit_button("Cancelar", width="stretch")

                if cancel:
                    st.session_state["show_admin_login"] = False
                    try:
                        st.query_params.pop("admin", None)
                    except Exception:
                        pass
                    st.rerun()

                if submit:
                    ok, user_data, msg = authenticate_credentials(username, password, db_path=db_path)
                    if ok and user_data is not None:
                        st.session_state["auth_role"] = ROLE_ADMIN
                        st.session_state["auth_user"] = user_data["usuario"]
                        st.session_state["auth_name"] = user_data.get("nombre", user_data["usuario"])
                        st.session_state["auth_last_activity"] = time.time()
                        st.session_state["auth_failed_attempts"] = 0
                        st.session_state["auth_lockout_until"] = 0.0
                        st.session_state["show_admin_login"] = False
                        st.session_state["pending_nav"] = "Panel Admin"
                        try:
                            st.query_params.pop("admin", None)
                        except Exception:
                            pass
                        log_audit(user_data["usuario"], "auth", "login_ok", "", "Acceso concedido", db_path=db_path)
                        st.rerun()
                    else:
                        fails = int(st.session_state.get("auth_failed_attempts", 0)) + 1
                        st.session_state["auth_failed_attempts"] = fails
                        log_audit(username or "anonimo", "auth", "login_error", "", msg, db_path=db_path)
                        if fails >= MAX_FAILED_ATTEMPTS:
                            st.session_state["auth_lockout_until"] = time.time() + LOCKOUT_SECONDS
                            st.session_state["auth_failed_attempts"] = 0
                            st.error(
                                f"Se alcanzó el límite de {MAX_FAILED_ATTEMPTS} intentos fallidos. "
                                f"Acceso bloqueado temporalmente por {LOCKOUT_SECONDS} segundos."
                            )
                        else:
                            st.error(f"{msg} (Intento {fails}/{MAX_FAILED_ATTEMPTS})")
