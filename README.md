# Dashboard Interactivo de Gestión Operativa

Aplicación web interactiva desarrollada en **Python + Streamlit + Pandas + OpenPyXL + Plotly** para el seguimiento de indicadores de desempeño operativo a partir de la base de datos en Excel (`BD_Looker_Studio`).

---

## 1. Estructura del proyecto

```text
c:\Indicadores\
├── data\
│   └── Base_Datos_Looker_Studio_Tablero.xlsx   # Excel fuente original (no se modifica)
├── src\
│   ├── data_loader.py   # Lectura, limpieza de fechas y orden cronológico (Mes y Sem 40 -> Sem 39)
│   ├── rules.py         # Reglas de estado, manejo estricto de nulos y formato por unidad
│   ├── metrics.py       # KPIs y agregaciones sin mezclar unidades incompatibles
│   └── charts.py        # Gráficas corporativas interactivas en Plotly
├── ui\
│   ├── components.py    # Estilos, tarjetas KPI y utilidades de exportación CSV/Excel
│   ├── overview.py      # A. Resumen ejecutivo
│   ├── departments.py   # B. Desempeño por departamento
│   ├── indicators.py    # C. Seguimiento de indicadores
│   ├── trends.py        # D. Evolución semanal y mensual
│   ├── alerts.py        # E. Alertas y seguimiento
│   └── explorer.py      # F. Explorador de datos
├── tests\
│   └── test_rules_and_metrics.py  # Pruebas unitarias de validación
├── app.py               # Punto de entrada principal de Streamlit
├── requirements.txt     # Dependencias del proyecto
└── README.md            # Documentación y guía de ejecución
```

---

## 2. Reglas de cálculo y validación de datos

### Manejo de valores nulos
* Nunca se sustituyen valores nulos (`NaN`/`None`) por `0`.
* Todo registro sin `Meta` o sin `Real` se clasifica como **`Pendiente`** (`Sin resultado real`, `Sin meta definida` o `Sin meta ni resultado`) y **no** se incluye ni en cumplidos ni en incumplidos.

### Porcentaje de cumplimiento sobre registros evaluables
* Un registro es **evaluable** únicamente cuando tiene tanto `Meta` como `Real` definidos.
* El porcentaje de cumplimiento se calcula como:
  $$\text{Cumplimiento (\%)} = \frac{\text{Registros que cumplen}}{\text{Registros evaluables}} \times 100$$
* La interfaz muestra siempre el numerador y denominador (`ej. 34 / 59 evaluables`).
* **No se suman ni promedian** valores de `Real` o `Meta` entre indicadores con distintas unidades (`%`, `L`, `CJS`, `Min`, `UND`).

### Dos modos de evaluación disponibles
1. **Modo Corporativo (`Directo / Indirecto`, activo por defecto):** replica exactamente la lógica de las fórmulas de `BD_Looker_Studio`:
   * **Directo:** cumple si `Real / Meta >= 0.9999` (`Real >= Meta`).
   * **Indirecto** *(Tiempo de Atención, Errores en despacho de PT, Ajustes de Inventario/Insumos, Cumplimiento del Presupuesto)*: cumple si `Real <= Meta` (si `Meta == 0`, cumple solo si `Real == 0`).
   * Los incumplimientos se detallan en **Alerta** (`85% - 99.9%`) y **Crítico** (`< 85%`).
2. **Modo Regla Inicial (`Real >= Meta`):** implementa la regla base `Real >= Meta => Cumple` y muestra una advertencia explícita en indicadores de tipo `Indirecto` cuyo objetivo es reducir el resultado.

### Orden cronológico
* **Meses:** ordenados en secuencia fiscal de `Octubre` a `Septiembre`, evitando la división de semanas de fin de mes en el campo `Mes_Orden`.
* **Semanas:** ordenadas por `Fecha_Inicio` real (`Sem 40` a `Sem 53` de 2026 y `Sem 01` a `Sem 39` de 2027).

---

## 3. Cómo ejecutar localmente

Desde una terminal en `c:\Indicadores`:

```powershell
# 1. Activar el entorno virtual
.\.venv\Scripts\activate

# 2. (Solo si se instala desde cero) Instalar dependencias
pip install -r requirements.txt

# 3. Ejecutar pruebas de validación
pytest -v

# 4. Iniciar la aplicación Streamlit
streamlit run app.py
```

La aplicación se abrirá en `http://localhost:8501`.

### Preparación para publicación
El proyecto está estructurado con `requirements.txt` y rutas relativas (`data/Base_Datos_Looker_Studio_Tablero.xlsx`), listo para desplegarse directamente en **Streamlit Community Cloud**, **Docker** o un servidor interno ejecutando `streamlit run app.py --server.port 8501`.
