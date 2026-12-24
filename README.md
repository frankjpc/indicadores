# Tablero Ejecutivo de Gestión Operativa (Multi-Ejercicio)

Aplicación ejecutiva desarrollada en **Python + Streamlit + Plotly + Matplotlib + fpdf2** para el seguimiento semanal, mensual y anual de indicadores operativos alimentados dinámicamente desde archivos Excel multi-hoja (`Indicadores YYYY - YYYY.xlsx`).

---

## Arquitectura del Proyecto

```text
c:\Indicadores\
├── app.py                        # Punto de entrada, 4 filtros superiores y navegación (3 vistas)
├── requirements.txt              # Dependencias listas para Streamlit Cloud / Render
├── .streamlit/
│   └── config.toml               # Tema corporativo claro (Polar Navy / Gold)
├── data/
│   ├── Indicadores  2026 - 2027.xlsx   # Libro base inicial
│   ├── ejercicios/                     # Persistencia multi-ejercicio (.xlsx + index.json)
│   └── destinatarios.json              # Libreta de destinatarios precargada y editable
├── src/
│   ├── rules.py                  # Fórmulas de cumplimiento, limpieza de errores Excel y formateo
│   ├── excel_parser.py           # Parser 100% dinámico (Tablero, Dist. Semanas y hojas individuales)
│   ├── storage.py                # Gestión multi-ejercicio y libreta de destinatarios
│   ├── metrics.py                # Motor de KPIs, snapshots sincronizados y comparativa interanual
│   ├── charts.py                 # Gráficas Plotly (con soporte garantizado para indicadores pendientes)
│   ├── report_generator.py       # Generación de Resumen PNG (Matplotlib 180 DPI) y PDF Ejecutivo
│   └── email_sender.py           # Envío real por SMTP (CID PNG + PDF adjunto + URL pública) y .eml
├── ui/
│   ├── components.py             # Banner corporativo, tarjetas KPI y badges
│   ├── backgrounds.py            # Fondos visuales discretos por departamento
│   ├── overview.py               # Vista 1: Tablero Ejecutivo + Comparativa Interanual
│   ├── departments.py            # Vista 2: Desempeño por Departamento (integrada en una pantalla)
│   ├── indicators.py             # Vista 3: Seguimiento Individual + Desgloses complementarios
│   └── share.py                  # Exportación PDF/PNG y distribución por correo
└── tests/
    └── test_dashboard_suite.py   # Pruebas unitarias y smoke tests de Streamlit (AppTest)
```

---

## Funcionalidades Clave

1. **Parser Dinámico de Excel (`src/excel_parser.py`):**
   - Lee `Tablero`, `Dist. Semanas` (calendario fiscal **Octubre → Septiembre**, Semanas 40–53 y 1–39) y todas las hojas individuales vinculadas.
   - Sanitiza `#REF!`, `#DIV/0!`, `NaN` o celdas vacías como **Pendiente / Sin Datos** sin lanzar errores.
   - Extrae desgloses complementarios por hoja (`Grupo A/B/C`, `Inv teorico / Cajas Ajust`, `Bs Ajsute / Bs Inv`, `Plan/Real (Bs)`, `Área × Mes`) y cierres históricos anuales.
2. **Filtros Superiores Simplificados:**
   - Únicamente 4 selectores sincronizados: **Ejercicio (Año Fiscal)**, **Mes**, **Semana** (filtrada dinámicamente por Mes con rango de fechas) y **Departamento** (`AyT`, `CT`, `MEI`, `NAC`).
3. **Persistencia Multi-Ejercicio y Comparativa Interanual:**
   - Permite subir archivos de ejercicios anteriores (ej. `Indicadores 2025 - 2026.xlsx`) desde la barra lateral sin sobrescribir el ejercicio vigente, habilitando la comparativa interanual semana a semana / mes a mes.
4. **Reportes Ejecutivos (PDF y PNG) y Correo SMTP Real:**
   - Descarga de **PDF General** o filtrado por **Departamento**, imagen **PNG** ejecutiva y envío directo por **SMTP** con PNG embebido (`cid:`) y PDF adjunto.

---
![alt text](image.png)
## Ejecución Local

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

---

## Control de Acceso por Roles (RBAC) y Panel Admin

La aplicación opera bajo **una sola URL pública** con dos roles:

- **Lector (`viewer` — por defecto):**
  - Cualquier miembro del equipo entra directamente al enlace público sin iniciar sesión.
  - Solo ve los 4 filtros superiores, las 3 vistas principales (*Tablero Ejecutivo*, *Desempeño por Departamento*, *Seguimiento de Indicadores*) y las descargas públicas habilitadas (PDF/CSV).
  - La carga de archivos `.xlsx`, la edición de indicadores, el directorio de correos, el envío SMTP y el Panel Admin están completamente ocultos.
- **Administrador (`admin`):**
  - Entra haciendo clic en el botón discreto **Acceso Admin** al pie de la barra lateral o visitando `?admin=1` en la URL.
  - Al autenticarse, se habilita la vista **Panel Admin** (edición con overrides en SQLite sin dañar el Excel, gestión de correos e historial, configuración visual/Excel y usuarios/auditoría/respaldos) y el botón **Cerrar sesión Admin**.

### Crear la contraseña inicial del Administrador

1. Genera el hash PBKDF2-HMAC-SHA256 seguro desde tu terminal:
   ```powershell
   .\.venv\Scripts\python.exe scripts/generar_hash.py
   ```
2. Copia [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example) como `.streamlit/secrets.toml` (este archivo y `data/app_state.db` están excluidos en `.gitignore`).
3. Pega el bloque `[auth]` generado junto con tu bloque `[smtp]`.

---

## Configuración de Secretos (`.streamlit/secrets.toml`)

Crea el archivo `.streamlit/secrets.toml` (este archivo **no debe subirse a Git**; mantenlo en `.gitignore`):

```toml
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = "587"
SMTP_USER = "tu.correo@empresa.com"
SMTP_PASSWORD = "tu-app-password"
EMAIL_FROM = "tu.correo@empresa.com"
APP_PUBLIC_URL = "https://tu-app-indicadores.streamlit.app"
```

> **Importante:**
> - Para Gmail o Google Workspace, genera una **Contraseña de aplicación** (App Password) con 2FA activado.
> - Para Microsoft 365 / Outlook corporativo, usa `SMTP_HOST = "smtp.office365.com"` y `SMTP_PORT = "587"`.
> - Nunca uses `localhost:8501` en `APP_PUBLIC_URL`; la aplicación filtra automáticamente enlaces locales en correos salientes.

---

## Despliegue en Producción

### Opción A: Streamlit Community Cloud (Recomendado)
1. Sube este repositorio a **GitHub** (asegúrate de incluir `app.py`, `requirements.txt`, `src/`, `ui/`, `.streamlit/config.toml` y `data/Indicadores  2026 - 2027.xlsx`, excluyendo `.streamlit/secrets.toml`).
2. Entra en [share.streamlit.io](https://share.streamlit.io) y pulsa **New app**.
3. Selecciona tu repositorio, rama (`main`) y archivo principal `app.py`.
4. Abre **Advanced settings → Secrets** y pega el contenido de `.streamlit/secrets.toml` con tu `APP_PUBLIC_URL` pública.
5. Pulsa **Deploy**.

### Opción B: Render (Web Service)
1. Crea un nuevo **Web Service** conectado a tu repositorio GitHub.
2. Configura:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `streamlit run app.py --server.port $PORT --server.address 0.0.0.0 --server.headless true`
3. En la pestaña **Environment**, agrega las variables `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `EMAIL_FROM` y `APP_PUBLIC_URL`.
4. Si deseas persistencia permanente de nuevos archivos `.xlsx` subidos desde la web en Render, monta un **Persistent Disk** en `/opt/render/project/src/data`.

---

## Pruebas Automatizadas

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
