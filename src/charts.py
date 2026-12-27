"""Gráficas ejecutivas interactivas en Plotly con identidad corporativa Polar."""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from src.excel_parser import ParsedWorkbook
from src.rules import (
    ESTADO_EN_META,
    ESTADO_FUERA,
    ESTADO_PENDIENTE,
    EXCLUDED_DEPT_CODES,
    FISCAL_MONTH_ORDER,
    format_value,
    is_percentage_unit,
)

# Paleta corporativa Polar (Alto contraste sobre fondo blanco)
NAVY = "#0B2559"
NAVY_MID = "#1E3A8A"
BLUE = "#2563EB"
GOLD = "#F59E0B"
GREEN = "#10B981"
RED = "#EF4444"
SLATE = "#64748B"
SLATE_LIGHT = "#CBD5E1"
GRID_COLOR = "#E2E8F0"
TEXT_COLOR = "#0F172A"

_BASE_LAYOUT = dict(
    template="plotly_white",
    paper_bgcolor="rgba(255,255,255,1)",
    plot_bgcolor="rgba(255,255,255,1)",
    font=dict(family="Inter, Segoe UI, sans-serif", color=TEXT_COLOR, size=12),
    hoverlabel=dict(bgcolor=NAVY, font_color="#FFFFFF", font_size=12, bordercolor=NAVY),
)


def chart_department_compliance_bars(dept_df: pd.DataFrame, height: int = 320) -> go.Figure:
    """Gráfica de barras limpias de % Cumplimiento por Departamento con referencia al 100%."""
    fig = go.Figure()
    if dept_df is None or dept_df.empty:
        fig.add_annotation(
            text="Sin datos de coordinaciones para el filtro seleccionado",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=SLATE),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    df = dept_df.copy()
    labels = [f"{r['Area_Code']} · {r['Departamento'][:36]}" for _, r in df.iterrows()]
    vals = [float(v) if pd.notna(v) else 0.0 for v in df["Pct_Cumplimiento"]]
    colors = [
        SLATE_LIGHT if pd.isna(r["Pct_Cumplimiento"])
        else (GREEN if float(r["Pct_Cumplimiento"]) >= 99.9 else (GOLD if float(r["Pct_Cumplimiento"]) >= 75.0 else RED))
        for _, r in df.iterrows()
    ]
    texts = [
        f"{float(r['Pct_Cumplimiento']):.1f}% ({int(r['En_Meta'])}/{int(r['Evaluables'])})"
        if pd.notna(r["Pct_Cumplimiento"])
        else "Sin evaluables"
        for _, r in df.iterrows()
    ]

    fig.add_trace(
        go.Bar(
            y=labels,
            x=vals,
            orientation="h",
            marker=dict(color=colors, line=dict(width=0), cornerradius=6),
            text=texts,
            textposition="outside",
            textfont=dict(size=12, color=TEXT_COLOR),
            hovertemplate="<b>%{y}</b><br>Cumplimiento: %{x:.1f}%<extra></extra>",
        )
    )
    fig.add_vline(
        x=100,
        line_dash="dash",
        line_color=GOLD,
        line_width=2,
        annotation_text="Meta 100%",
        annotation_position="top",
        annotation_font=dict(color="#B45309", size=11),
    )
    fig.update_layout(
        **_BASE_LAYOUT,
        height=height,
        margin=dict(l=12, r=70, t=30, b=28),
        xaxis=dict(range=[0, max(115, max(vals + [100]) + 15)], title="% Indicadores en Meta", gridcolor=GRID_COLOR, ticksuffix="%"),
        yaxis=dict(autorange="reversed", title=""),
        showlegend=False,
    )
    return fig


def chart_department_indicators_bars(
    snapshot_df: pd.DataFrame,
    prefix: str = "Eval",
    height: int = 380,
) -> go.Figure:
    """Gráfica horizontal de % de cumplimiento por indicador vs línea base 100%."""
    fig = go.Figure()
    if snapshot_df is None or snapshot_df.empty:
        fig.add_annotation(
            text="No hay indicadores para mostrar en esta vista",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=SLATE),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    pct_col = f"{prefix}_Cumplimiento_Pct"
    est_col = f"{prefix}_Estado"
    meta_col = f"{prefix}_Meta"
    real_col = f"{prefix}_Real"

    df = snapshot_df.copy()
    # Ordenar: evaluables primero por cumplimiento desc, pendientes al final
    df["_sort_pend"] = df[est_col].apply(lambda s: 1 if s == ESTADO_PENDIENTE else 0)
    df["_sort_pct"] = df[pct_col].fillna(-1.0)
    df = df.sort_values(["_sort_pend", "_sort_pct"], ascending=[True, False]).reset_index(drop=True)

    y_labels = [
        (name[:34] + "…") if len(name) > 35 else name for name in df["Indicador"].tolist()
    ]
    x_vals = [float(v) if pd.notna(v) else 0.0 for v in df[pct_col]]
    bar_colors = [
        GREEN if st == ESTADO_EN_META else (RED if st == ESTADO_FUERA else SLATE_LIGHT)
        for st in df[est_col]
    ]
    bar_texts = [
        f"{float(v):.1f}%" if pd.notna(v) else "Pendiente"
        for v in df[pct_col]
    ]
    custom_hover = [
        f"<b>{r['Indicador']}</b> ({r['Area_Code']})<br>"
        f"Meta: {format_value(r[meta_col], r['UM'])} | Real: {format_value(r[real_col], r['UM'])}<br>"
        f"Cumplimiento: {f'{float(r[pct_col]):.1f}%' if pd.notna(r[pct_col]) else 'Pendiente'} ({r[est_col]})"
        for _, r in df.iterrows()
    ]

    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=x_vals,
            orientation="h",
            marker=dict(color=bar_colors, cornerradius=5),
            text=bar_texts,
            textposition="outside",
            textfont=dict(size=11, color=TEXT_COLOR),
            hovertext=custom_hover,
            hoverinfo="text",
        )
    )
    fig.add_vline(
        x=100,
        line_dash="dash",
        line_color=GOLD,
        line_width=2,
        annotation_text="Meta 100%",
        annotation_position="top",
        annotation_font=dict(color="#B45309", size=11),
    )

    max_x = max([115.0] + [v + 16.0 for v in x_vals])
    dynamic_height = max(height, 34 * len(df) + 70)
    fig.update_layout(
        **_BASE_LAYOUT,
        height=min(dynamic_height, 640),
        margin=dict(l=12, r=65, t=30, b=28),
        xaxis=dict(range=[0, min(max_x, 165.0)], title="% Cumplimiento vs Meta", gridcolor=GRID_COLOR, ticksuffix="%"),
        yaxis=dict(autorange="reversed", title=""),
        showlegend=False,
    )
    return fig


def chart_weekly_compliance_evolution(
    wb: ParsedWorkbook,
    dept_code: Optional[str] = None,
    mes_filter: Optional[str] = None,
    height: int = 330,
) -> go.Figure:
    """Evolución semanal del % de cumplimiento consolidado en orden cronológico fiscal."""
    fig = go.Figure()
    w_df = wb.weekly_df.copy()
    if w_df.empty:
        fig.add_annotation(
            text="No hay series semanales disponibles en el ejercicio seleccionado",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=SLATE),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    if dept_code and dept_code != "Todos":
        w_df = w_df[w_df["Area_Code"] == dept_code]
    else:
        w_df = w_df[~w_df["Area_Code"].isin(EXCLUDED_DEPT_CODES)]
    if mes_filter and mes_filter != "Todos":
        w_df = w_df[w_df["Mes"] == mes_filter]

    # Construir eje completo de semanas del calendario filtrado
    cal = wb.calendar_df.copy()
    if mes_filter and mes_filter != "Todos" and not cal.empty:
        cal = cal[cal["Mes"] == mes_filter]

    if cal.empty:
        weeks_order = w_df[["Semana", "Semana_Label", "Orden_Semana"]].drop_duplicates().sort_values("Orden_Semana")
    else:
        weeks_order = cal[["Semana", "Semana_Label", "Orden_Semana"]].drop_duplicates().sort_values("Orden_Semana")

    eval_w = w_df[w_df["Estado"].isin([ESTADO_EN_META, ESTADO_FUERA])]
    agg_rows: list[dict[str, object]] = []
    for _, wrow in weeks_order.iterrows():
        sem = int(wrow["Semana"])
        sub = eval_w[eval_w["Semana"] == sem]
        n_eval = len(sub)
        n_ok = int((sub["Estado"] == ESTADO_EN_META).sum()) if n_eval > 0 else 0
        pct = round((n_ok / n_eval) * 100.0, 1) if n_eval > 0 else np.nan
        avg_c = round(float(sub["Cumplimiento_Pct"].mean()), 1) if n_eval > 0 else np.nan
        agg_rows.append(
            {
                "Semana_Short": f"S{sem}",
                "Semana_Label": wrow["Semana_Label"],
                "Pct_En_Meta": pct,
                "Promedio_Cump": avg_c,
                "En_Meta": n_ok,
                "Evaluables": n_eval,
            }
        )
    agg = pd.DataFrame(agg_rows)

    # Línea de referencia 100% siempre visible
    fig.add_trace(
        go.Scatter(
            x=agg["Semana_Short"],
            y=[100.0] * len(agg),
            mode="lines",
            name="Meta (100%)",
            line=dict(color=GOLD, width=2, dash="dash"),
            hoverinfo="skip",
        )
    )

    valid = agg[agg["Pct_En_Meta"].notna()]
    if not valid.empty:
        fig.add_trace(
            go.Scatter(
                x=agg["Semana_Short"],
                y=agg["Promedio_Cump"],
                mode="lines+markers",
                name="Cumplimiento Promedio (%)",
                line=dict(color=NAVY, width=3, shape="spline"),
                marker=dict(size=7, color=BLUE, line=dict(color="#FFFFFF", width=1.5)),
                customdata=np.stack(
                    [agg["Semana_Label"], agg["En_Meta"], agg["Evaluables"], agg["Pct_En_Meta"]],
                    axis=-1,
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Cumplimiento promedio: %{y:.1f}%<br>"
                    "Indicadores en meta: %{customdata[1]}/%{customdata[2]} (%{customdata[3]}%)<extra></extra>"
                ),
                connectgaps=False,
            )
        )
    else:
        fig.add_annotation(
            text="Sin valores reales registrados en este período — mostrando línea de Meta (100%)",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.42,
            showarrow=False,
            bgcolor="rgba(248, 250, 252, 0.92)",
            bordercolor=GRID_COLOR,
            borderwidth=1,
            borderpad=8,
            font=dict(size=12, color=SLATE),
        )

    use_scroll = len(agg) > 20
    xaxis_cfg: dict[str, object] = dict(
        title="Semana Fiscal (Oct → Sep)",
        gridcolor=GRID_COLOR,
        tickangle=0 if use_scroll else (-35 if len(agg) > 16 else 0),
    )
    if use_scroll:
        xaxis_cfg["range"] = [-0.5, 19.5]
        xaxis_cfg["rangeslider"] = dict(
            visible=True,
            thickness=0.10,
            bgcolor="#F1F5F9",
            bordercolor="#CBD5E1",
            borderwidth=1,
        )

    fig.update_layout(
        **_BASE_LAYOUT,
        height=height + (45 if use_scroll else 0),
        margin=dict(l=12, r=18, t=30, b=24),
        dragmode="pan" if use_scroll else "zoom",
        xaxis=xaxis_cfg,
        yaxis=dict(title="% Cumplimiento", range=[0, 118], gridcolor=GRID_COLOR, ticksuffix="%", fixedrange=True),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    return fig


def chart_monthly_compliance_evolution(
    wb: ParsedWorkbook,
    dept_code: Optional[str] = None,
    height: int = 300,
) -> go.Figure:
    """Evolución mensual del % de cumplimiento consolidado en orden cronológico fiscal (Oct → Sep)."""
    fig = go.Figure()
    m_df = wb.monthly_df.copy()
    if m_df.empty:
        fig.add_annotation(
            text="No hay series mensuales disponibles en el ejercicio seleccionado",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=SLATE),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    if dept_code and dept_code != "Todos":
        m_df = m_df[m_df["Area_Code"] == dept_code]
    else:
        m_df = m_df[~m_df["Area_Code"].isin(EXCLUDED_DEPT_CODES)]

    eval_m = m_df[m_df["Estado"].isin([ESTADO_EN_META, ESTADO_FUERA])]
    agg_rows: list[dict[str, object]] = []
    for mes in FISCAL_MONTH_ORDER:
        sub = eval_m[eval_m["Mes"] == mes]
        n_eval = len(sub)
        n_ok = int((sub["Estado"] == ESTADO_EN_META).sum()) if n_eval > 0 else 0
        pct = round((n_ok / n_eval) * 100.0, 1) if n_eval > 0 else np.nan
        avg_c = round(float(sub["Cumplimiento_Pct"].mean()), 1) if n_eval > 0 else np.nan
        agg_rows.append(
            {
                "Mes_Short": mes[:3],
                "Mes": mes,
                "Pct_En_Meta": pct,
                "Promedio_Cump": avg_c,
                "En_Meta": n_ok,
                "Evaluables": n_eval,
            }
        )
    agg = pd.DataFrame(agg_rows)

    # Línea de referencia 100% siempre visible
    fig.add_trace(
        go.Scatter(
            x=agg["Mes_Short"],
            y=[100.0] * len(agg),
            mode="lines",
            name="Meta (100%)",
            line=dict(color=GOLD, width=2, dash="dash"),
            hoverinfo="skip",
        )
    )

    valid = agg[agg["Promedio_Cump"].notna()]
    if not valid.empty:
        fig.add_trace(
            go.Scatter(
                x=agg["Mes_Short"],
                y=agg["Promedio_Cump"],
                mode="lines+markers",
                name="Cumplimiento Promedio (%)",
                line=dict(color=NAVY, width=3, shape="spline"),
                marker=dict(size=8, color=BLUE, line=dict(color="#FFFFFF", width=1.5)),
                customdata=np.stack(
                    [agg["Mes"], agg["En_Meta"], agg["Evaluables"], agg["Pct_En_Meta"]],
                    axis=-1,
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Cumplimiento promedio: %{y:.1f}%<br>"
                    "Indicadores en meta: %{customdata[1]}/%{customdata[2]} (%{customdata[3]}%)<extra></extra>"
                ),
                connectgaps=False,
            )
        )
    else:
        fig.add_annotation(
            text="Sin valores reales mensuales registrados en este período — mostrando línea de Meta (100%)",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.42,
            showarrow=False,
            bgcolor="rgba(248, 250, 252, 0.92)",
            bordercolor=GRID_COLOR,
            borderwidth=1,
            borderpad=8,
            font=dict(size=12, color=SLATE),
        )

    fig.update_layout(
        **_BASE_LAYOUT,
        height=height,
        margin=dict(l=12, r=18, t=30, b=32),
        xaxis=dict(title="Mes Fiscal (Oct → Sep)", gridcolor=GRID_COLOR),
        yaxis=dict(title="% Cumplimiento", range=[0, 118], gridcolor=GRID_COLOR, ticksuffix="%"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    return fig


def chart_indicator_trend(
    series_df: pd.DataFrame,
    indicador: str,
    unidad: str,
    tipo: str,
    periodicity: str = "Semanal",
    highlight_label: Optional[str] = None,
    height: int = 380,
) -> go.Figure:
    """Gráfica de tendencia Meta vs Real para un indicador individual.

    Garantiza que cuando no existen valores reales registrados en el período,
    la línea de Meta siempre se grafica sobre el eje fiscal completo junto con
    una leyenda clara indicando 'Sin valores reales registrados en este período'.
    """
    fig = go.Figure()
    if series_df is None or series_df.empty:
        fig.add_annotation(
            text=f"No se encontraron registros de Meta ni Real para {indicador}",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=SLATE),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    df = series_df.copy()
    is_pct = is_percentage_unit(unidad)
    scale = 100.0 if (is_pct and df[["Meta", "Real"]].abs().max().max() <= 5.0) else 1.0

    if periodicity == "Semanal" and "Semana" in df.columns:
        x_vals = [f"S{int(s)}" for s in df["Semana"]]
        hover_labels = df["Semana_Label"].tolist() if "Semana_Label" in df.columns else x_vals
        x_title = "Semana Fiscal (Oct → Sep)"
    else:
        x_vals = df["Mes"].tolist()
        hover_labels = x_vals
        x_title = "Mes Fiscal (Oct → Sep)"

    y_meta = [float(v) * scale if pd.notna(v) else np.nan for v in df["Meta"]]
    y_real = [float(v) * scale if pd.notna(v) else np.nan for v in df["Real"]]

    has_meta = any(pd.notna(v) for v in y_meta)
    has_real = any(pd.notna(v) for v in y_real)

    # 1) Trazar SIEMPRE la línea de Meta
    if has_meta:
        meta_texts = [format_value(v, unidad) for v in df["Meta"]]
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_meta,
                mode="lines+markers",
                name="Meta",
                line=dict(color=GOLD, width=2.5, dash="dash"),
                marker=dict(size=5, color=GOLD),
                customdata=np.stack([hover_labels, meta_texts], axis=-1),
                hovertemplate="<b>%{customdata[0]}</b><br>Meta: %{customdata[1]}<extra></extra>",
                connectgaps=True,
            )
        )

    # 2) Trazar Real si existe; si no, mostrar mensaje informativo claro
    if has_real:
        marker_colors = [
            GREEN if st == ESTADO_EN_META else (RED if st == ESTADO_FUERA else SLATE)
            for st in df["Estado"]
        ]
        real_texts = [format_value(v, unidad) for v in df["Real"]]
        cump_texts = [
            f"{float(c):.1f}%" if pd.notna(c) else "Pendiente"
            for c in df["Cumplimiento_Pct"]
        ]
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_real,
                mode="lines+markers",
                name="Resultado Real",
                line=dict(color=NAVY, width=3, shape="spline"),
                marker=dict(size=8, color=marker_colors, line=dict(color="#FFFFFF", width=1.5)),
                customdata=np.stack([hover_labels, real_texts, cump_texts, df["Estado"]], axis=-1),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Real: %{customdata[1]}<br>"
                    "Cumplimiento: %{customdata[2]} (%{customdata[3]})<extra></extra>"
                ),
                connectgaps=False,
            )
        )
    else:
        fig.add_annotation(
            text="Sin valores reales registrados en este período — mostrando línea de Meta como referencia",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.18,
            showarrow=False,
            bgcolor="rgba(255, 251, 235, 0.95)",
            bordercolor=GOLD,
            borderwidth=1.2,
            borderpad=9,
            font=dict(size=12, color="#92400E"),
        )

    # Resaltar semana/mes seleccionado si existe en el eje
    if highlight_label and highlight_label in x_vals:
        fig.add_vline(
            x=highlight_label,
            line_dash="dot",
            line_color=BLUE,
            line_width=1.8,
        )

    # Calcular rango Y limpio para que la línea de Meta sea claramente visible incluso sola
    all_y = [v for v in (y_meta + y_real) if pd.notna(v)]
    y_axis_cfg: dict[str, object] = dict(
        title=f"{unidad}" if unidad else "Valor",
        gridcolor=GRID_COLOR,
    )
    if is_pct:
        y_axis_cfg["ticksuffix"] = "%"
    if all_y:
        ymin, ymax = min(all_y), max(all_y)
        if abs(ymax - ymin) < 1e-9:
            pad = max(abs(ymax) * 0.25, 1.0 if not is_pct else 0.05)
            y_axis_cfg["range"] = [max(0.0, ymin - pad), ymax + pad]
        else:
            pad = (ymax - ymin) * 0.15
            y_axis_cfg["range"] = [max(0.0, ymin - pad) if ymin >= 0 else ymin - pad, ymax + pad]

    use_scroll = len(x_vals) > 20
    xaxis_cfg: dict[str, object] = dict(
        title=x_title,
        gridcolor=GRID_COLOR,
        tickangle=0 if use_scroll else (-35 if len(x_vals) > 16 else 0),
    )
    if use_scroll:
        xaxis_cfg["range"] = [-0.5, 19.5]
        xaxis_cfg["rangeslider"] = dict(
            visible=True,
            thickness=0.09,
            bgcolor="#F1F5F9",
            bordercolor="#CBD5E1",
            borderwidth=1,
        )
    y_axis_cfg["fixedrange"] = True

    fig.update_layout(
        **_BASE_LAYOUT,
        height=height + (45 if use_scroll else 0),
        margin=dict(l=14, r=18, t=36, b=28),
        dragmode="pan" if use_scroll else "zoom",
        xaxis=xaxis_cfg,
        yaxis=y_axis_cfg,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    return fig


def chart_interannual_comparison(
    comp_df: pd.DataFrame,
    label_actual: str,
    label_anterior: str,
    height: int = 420,
) -> go.Figure:
    """Gráfica comparativa interanual (% Cumplimiento Ejercicio Anterior vs Actual)."""
    fig = go.Figure()
    if comp_df is None or comp_df.empty:
        fig.add_annotation(
            text="Sin datos comparativos disponibles para el período seleccionado",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=SLATE),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    df = comp_df.copy()
    df = df[df["Cump_Actual_Pct"].notna() | df["Cump_Anterior_Pct"].notna()].reset_index(drop=True)
    if df.empty:
        fig.add_annotation(
            text="No hay indicadores evaluables para comparar entre ambos ejercicios en este corte",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=SLATE),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    y_labels = [(n[:32] + "…") if len(n) > 33 else n for n in df["Indicador"]]
    prev_vals = [float(v) if pd.notna(v) else 0.0 for v in df["Cump_Anterior_Pct"]]
    cur_vals = [float(v) if pd.notna(v) else 0.0 for v in df["Cump_Actual_Pct"]]
    cur_colors = [
        GREEN if st == ESTADO_EN_META else (RED if st == ESTADO_FUERA else SLATE_LIGHT)
        for st in df["Estado_Actual"]
    ]

    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=prev_vals,
            name=label_anterior,
            orientation="h",
            marker=dict(color="#94A3B8", cornerradius=4),
            hovertemplate=f"<b>%{{y}}</b><br>{label_anterior}: %{{x:.1f}}%<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=cur_vals,
            name=label_actual,
            orientation="h",
            marker=dict(color=cur_colors, cornerradius=4),
            text=[f"{v:.1f}%" if pd.notna(r) else "S/D" for v, r in zip(cur_vals, df["Cump_Actual_Pct"])],
            textposition="outside",
            hovertemplate=f"<b>%{{y}}</b><br>{label_actual}: %{{x:.1f}}%<extra></extra>",
        )
    )
    fig.add_vline(x=100, line_dash="dash", line_color=GOLD, line_width=2)

    dynamic_h = max(height, 40 * len(df) + 80)
    fig.update_layout(
        **_BASE_LAYOUT,
        barmode="group",
        height=min(dynamic_h, 680),
        margin=dict(l=12, r=60, t=36, b=30),
        xaxis=dict(range=[0, max(120, max(prev_vals + cur_vals + [100]) + 15)], title="% Cumplimiento", gridcolor=GRID_COLOR, ticksuffix="%"),
        yaxis=dict(autorange="reversed", title=""),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0),
    )
    return fig
