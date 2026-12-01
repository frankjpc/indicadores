# Tablero Ejecutivo Interactivo de Gestión Operativa

Aplicación web ejecutiva desarrollada en **Python + Streamlit + Pandas + OpenPyXL + Plotly + FPDF2**, diseñada en formato panorámico **16:9 (1920×1080)** para proyección en televisión y uso en computadora a partir del archivo Excel fuente (`BD_Looker_Studio`).

---

## 1. Estructura del proyecto

```text
c:\Indicadores\
├── .streamlit\config.toml   # Tema corporativo claro y alto contraste
├── data\
│   └── Base_Datos_Looker_Studio_Tablero.xlsx   # Excel original (intacto)
├── src\
│   ├── data_loader.py       # Lectura, normalización de fechas y orden cronológico
│   ├── rules.py             # Reglas de estado, nulos estrictos y formato por unidad
│   ├── metrics.py           # KPIs y agregaciones sin mezclar unidades incompatibles
│   ├── charts.py            # Gráficas de líneas interactivas en Plotly
│   ├── report_pdf.py        # Generación de Resumen Ejecutivo en PDF (fpdf2)
│   └── email_helper.py      # Preparación de borrador .eml y envío SMTP por variables de entorno
├── ui\
│   ├── backgrounds.py       # Fondos vectoriales SVG discretos por departamento
│   ├── components.py        # Estilos TV 16:9, tarjetas KPI y utilidades CSV/Excel
│   ├── overview.py          # Tablero Ejecutivo TV 16:9 en una sola pantalla
│   ├── detail_view.py       # Vista de detalle interactiva por clic (indicador o departamento)
│   ├── departments.py       # Desempeño por departamento y sus indicadores
│   ├── indicators.py        # Seguimiento individual de indicadores
│   ├── trends.py            # Evolución semanal y mensual en líneas
│   ├── alerts.py            # Alertas de incumplimientos y registros pendientes
│   ├── explorer.py          # Explorador de datos y exportación CSV/Excel
│   └── share.py             # Enlace al dashboard, PDF ejecutivo y correo electrónico
├── tests\
│   ├── test_rules_and_metrics.py
│   └── test_app_smoke.py
├── app.py                   # Punto de entrada principal
└── requirements.txt
```

---

## 2. Reglas de cálculo y datos

* **Sin reemplazo de nulos por cero:** Todo registro sin `Meta` o sin `Real` se clasifica como **`Pendiente`** (`Sin resultado real`, `Sin meta definida` o `Sin meta ni resultado`).
* **Porcentaje de cumplimiento sobre evaluables:**
  $$\text{Cumplimiento (\%)} = \frac{\text{Registros que cumplen}}{\text{Registros evaluables}} \times 100$$
* **Sin mezcla de unidades:** Nunca se suman ni promedian `Real` o `Meta` entre indicadores con distintas unidades (`%`, `L`, `CJS`, `Min`, `UND`).
* **Modos de evaluación:**
  * **Corporativo (`Directo` / `Indirecto`):** usa `Tipo_Indicador` del Excel (`Directo`: `Real >= Meta`; `Indirecto`: `Real <= Meta`, con manejo de `Meta = 0`).
  * **Regla inicial (`Real >= Meta`):** documentada con advertencia explícita para indicadores indirectos.

---

## 3. Exportación a PDF y correo electrónico (variables de entorno)

La aplicación **no almacena contraseñas ni tokens en el código**. Para habilitar el envío SMTP directo, configura las siguientes variables de entorno antes de ejecutar Streamlit:

```powershell
$env:DASHBOARD_PUBLIC_URL="https://tu-dashboard.streamlit.app"
$env:SMTP_HOST="smtp.tuempresa.com"
$env:SMTP_PORT="587"
$env:SMTP_USER="reportes@tuempresa.com"
$env:SMTP_PASSWORD="tu_clave_de_aplicacion"
$env:EMAIL_FROM="reportes@tuempresa.com"
```

Si no se configura SMTP, siempre puedes descargar el **Resumen Ejecutivo (.pdf)** o el **borrador de correo (.eml)** con asunto, resumen, enlace y PDF adjunto para abrirlo directamente en Outlook o Gmail.

---

## 4. Cómo ejecutar y probar localmente

```powershell
cd c:\Indicadores
.\.venv\Scripts\activate
pytest -v
streamlit run app.py
```
