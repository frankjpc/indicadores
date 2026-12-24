"""Script auxiliar para generar un hash PBKDF2-HMAC-SHA256 seguro para .streamlit/secrets.toml."""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

# Permitir ejecutar desde cualquier directorio
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.auth import hash_password


def main() -> None:
    print("=== Generador de Hash Seguro para Administrador (PBKDF2-HMAC-SHA256) ===")
    if len(sys.argv) > 1:
        pwd = sys.argv[1]
    else:
        pwd = getpass.getpass("Ingresa la nueva contraseña de administrador: ")
        confirm = getpass.getpass("Confirma la contraseña: ")
        if pwd != confirm:
            print("ERROR: Las contraseñas no coinciden.", file=sys.stderr)
            sys.exit(1)

    if len(pwd) < 8:
        print("ADVERTENCIA: Se recomienda una contraseña de al menos 8 caracteres.")

    hashed = hash_password(pwd)
    print("\nPega estas líneas en tu archivo .streamlit/secrets.toml (sección [auth]):\n")
    print("[auth]")
    print('ADMIN_USER = "admin"')
    print('ADMIN_NAME = "Administrador"')
    print(f'ADMIN_PASSWORD_HASH = "{hashed}"')
    print("SESSION_TIMEOUT_MINUTES = 60")


if __name__ == "__main__":
    main()
