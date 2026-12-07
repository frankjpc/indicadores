"""Parser dinámico para libros Excel multi-hoja de Indicadores (ej. Indicadores 2026 - 2027.xlsx)."""
from __future__ import annotations

import datetime as dt
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional, Union

import numpy as np
import openpyxl
import pandas as pd

from src.rules import (
    FISCAL_MONTH_INDEX,
    FISCAL_MONTH_ORDER,
    apply_evaluation_rules,
    clean_numeric,
    clean_text,
    classify_compliance,
    dept_display_name,
    is_excel_error,
    normalize_dept_code,
    normalize_indicator_type,
    normalize_key,
    normalize_month_name,
    normalize_yes_no,
)

# Patrón para extraer nombres de hoja de fórmulas Excel: 'Nombre Hoja'!A1 o Hoja!A1
_SHEET_REF_RE = re.compile(r"(?:'([^']+)'|([A-Za-z0-9_áéíóúÁÉÍÓÚñÑ&.\-]+))!")
_YEAR_RANGE_RE = re.compile(r"(20\d{2})\s*[-–/]\s*(20\d{2})")


@dataclass
class ParsedWorkbook:
    """Estructura normalizada extraída de un archivo Excel de Indicadores."""

    ejercicio: str
    source_name: str
    tablero_mes_ref: str
    tablero_sem_ref: Optional[int]
    calendar_df: pd.DataFrame
    tablero_df: pd.DataFrame
    weekly_df: pd.DataFrame
    monthly_df: pd.DataFrame
    indicators_meta: dict[str, dict[str, Any]] = field(default_factory=dict)
    breakdowns: dict[str, pd.DataFrame] = field(default_factory=dict)
    historical_df: pd.DataFrame = field(default_factory=pd.DataFrame)


def _to_date(val: Any) -> Optional[dt.date]:
    """Convierte celda Excel a datetime.date o None si es error/vacío."""
    if val is None or is_excel_error(val):
        return None
    if isinstance(val, dt.datetime):
        return val.date()
    if isinstance(val, dt.date):
        return val
    if isinstance(val, str):
        s = val.strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return dt.datetime.strptime(s, fmt).date()
            except ValueError:
                continue
    return None


def _format_week_label(semana: int, inicio: Optional[dt.date], fin: Optional[dt.date]) -> str:
    """Formato legible: 'Sem 43 (19/10 - 25/10)'."""
    if inicio and fin:
        return f"Sem {semana} ({inicio.strftime('%d/%m')} - {fin.strftime('%d/%m')})"
    return f"Sem {semana}"


def _parse_calendar(wb_val: openpyxl.Workbook) -> pd.DataFrame:
    """Extrae el calendario fiscal desde la hoja 'Dist. Semanas' respetando orden Octubre -> Septiembre."""
    sheet_name = None
    for name in wb_val.sheetnames:
        if "dist" in normalize_key(name) and "semana" in normalize_key(name):
            sheet_name = name
            break
    if sheet_name is None:
        return pd.DataFrame(
            columns=[
                "Semana",
                "Mes",
                "Inicio",
                "Fin",
                "Orden_Semana",
                "Orden_Mes",
                "Semana_Label",
            ]
        )

    ws = wb_val[sheet_name]
    # Detectar fila de encabezados (Semana, Mes, Inicio, Fin)
    header_row = 2
    col_map: dict[str, int] = {}
    for r in range(1, min(10, ws.max_row + 1)):
        found: dict[str, int] = {}
        for c in range(1, min(10, ws.max_column + 1)):
            k = normalize_key(ws.cell(r, c).value)
            if k == "semana":
                found["semana"] = c
            elif k == "mes":
                found["mes"] = c
            elif k == "inicio":
                found["inicio"] = c
            elif k == "fin":
                found["fin"] = c
        if "semana" in found and "mes" in found:
            header_row = r
            col_map = found
            break

    col_sem = col_map.get("semana", 2)
    col_mes = col_map.get("mes", 3)
    col_ini = col_map.get("inicio", 4)
    col_fin = col_map.get("fin", 5)

    rows: list[dict[str, Any]] = []
    orden = 0
    for r in range(header_row + 1, ws.max_row + 1):
        sem_val = clean_numeric(ws.cell(r, col_sem).value)
        mes_val = normalize_month_name(ws.cell(r, col_mes).value)
        if sem_val is None or not mes_val:
            continue
        sem_int = int(round(sem_val))
        ini = _to_date(ws.cell(r, col_ini).value)
        fin = _to_date(ws.cell(r, col_fin).value)
        orden += 1
        rows.append(
            {
                "Semana": sem_int,
                "Mes": mes_val,
                "Inicio": ini,
                "Fin": fin,
                "Orden_Semana": orden,
                "Orden_Mes": FISCAL_MONTH_INDEX.get(mes_val, 99),
                "Semana_Label": _format_week_label(sem_int, ini, fin),
            }
        )

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values("Orden_Semana").reset_index(drop=True)
    return df


def _detect_fiscal_year(calendar_df: pd.DataFrame, source_name: str) -> str:
    """Detecta el Ejercicio Fiscal ('YYYY - YYYY') desde Dist. Semanas o nombre del archivo."""
    if not calendar_df.empty:
        starts = [d for d in calendar_df["Inicio"].tolist() if isinstance(d, dt.date)]
        ends = [d for d in calendar_df["Fin"].tolist() if isinstance(d, dt.date)]
        if starts and ends:
            # El inicio puede caer a finales de septiembre del año inicial (ej. 2026-09-28)
            start_year = starts[0].year
            end_year = ends[-1].year
            if end_year == start_year + 1:
                return f"{start_year} - {end_year}"
            return f"{start_year} - {start_year + 1}"

    match = _YEAR_RANGE_RE.search(source_name or "")
    if match:
        return f"{match.group(1)} - {match.group(2)}"

    return "2026 - 2027"


def _extract_referenced_sheet(ws_formula: openpyxl.worksheet.worksheet.Worksheet, row_idx: int, valid_sheets: set[str]) -> Optional[str]:
    """Inspecciona las fórmulas de una fila en Tablero para descubrir la hoja destino."""
    candidate_cols = [7, 9, 10, 13, 14, 17, 18, 21, 23]  # G, I, J, M, N, Q, R, U, W
    counts: dict[str, int] = {}
    for col in candidate_cols:
        val = ws_formula.cell(row_idx, col).value
        if isinstance(val, str) and "!" in val and "[1]" not in val:
            for m in _SHEET_REF_RE.finditer(val):
                sname = m.group(1) or m.group(2)
                if sname and sname in valid_sheets and normalize_key(sname) not in {"tablero", "dist. semanas"}:
                    counts[sname] = counts.get(sname, 0) + 1
    if not counts:
        return None
    return max(counts.items(), key=lambda item: item[1])[0]


def _match_sheet_by_name(indicator_name: str, wb_val: openpyxl.Workbook, valid_sheets: list[str]) -> Optional[str]:
    """Respaldo para emparejar un indicador de Tablero con su hoja si no hay fórmula directa."""
    target = normalize_key(indicator_name)
    if not target:
        return None
    for sname in valid_sheets:
        if normalize_key(sname) == target:
            return sname
    for sname in valid_sheets:
        ws = wb_val[sname]
        b2 = normalize_key(ws["B2"].value)
        if b2 and (b2 == target or target in b2 or b2 in target):
            return sname
    return None


def _parse_tablero(
    wb_val: openpyxl.Workbook,
    wb_f: openpyxl.Workbook,
) -> tuple[pd.DataFrame, str, Optional[int]]:
    """Extrae la hoja Tablero de forma dinámica."""
    tablero_name = None
    for name in wb_val.sheetnames:
        if normalize_key(name) == "tablero":
            tablero_name = name
            break
    if tablero_name is None:
        return pd.DataFrame(), "", None

    ws_v = wb_val[tablero_name]
    ws_f = wb_f[tablero_name]

    # Mes y Semana de referencia en cabecera (C7:D7 y C9:D9 típicamente)
    mes_ref = normalize_month_name(ws_v["D7"].value)
    sem_ref_num = clean_numeric(ws_v["D9"].value)
    sem_ref = int(round(sem_ref_num)) if sem_ref_num is not None else None

    # Detectar fila de encabezados (contiene "Indicador" y "UM")
    header_row = 11
    for r in range(8, min(20, ws_v.max_row + 1)):
        row_keys = [normalize_key(ws_v.cell(r, c).value) for c in range(1, min(26, ws_v.max_column + 1))]
        if any("indicador" in k for k in row_keys) and any(k == "um" for k in row_keys):
            header_row = r
            break

    valid_sheet_list = [
        s for s in wb_val.sheetnames if normalize_key(s) not in {"tablero", "dist. semanas"}
    ]
    valid_sheet_set = set(valid_sheet_list)

    rows: list[dict[str, Any]] = []
    for r in range(header_row + 1, ws_v.max_row + 1):
        # El nombre del indicador puede estar en col C (3) o B (2)
        ind_name = clean_text(ws_v.cell(r, 3).value) or clean_text(ws_v.cell(r, 2).value)
        if not ind_name:
            continue

        activo_raw = normalize_yes_no(ws_v.cell(r, 1).value)
        area_code = normalize_dept_code(ws_v.cell(r, 6).value)
        um = clean_text(ws_v.cell(r, 7).value)

        sem_meta = clean_numeric(ws_v.cell(r, 9).value)
        sem_real = clean_numeric(ws_v.cell(r, 10).value)
        mes_meta = clean_numeric(ws_v.cell(r, 13).value)
        mes_real = clean_numeric(ws_v.cell(r, 14).value)
        anu_meta = clean_numeric(ws_v.cell(r, 17).value)
        anu_real = clean_numeric(ws_v.cell(r, 18).value)

        tipo = normalize_indicator_type(ws_v.cell(r, 21).value)
        gdd = normalize_yes_no(ws_v.cell(r, 23).value)

        sheet_ref = _extract_referenced_sheet(ws_f, r, valid_sheet_set)
        if sheet_ref is None:
            sheet_ref = _match_sheet_by_name(ind_name, wb_val, valid_sheet_list)

        sem_est, sem_sub, sem_cump = classify_compliance(sem_meta, sem_real, tipo)
        mes_est, mes_sub, mes_cump = classify_compliance(mes_meta, mes_real, tipo)
        anu_est, anu_sub, anu_cump = classify_compliance(anu_meta, anu_real, tipo)

        rows.append(
            {
                "Row_Idx": r,
                "Activo": activo_raw or "Si",
                "Indicador": ind_name,
                "Area_Code": area_code,
                "Departamento": dept_display_name(area_code),
                "UM": um,
                "Tipo": tipo,
                "GDD": gdd or "No",
                "Hoja": sheet_ref or "",
                "Sem_Meta": sem_meta,
                "Sem_Real": sem_real,
                "Sem_Cumplimiento": sem_cump,
                "Sem_Estado": sem_est,
                "Sem_Subestado": sem_sub,
                "Mes_Meta": mes_meta,
                "Mes_Real": mes_real,
                "Mes_Cumplimiento": mes_cump,
                "Mes_Estado": mes_est,
                "Mes_Subestado": mes_sub,
                "Anual_Meta": anu_meta,
                "Anual_Real": anu_real,
                "Anual_Cumplimiento": anu_cump,
                "Anual_Estado": anu_est,
                "Anual_Subestado": anu_sub,
            }
        )

    return pd.DataFrame(rows), mes_ref, sem_ref


def _extract_sheet_metadata(ws: openpyxl.worksheet.worksheet.Worksheet, fallback_name: str, fallback_um: str, fallback_tipo: str, fallback_gdd: str) -> dict[str, Any]:
    """Extrae metadatos de las filas superiores (2-11) de una hoja de indicador."""
    nombre = clean_text(ws["B2"].value) or fallback_name
    unidad = clean_text(ws["B4"].value) or fallback_um
    meta_general = clean_numeric(ws["E4"].value)
    tipo_raw = clean_text(ws["B6"].value)
    tipo = normalize_indicator_type(tipo_raw) if tipo_raw else fallback_tipo
    responsables = clean_text(ws["B8"].value)

    # Observaciones pueden estar en B11 o B10
    obs = clean_text(ws["B11"].value) or clean_text(ws["B10"].value)

    # Gestión de Desempeño puede estar en I4, K4, H4, O4
    gdd = ""
    for cell_ref in ("K4", "I4", "H4", "O4"):
        candidate = normalize_yes_no(ws[cell_ref].value)
        if candidate:
            gdd = candidate
            break
    if not gdd:
        gdd = fallback_gdd

    return {
        "Nombre_Hoja": ws.title,
        "Indicador_Hoja": nombre,
        "Unidad": unidad,
        "Meta_General": meta_general,
        "Tipo": tipo,
        "Responsables": responsables,
        "Observaciones": obs,
        "GDD": gdd,
    }


def _find_table_header_row(ws: openpyxl.worksheet.worksheet.Worksheet) -> int:
    """Detecta la fila de encabezado principal de la tabla (usualmente fila 15 o 13)."""
    for r in range(10, min(20, ws.max_row + 1)):
        b_key = normalize_key(ws.cell(r, 2).value)
        if b_key in {"semana", "area", "mes"}:
            return r
    return 15


def _extract_historical_block(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    indicator_name: str,
    area_code: str,
    unidad: str,
    tipo: str,
) -> list[dict[str, Any]]:
    """Extrae la tabla histórica interanual (ej. 2021 - 2022 ... 2025 - 2026) si existe en la hoja."""
    records: list[dict[str, Any]] = []
    for r in range(28, min(55, ws.max_row + 1)):
        for c in range(8, min(20, ws.max_column + 1)):
            if normalize_key(ws.cell(r, c).value) == "periodo":
                # Encontrado bloque histórico: cols c=Periodo, c+1=Meta/Plan, c+2=Real, c+3=Cumplimiento
                for rr in range(r + 1, min(r + 15, ws.max_row + 1)):
                    per_txt = clean_text(ws.cell(rr, c).value)
                    if not per_txt:
                        break
                    if not _YEAR_RANGE_RE.search(per_txt):
                        # Ignorar filas mensuales tipo Oct-26 que vienen debajo
                        continue
                    meta_v = clean_numeric(ws.cell(rr, c + 1).value)
                    real_v = clean_numeric(ws.cell(rr, c + 2).value)
                    if meta_v is None and real_v is None:
                        continue
                    est, sub, ratio = classify_compliance(meta_v, real_v, tipo)
                    records.append(
                        {
                            "Indicador": indicator_name,
                            "Area_Code": area_code,
                            "Departamento": dept_display_name(area_code),
                            "Unidad": unidad,
                            "Tipo": tipo,
                            "Periodo": per_txt,
                            "Meta": meta_v,
                            "Real": real_v,
                            "Cumplimiento": ratio,
                            "Estado": est,
                            "Subestado": sub,
                        }
                    )
                return records
    return records


def _parse_indicator_sheet(
    ws: openpyxl.worksheet.worksheet.Worksheet,
    tablero_row: dict[str, Any],
    calendar_df: pd.DataFrame,
    ejercicio: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]], Optional[pd.DataFrame], list[dict[str, Any]]]:
    """Parsea una hoja individual: metadatos, serie semanal, serie mensual, desglose e histórico."""
    ind_name = tablero_row["Indicador"]
    area_code = tablero_row["Area_Code"]
    dept_name = tablero_row["Departamento"]
    meta_info = _extract_sheet_metadata(
        ws,
        fallback_name=ind_name,
        fallback_um=tablero_row["UM"],
        fallback_tipo=tablero_row["Tipo"],
        fallback_gdd=tablero_row["GDD"],
    )
    unidad = meta_info["Unidad"] or tablero_row["UM"]
    tipo = meta_info["Tipo"] or tablero_row["Tipo"]
    meta_general = meta_info["Meta_General"]

    # Mapa calendario por número de semana para reparar fechas #REF!
    cal_by_sem: dict[int, dict[str, Any]] = {}
    if not calendar_df.empty:
        for row in calendar_df.to_dict("records"):
            cal_by_sem[int(row["Semana"])] = row

    header_row = _find_table_header_row(ws)
    headers_by_col: dict[int, str] = {}
    for c in range(1, min(26, ws.max_column + 1)):
        h = clean_text(ws.cell(header_row, c).value)
        if h:
            headers_by_col[c] = h

    weekly_rows: list[dict[str, Any]] = []
    monthly_rows: list[dict[str, Any]] = []
    breakdown_df: Optional[pd.DataFrame] = None

    b_header_key = normalize_key(ws.cell(header_row, 2).value)
    first_data_b = clean_text(ws.cell(header_row + 1, 2).value)

    # --- CASO 1: Auditorías de Proceso (Tabla izquierda Área x Mes, derecha resumen mensual) ---
    if b_header_key == "area":
        area_records: list[dict[str, Any]] = []
        for r in range(header_row + 1, ws.max_row + 1):
            a_name = clean_text(ws.cell(r, 2).value)
            m_name = normalize_month_name(ws.cell(r, 3).value)
            if not a_name and not m_name:
                if r > header_row + 5:
                    break
                continue
            if not a_name or not m_name:
                continue
            m_val = clean_numeric(ws.cell(r, 4).value)
            r_val = clean_numeric(ws.cell(r, 5).value)
            est, _, ratio = classify_compliance(m_val, r_val, tipo)
            area_records.append(
                {
                    "Área": a_name,
                    "Mes": m_name,
                    "Orden_Mes": FISCAL_MONTH_INDEX.get(m_name, 99),
                    "Meta": m_val,
                    "Real": r_val,
                    "Cumplimiento": ratio,
                    "Estado": est,
                }
            )
        if area_records:
            breakdown_df = pd.DataFrame(area_records).sort_values(["Orden_Mes", "Área"]).drop(columns=["Orden_Mes"]).reset_index(drop=True)

        # Tabla resumen mensual en columnas H:K (8..11)
        for r in range(header_row + 1, header_row + 20):
            m_raw = clean_text(ws.cell(r, 8).value)
            if not m_raw or normalize_key(m_raw).startswith("total"):
                continue
            m_name = normalize_month_name(m_raw)
            if m_name not in FISCAL_MONTH_INDEX:
                continue
            m_val = clean_numeric(ws.cell(r, 9).value)
            r_val = clean_numeric(ws.cell(r, 10).value)
            # Evitar falsos ceros si ningún área tiene dato real en ese mes
            if r_val == 0.0 and area_records:
                month_reals = [x["Real"] for x in area_records if x["Mes"] == m_name and x["Real"] is not None]
                if not month_reals:
                    r_val = None
            monthly_rows.append(
                {
                    "Ejercicio": ejercicio,
                    "Indicador": ind_name,
                    "Area_Code": area_code,
                    "Departamento": dept_name,
                    "UM": unidad,
                    "Tipo": tipo,
                    "Mes": m_name,
                    "Orden_Mes": FISCAL_MONTH_INDEX[m_name],
                    "Meta": m_val,
                    "Real": r_val,
                }
            )

    # --- CASO 2: Hojas solo mensuales (Malas Cargas, Cumplimiento del Presupuesto) ---
    elif normalize_month_name(first_data_b) in FISCAL_MONTH_INDEX:
        # Detectar columnas Meta y Real (cuidado con doble "Real" en Cumplimiento del Presupuesto: Bs y %)
        meta_col = None
        real_col = None
        extra_cols: list[tuple[int, str]] = []
        # Analizar columnas B..H
        cols_in_block = [c for c in sorted(headers_by_col.keys()) if 2 <= c <= 9]
        real_candidates = [c for c in cols_in_block if normalize_key(headers_by_col[c]) == "real"]
        meta_candidates = [c for c in cols_in_block if normalize_key(headers_by_col[c]) in {"meta", "plan"}]

        if len(real_candidates) >= 2:
            # Caso Cumplimiento del Presupuesto: col D es Real(Bs), col E es Meta(%), col F es Real(%)
            real_col = real_candidates[-1]
            meta_col = next((c for c in meta_candidates if normalize_key(headers_by_col[c]) == "meta"), meta_candidates[-1])
            for c in cols_in_block:
                if c not in {2, meta_col, real_col} and "cumpl" not in normalize_key(headers_by_col[c]):
                    lbl = headers_by_col[c]
                    if c == real_candidates[0]:
                        lbl = "Real (Bs)"
                    elif normalize_key(lbl) == "plan":
                        lbl = "Plan (Bs)"
                    extra_cols.append((c, lbl))
        else:
            meta_col = next((c for c in meta_candidates if normalize_key(headers_by_col[c]) == "meta"), meta_candidates[0] if meta_candidates else 3)
            real_col = real_candidates[0] if real_candidates else (meta_col + 1)
            for c in cols_in_block:
                if c not in {2, meta_col, real_col} and "cumpl" not in normalize_key(headers_by_col[c]):
                    extra_cols.append((c, headers_by_col[c]))

        bd_records: list[dict[str, Any]] = []
        for r in range(header_row + 1, header_row + 20):
            m_raw = clean_text(ws.cell(r, 2).value)
            if not m_raw or normalize_key(m_raw).startswith("total"):
                continue
            m_name = normalize_month_name(m_raw)
            if m_name not in FISCAL_MONTH_INDEX:
                continue
            m_val = clean_numeric(ws.cell(r, meta_col).value)
            r_val = clean_numeric(ws.cell(r, real_col).value)

            # En Malas Cargas / Presupuesto: si Plan y Real base están vacíos, no contar 0 como dato real
            if extra_cols and r_val == 0.0:
                extra_vals = [clean_numeric(ws.cell(r, ec).value) for ec, _ in extra_cols]
                if all(v is None or v == 0.0 for v in extra_vals):
                    r_val = None

            monthly_rows.append(
                {
                    "Ejercicio": ejercicio,
                    "Indicador": ind_name,
                    "Area_Code": area_code,
                    "Departamento": dept_name,
                    "UM": unidad,
                    "Tipo": tipo,
                    "Mes": m_name,
                    "Orden_Mes": FISCAL_MONTH_INDEX[m_name],
                    "Meta": m_val if m_val is not None else meta_general,
                    "Real": r_val,
                }
            )
            if extra_cols:
                rec: dict[str, Any] = {"Mes": m_name}
                for ec, elbl in extra_cols:
                    rec[elbl] = clean_numeric(ws.cell(r, ec).value)
                rec["Meta"] = m_val
                rec["Real"] = r_val
                bd_records.append(rec)

        if bd_records:
            breakdown_df = pd.DataFrame(bd_records)

    # --- CASO 3: Hojas estándar con tabla semanal izquierda + tabla resumen mensual derecha ---
    else:
        # Detectar división entre tabla izquierda (semanal) y tabla derecha (mensual)
        # Buscamos un segundo encabezado "Semana" o "Mes" a la derecha (col >= 9)
        right_start_col = None
        for c in range(9, min(22, ws.max_column + 1)):
            hk = normalize_key(ws.cell(header_row, c).value)
            if hk in {"semana", "mes"}:
                # Verificar que la fila siguiente tenga un nombre de mes
                nxt = normalize_month_name(ws.cell(header_row + 1, c).value)
                if nxt in FISCAL_MONTH_INDEX:
                    right_start_col = c
                    break

        left_end = (right_start_col - 1) if right_start_col else min(13, ws.max_column)

        # Identificar columnas de tabla semanal (izquierda)
        left_cols = {c: headers_by_col[c] for c in headers_by_col if 2 <= c <= left_end}
        col_sem = 2
        col_ini = next((c for c, h in left_cols.items() if normalize_key(h) == "inicio"), 3)
        col_fin = next((c for c, h in left_cols.items() if normalize_key(h) == "fin"), 4)
        col_mes = next((c for c, h in left_cols.items() if normalize_key(h) == "mes"), 5)
        col_meta = next((c for c, h in left_cols.items() if normalize_key(h) in {"meta", "plan"}), 6)
        col_real = next((c for c, h in left_cols.items() if normalize_key(h) == "real"), 7)
        col_cump = next((c for c, h in left_cols.items() if "cumpl" in normalize_key(h)), None)

        # Columnas complementarias de desglose dentro de la tabla izquierda o al extremo derecho
        core_left = {col_sem, col_ini, col_fin, col_mes, col_meta, col_real}
        if col_cump:
            core_left.add(col_cump)
        extra_left_cols = [(c, h) for c, h in sorted(left_cols.items()) if c not in core_left]

        # También buscar bloques de desglose a la derecha de la tabla mensual (ej. Ajuste Inv PT O:R o Tiempo Atención R:T)
        extra_right_weekly_cols: list[tuple[int, str]] = []
        if right_start_col:
            # La tabla mensual suele ocupar 4 columnas (Mes, Meta/Plan, Real, Cumplimiento)
            # Revisar columnas más allá de right_start_col + 3
            for c in range(right_start_col + 4, min(24, ws.max_column + 1)):
                h = clean_text(ws.cell(header_row, c).value)
                if h and normalize_key(h) not in {"semana", "mes", "cumplimiento", "dias habiles", "plan diario"}:
                    extra_right_weekly_cols.append((c, h))

        bd_weekly_records: list[dict[str, Any]] = []
        valid_reals_by_month: dict[str, int] = {}

        for r in range(header_row + 1, ws.max_row + 1):
            sem_num = clean_numeric(ws.cell(r, col_sem).value)
            if sem_num is None:
                # Si ya pasamos la tabla semanal (más de 50 filas), parar
                if r > header_row + 55:
                    break
                continue
            sem_int = int(round(sem_num))
            cal_info = cal_by_sem.get(sem_int, {})

            mes_name = normalize_month_name(ws.cell(r, col_mes).value) or cal_info.get("Mes", "")
            if mes_name not in FISCAL_MONTH_INDEX:
                continue

            ini = _to_date(ws.cell(r, col_ini).value) or cal_info.get("Inicio")
            fin = _to_date(ws.cell(r, col_fin).value) or cal_info.get("Fin")
            orden_sem = cal_info.get("Orden_Semana", len(weekly_rows) + 1)

            m_val = clean_numeric(ws.cell(r, col_meta).value)
            r_val = clean_numeric(ws.cell(r, col_real).value)

            # Si no hay meta en la fila, usar meta general si existe
            if m_val is None and meta_general is not None:
                m_val = meta_general

            if r_val is not None:
                valid_reals_by_month[mes_name] = valid_reals_by_month.get(mes_name, 0) + 1

            weekly_rows.append(
                {
                    "Ejercicio": ejercicio,
                    "Indicador": ind_name,
                    "Area_Code": area_code,
                    "Departamento": dept_name,
                    "UM": unidad,
                    "Tipo": tipo,
                    "Semana": sem_int,
                    "Semana_Label": _format_week_label(sem_int, ini, fin),
                    "Mes": mes_name,
                    "Inicio": ini,
                    "Fin": fin,
                    "Orden_Semana": orden_sem,
                    "Orden_Mes": FISCAL_MONTH_INDEX[mes_name],
                    "Meta": m_val,
                    "Real": r_val,
                }
            )

            # Capturar desglose complementario si existen columnas adicionales con datos
            if extra_left_cols or extra_right_weekly_cols:
                rec: dict[str, Any] = {
                    "Semana": sem_int,
                    "Mes": mes_name,
                }
                has_any_bd = False
                for ec, elbl in extra_left_cols:
                    v = clean_numeric(ws.cell(r, ec).value)
                    rec[elbl] = v
                    if v is not None:
                        has_any_bd = True
                for ec, elbl in extra_right_weekly_cols:
                    # En Tiempo de Atención R:T es mensual (12 filas); en Ajuste Inv PT O:Q es semanal (53 filas)
                    v = clean_numeric(ws.cell(r, ec).value)
                    rec[elbl] = v
                    if v is not None:
                        has_any_bd = True
                if has_any_bd:
                    bd_weekly_records.append(rec)

        if bd_weekly_records:
            bd_df = pd.DataFrame(bd_weekly_records)
            # Eliminar columnas completamente vacías
            bd_df = bd_df.dropna(axis=1, how="all")
            if len(bd_df.columns) > 2:
                breakdown_df = bd_df.reset_index(drop=True)

        # Parsear tabla resumen mensual derecha
        if right_start_col:
            r_meta_col = right_start_col + 1
            r_real_col = right_start_col + 2
            # Verificar encabezados de la tabla derecha por si el orden varía
            for offset in range(1, 5):
                hk = normalize_key(ws.cell(header_row, right_start_col + offset).value)
                if hk in {"meta", "plan"}:
                    r_meta_col = right_start_col + offset
                elif hk == "real":
                    r_real_col = right_start_col + offset

            for r in range(header_row + 1, header_row + 16):
                m_raw = clean_text(ws.cell(r, right_start_col).value)
                if not m_raw or normalize_key(m_raw).startswith("total"):
                    continue
                m_name = normalize_month_name(m_raw)
                if m_name not in FISCAL_MONTH_INDEX:
                    continue
                m_val = clean_numeric(ws.cell(r, r_meta_col).value)
                r_val = clean_numeric(ws.cell(r, r_real_col).value)

                # Evitar falsos ceros de SUMIF cuando no existe ningún dato real semanal en ese mes
                if r_val == 0.0 and valid_reals_by_month.get(m_name, 0) == 0:
                    r_val = None
                if m_val == 0.0 and valid_reals_by_month.get(m_name, 0) == 0 and meta_general is None:
                    # En Despacho TLB/CD cuando Plan semanal está vacío, SUMIF da 0
                    week_metas = [x["Meta"] for x in weekly_rows if x["Mes"] == m_name and x["Meta"] is not None]
                    if not week_metas:
                        m_val = None

                monthly_rows.append(
                    {
                        "Ejercicio": ejercicio,
                        "Indicador": ind_name,
                        "Area_Code": area_code,
                        "Departamento": dept_name,
                        "UM": unidad,
                        "Tipo": tipo,
                        "Mes": m_name,
                        "Orden_Mes": FISCAL_MONTH_INDEX[m_name],
                        "Meta": m_val if m_val is not None else meta_general,
                        "Real": r_val,
                    }
                )

    historical_rows = _extract_historical_block(ws, ind_name, area_code, unidad, tipo)
    return meta_info, weekly_rows, monthly_rows, breakdown_df, historical_rows


def parse_excel_workbook(source: Union[str, Path, bytes, io.BytesIO], source_name: str = "") -> ParsedWorkbook:
    """Parsea dinámicamente un archivo Excel de Indicadores y retorna un ParsedWorkbook completo."""
    if isinstance(source, (str, Path)):
        path = Path(source)
        raw_bytes = path.read_bytes()
        resolved_name = source_name or path.name
    elif isinstance(source, bytes):
        raw_bytes = source
        resolved_name = source_name or "Indicadores.xlsx"
    elif isinstance(source, io.BytesIO):
        raw_bytes = source.getvalue()
        resolved_name = source_name or "Indicadores.xlsx"
    else:
        raw_bytes = source.read()
        resolved_name = source_name or getattr(source, "name", "Indicadores.xlsx")

    wb_val = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True, read_only=False)
    wb_f = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=False, read_only=False)

    calendar_df = _parse_calendar(wb_val)
    ejercicio = _detect_fiscal_year(calendar_df, resolved_name)
    tablero_df, mes_ref, sem_ref = _parse_tablero(wb_val, wb_f)

    all_weekly: list[dict[str, Any]] = []
    all_monthly: list[dict[str, Any]] = []
    all_historical: list[dict[str, Any]] = []
    indicators_meta: dict[str, dict[str, Any]] = {}
    breakdowns: dict[str, pd.DataFrame] = {}

    if not tablero_df.empty:
        for trow in tablero_df.to_dict("records"):
            ind = trow["Indicador"]
            sname = trow["Hoja"]
            base_meta = {
                "Indicador": ind,
                "Area_Code": trow["Area_Code"],
                "Departamento": trow["Departamento"],
                "Unidad": trow["UM"],
                "Tipo": trow["Tipo"],
                "GDD": trow["GDD"],
                "Activo": trow["Activo"],
                "Hoja": sname,
                "Meta_General": trow["Anual_Meta"] if trow["Anual_Meta"] is not None else trow["Mes_Meta"],
                "Responsables": "",
                "Observaciones": "",
            }
            if sname and sname in wb_val.sheetnames:
                ws = wb_val[sname]
                s_meta, w_rows, m_rows, bd_df, h_rows = _parse_indicator_sheet(
                    ws, trow, calendar_df, ejercicio
                )
                base_meta.update(
                    {
                        "Unidad": s_meta["Unidad"] or base_meta["Unidad"],
                        "Tipo": s_meta["Tipo"] or base_meta["Tipo"],
                        "GDD": s_meta["GDD"] or base_meta["GDD"],
                        "Meta_General": s_meta["Meta_General"]
                        if s_meta["Meta_General"] is not None
                        else base_meta["Meta_General"],
                        "Responsables": s_meta["Responsables"],
                        "Observaciones": s_meta["Observaciones"],
                    }
                )
                all_weekly.extend(w_rows)
                all_monthly.extend(m_rows)
                all_historical.extend(h_rows)
                if bd_df is not None and not bd_df.empty:
                    breakdowns[ind] = bd_df
            indicators_meta[ind] = base_meta

    weekly_df = pd.DataFrame(all_weekly)
    if not weekly_df.empty:
        weekly_df = apply_evaluation_rules(weekly_df)
        weekly_df = weekly_df.sort_values(["Indicador", "Orden_Semana"]).reset_index(drop=True)
    else:
        weekly_df = pd.DataFrame(
            columns=[
                "Ejercicio",
                "Indicador",
                "Area_Code",
                "Departamento",
                "UM",
                "Tipo",
                "Semana",
                "Semana_Label",
                "Mes",
                "Inicio",
                "Fin",
                "Orden_Semana",
                "Orden_Mes",
                "Meta",
                "Real",
                "Cumplimiento",
                "Cumplimiento_Pct",
                "Estado",
                "Subestado",
            ]
        )

    monthly_df = pd.DataFrame(all_monthly)
    if not monthly_df.empty:
        monthly_df = apply_evaluation_rules(monthly_df)
        monthly_df = monthly_df.sort_values(["Indicador", "Orden_Mes"]).reset_index(drop=True)
    else:
        monthly_df = pd.DataFrame(
            columns=[
                "Ejercicio",
                "Indicador",
                "Area_Code",
                "Departamento",
                "UM",
                "Tipo",
                "Mes",
                "Orden_Mes",
                "Meta",
                "Real",
                "Cumplimiento",
                "Cumplimiento_Pct",
                "Estado",
                "Subestado",
            ]
        )

    # Limpiar posibles ceros falsos en Tablero cuando la hoja vinculada no tiene datos reales
    if not tablero_df.empty:
        tablero_df["Ejercicio"] = ejercicio
        for idx, row in tablero_df.iterrows():
            ind = row["Indicador"]
            has_sheet = bool(row["Hoja"])
            if has_sheet:
                ind_w = weekly_df[weekly_df["Indicador"] == ind]
                ind_m = monthly_df[monthly_df["Indicador"] == ind]
                # Si la hoja tiene datos semanales/mensuales, pero ninguno tiene Real válido, limpiar falsos 0
                has_any_real = (
                    (not ind_w.empty and ind_w["Real"].notna().any())
                    or (not ind_m.empty and ind_m["Real"].notna().any())
                )
                if not has_any_real:
                    for prefix in ("Sem", "Mes", "Anual"):
                        if row[f"{prefix}_Real"] == 0.0:
                            tablero_df.at[idx, f"{prefix}_Real"] = np.nan
                            est, sub, ratio = classify_compliance(row[f"{prefix}_Meta"], None, row["Tipo"])
                            tablero_df.at[idx, f"{prefix}_Cumplimiento"] = ratio
                            tablero_df.at[idx, f"{prefix}_Estado"] = est
                            tablero_df.at[idx, f"{prefix}_Subestado"] = sub

    historical_df = pd.DataFrame(all_historical)

    wb_val.close()
    wb_f.close()

    return ParsedWorkbook(
        ejercicio=ejercicio,
        source_name=resolved_name,
        tablero_mes_ref=mes_ref or (FISCAL_MONTH_ORDER[0]),
        tablero_sem_ref=sem_ref,
        calendar_df=calendar_df,
        tablero_df=tablero_df,
        weekly_df=weekly_df,
        monthly_df=monthly_df,
        indicators_meta=indicators_meta,
        breakdowns=breakdowns,
        historical_df=historical_df,
    )
