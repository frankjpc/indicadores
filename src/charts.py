"""Gráficas interactivas en Plotly con identidad visual Empresas Polar (Azul Marino, Celeste y Plateado)."""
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

# Paleta institucional Empresas Polar
POLAR_NAVY = "#0A2463"
POLAR_NAVY_DEEP = "#061844"
POLAR_SKY = "#00A6FB"
POLAR_SKY_AREA = "rgba(0, 166, 251, 0.14)"
POLAR_SILVER = "#D5DDE8"
POLAR_METAL = "#94A3B8"
POLAR_GRID = "#E2E8F0"
POLAR_INK = "#0F172A"
POLAR_MUTED = "#475569"

# Semáforos armonizados
STATUS_OK = "#0F9D6E"
STATUS_WARN = "#00A6FB"
STATUS_FAIL = "#D92D4B"
STATUS_PEND = "#CBD5E1"

_BASE_LAYOUT = dict(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="#FFFFFF",
    font=dict(family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif", color=POLAR_INK, size=12),
    hoverlabel=dict(
        bgcolor=POLAR_NAVY,
        font_color="#FFFFFF",
        font_size=12,
        font_family="Inter, Segoe UI, sans-serif",
        bordercolor=POLAR_SKY,
    ),
)


def _compute_dynamic_pct_range(values: list[float], target: float = 100.0) -> list[float]:
    """Calcula un rango Y enfocado alrededor de los valores reales y la meta (evita aplastar tendencias)."""
    valid = [v for v in values if pd.notna(v)]
    if not valid:
        return [0.0, 115.0]
    lo = min(min(valid), target)
    hi = max(max(valid), target)
    span = max(hi - lo, 10.0)
    pad = max(span * 0.28, 8.0)
    y_min = max(0.0, round(lo - pad, 1))
    y_max = round(hi + pad, 1)
    if y_max - y_min < 20.0:
        y_min = max(0.0, y_min - 8.0)
        y_max = y_max + 8.0
    return [y_min, y_max]


def chart_department_compliance_bars(dept_df: pd.DataFrame, height: int = 240) -> go.Figure:
    """Gráfica horizontal de % Cumplimiento Consolidado por Coordinación."""
    fig = go.Figure()
    if dept_df is None or dept_df.empty:
        fig.add_annotation(
            text="Sin datos de coordinaciones para el filtro seleccionado",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=POLAR_MUTED),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    df = dept_df.copy()
    labels = [f"{r['Area_Code']} · {r['Departamento'][:34]}" for _, r in df.iterrows()]
    vals = [float(v) if pd.notna(v) else 0.0 for v in df["Pct_Cumplimiento"]]
    colors = [
        STATUS_PEND if pd.isna(r["Pct_Cumplimiento"])
        else (STATUS_OK if float(r["Pct_Cumplimiento"]) >= 99.9 else (POLAR_SKY if float(r["Pct_Cumplimiento"]) >= 60.0 else STATUS_FAIL))
        for _, r in df.iterrows()
    ]
    texts = [
        f"  <b>{float(r['Pct_Cumplimiento']):.1f}%</b> ({int(r['En_Meta'])}/{int(r['Evaluables'])})"
        if pd.notna(r["Pct_Cumplimiento"])
        else "  Sin evaluables"
        for _, r in df.iterrows()
    ]

    fig.add_trace(
        go.Bar(
            y=labels,
            x=vals,
            orientation="h",
            width=0.56,
            marker=dict(color=colors, line=dict(width=0), cornerradius=6),
            text=texts,
            textposition="outside",
            textfont=dict(size=12, color=POLAR_INK),
            hovertemplate="<b>%{y}</b><br>Cumplimiento: <b>%{x:.1f}%</b><extra></extra>",
        )
    )
    fig.add_vline(
        x=100,
        line_dash="dot",
        line_color=POLAR_NAVY,
        line_width=1.8,
        annotation_text="Meta 100%",
        annotation_position="top",
        annotation_font=dict(color=POLAR_NAVY, size=11),
    )
    fig.update_layout(
        **_BASE_LAYOUT,
        height=height,
        margin=dict(l=8, r=86, t=28, b=24),
        xaxis=dict(
            range=[0, max(118, max(vals + [100]) + 22)],
            title="",
            gridcolor=POLAR_GRID,
            showline=False,
            ticksuffix="%",
            zeroline=False,
        ),
        yaxis=dict(autorange="reversed", title="", showgrid=False),
        showlegend=False,
    )
    return fig


def chart_department_indicators_bars(
    snapshot_df: pd.DataFrame,
    prefix: str = "Eval",
    height: int = 320,
    hide_pending: bool = True,
    warn_threshold: float = 90.0,
) -> go.Figure:
    """Gráfica horizontal estilizada de % cumplimiento por indicador con filtro de pendientes."""
    fig = go.Figure()
    if snapshot_df is None or snapshot_df.empty:
        fig.add_annotation(
            text="No hay indicadores para mostrar en esta vista",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=POLAR_MUTED),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    pct_col = f"{prefix}_Cumplimiento_Pct"
    est_col = f"{prefix}_Estado"
    meta_col = f"{prefix}_Meta"
    real_col = f"{prefix}_Real"

    df = snapshot_df.copy()
    if hide_pending:
        df = df[df[est_col] != ESTADO_PENDIENTE].copy()

    if df.empty:
        fig.add_annotation(
            text="Todos los indicadores de este corte se encuentran pendientes de carga",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=POLAR_MUTED),
        )
        fig.update_layout(**_BASE_LAYOUT, height=240)
        return fig

    df["_sort_pend"] = df[est_col].apply(lambda s: 1 if s == ESTADO_PENDIENTE else 0)
    df["_sort_pct"] = df[pct_col].fillna(-1.0)
    df = df.sort_values(["_sort_pend", "_sort_pct"], ascending=[True, False]).reset_index(drop=True)

    y_labels = [
        (name[:35] + "…") if len(name) > 36 else name for name in df["Indicador"].tolist()
    ]
    x_vals = [float(v) if pd.notna(v) else 0.0 for v in df[pct_col]]
    bar_colors = []
    for st_val, pct_val in zip(df[est_col], df[pct_col]):
        if st_val == ESTADO_PENDIENTE or pd.isna(pct_val):
            bar_colors.append(STATUS_PEND)
        elif st_val == ESTADO_EN_META or float(pct_val) >= 99.99:
            bar_colors.append(STATUS_OK)
        elif float(pct_val) >= warn_threshold:
            bar_colors.append(STATUS_WARN)
        else:
            bar_colors.append(STATUS_FAIL)

    bar_texts = [
        f"  <b>{float(v):.1f}%</b>" if pd.notna(v) else "  Pendiente"
        for v in df[pct_col]
    ]
    custom_hover = [
        f"<b>{r['Indicador']}</b> ({r['Area_Code']})<br>"
        f"Meta: {format_value(r[meta_col], r['UM'])} · Real: {format_value(r[real_col], r['UM'])}<br>"
        f"Cumplimiento: <b>{f'{float(r[pct_col]):.1f}%' if pd.notna(r[pct_col]) else 'Pendiente'}</b> ({r[est_col]})"
        for _, r in df.iterrows()
    ]

    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=x_vals,
            orientation="h",
            width=0.62,
            marker=dict(color=bar_colors, cornerradius=6, line=dict(width=0)),
            text=bar_texts,
            textposition="outside",
            textfont=dict(size=11.5, color=POLAR_INK),
            hovertext=custom_hover,
            hoverinfo="text",
        )
    )
    fig.add_vline(
        x=100,
        line_dash="dot",
        line_color=POLAR_NAVY,
        line_width=1.8,
        annotation_text="Meta 100%",
        annotation_position="top",
        annotation_font=dict(color=POLAR_NAVY, size=11),
    )

    max_x = max([118.0] + [v + 18.0 for v in x_vals])
    dynamic_height = max(230, 38 * len(df) + 74)
    fig.update_layout(
        **_BASE_LAYOUT,
        height=min(dynamic_height, 640),
        margin=dict(l=8, r=68, t=28, b=24),
        xaxis=dict(
            range=[0, min(max_x, 165.0)],
            title="% Cumplimiento vs Meta",
            gridcolor=POLAR_GRID,
            ticksuffix="%",
            zeroline=False,
        ),
        yaxis=dict(autorange="reversed", title="", showgrid=False),
        showlegend=False,
    )
    return fig


def chart_weekly_compliance_evolution(
    wb: ParsedWorkbook,
    dept_code: Optional[str] = None,
    mes_filter: Optional[str] = None,
    height: int = 300,
) -> go.Figure:
    """Evolución semanal con curva suave Polar Celeste, relleno degradado, escala dinámica Y y scroll 20 sem."""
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
            font=dict(size=13, color=POLAR_MUTED),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    if dept_code and dept_code != "Todos":
        w_df = w_df[w_df["Area_Code"] == dept_code]
    else:
        w_df = w_df[~w_df["Area_Code"].isin(EXCLUDED_DEPT_CODES)]
    if mes_filter and mes_filter != "Todos":
        w_df = w_df[w_df["Mes"] == mes_filter]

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

    valid = agg[agg["Promedio_Cump"].notna()]
    y_range = _compute_dynamic_pct_range(valid["Promedio_Cump"].tolist(), target=100.0)

    # Línea de referencia Meta 100% en plateado oscuro punteado
    fig.add_trace(
        go.Scatter(
            x=agg["Semana_Short"],
            y=[100.0] * len(agg),
            mode="lines",
            name="Meta (100%)",
            line=dict(color="#64748B", width=1.8, dash="dot"),
            hoverinfo="skip",
        )
    )

    use_scroll = len(agg) > 20

    if not valid.empty:
        show_labels = (not use_scroll) and (len(valid) <= 10)
        fig.add_trace(
            go.Scatter(
                x=agg["Semana_Short"],
                y=agg["Promedio_Cump"],
                mode="lines+markers+text" if show_labels else "lines+markers",
                name="Cumplimiento Promedio",
                fill="tozeroy",
                fillcolor=POLAR_SKY_AREA,
                line=dict(color=POLAR_SKY, width=3, shape="spline", smoothing=0.45),
                marker=dict(size=7.5, color="#FFFFFF", line=dict(color=POLAR_NAVY, width=2.4)),
                text=[f"{v:.1f}%" if pd.notna(v) else "" for v in agg["Promedio_Cump"]] if show_labels else None,
                textposition="top center",
                textfont=dict(size=10.5, color=POLAR_NAVY, family="Inter, sans-serif"),
                customdata=np.stack(
                    [agg["Semana_Label"], agg["En_Meta"], agg["Evaluables"], agg["Pct_En_Meta"]],
                    axis=-1,
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Cumplimiento promedio: <b>%{y:.1f}%</b><br>"
                    "En meta: %{customdata[1]}/%{customdata[2]} (%{customdata[3]}%)<extra></extra>"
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
            bgcolor="#FAFCFF",
            bordercolor=POLAR_SILVER,
            borderwidth=1,
            borderpad=8,
            font=dict(size=12, color=POLAR_MUTED),
        )

    fig.add_annotation(
        text="Meta 100%",
        xref="paper",
        yref="y",
        x=0.99,
        y=100.0,
        xanchor="right",
        yanchor="bottom",
        showarrow=False,
        font=dict(size=10.5, color="#64748B"),
    )

    xaxis_cfg: dict[str, object] = dict(
        title="",
        gridcolor="rgba(0,0,0,0)",
        showline=True,
        linecolor=POLAR_SILVER,
        tickangle=-35 if use_scroll or len(agg) > 10 else 0,
    )
    if use_scroll:
        xaxis_cfg["range"] = [-0.6, 15.5]
        xaxis_cfg["dtick"] = 2
        xaxis_cfg["rangeslider"] = dict(
            visible=True,
            thickness=0.10,
            bgcolor="#F4F7FA",
            bordercolor=POLAR_SILVER,
            borderwidth=1,
        )

    fig.update_layout(
        **_BASE_LAYOUT,
        height=height + (42 if use_scroll else 0),
        margin=dict(l=10, r=16, t=34, b=22),
        hovermode="x unified",
        dragmode="pan" if use_scroll else "zoom",
        xaxis=xaxis_cfg,
        yaxis=dict(
            title="% Cumplimiento",
            range=y_range,
            gridcolor=POLAR_GRID,
            ticksuffix="%",
            zeroline=False,
            fixedrange=True,
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0.0),
    )
    return fig


def chart_monthly_compliance_evolution(
    wb: ParsedWorkbook,
    dept_code: Optional[str] = None,
    height: int = 290,
) -> go.Figure:
    """Evolución mensual con curva suave Polar Celeste, relleno translúcido y escala dinámica Y."""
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
            font=dict(size=13, color=POLAR_MUTED),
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

    valid = agg[agg["Promedio_Cump"].notna()]
    y_range = _compute_dynamic_pct_range(valid["Promedio_Cump"].tolist(), target=100.0)

    fig.add_trace(
        go.Scatter(
            x=agg["Mes_Short"],
            y=[100.0] * len(agg),
            mode="lines",
            name="Meta (100%)",
            line=dict(color="#64748B", width=1.8, dash="dot"),
            hoverinfo="skip",
        )
    )

    if not valid.empty:
        fig.add_trace(
            go.Scatter(
                x=agg["Mes_Short"],
                y=agg["Promedio_Cump"],
                mode="lines+markers+text",
                name="Cumplimiento Promedio",
                fill="tozeroy",
                fillcolor=POLAR_SKY_AREA,
                line=dict(color=POLAR_NAVY, width=2.8, shape="spline", smoothing=0.45),
                marker=dict(size=8.5, color="#FFFFFF", line=dict(color=POLAR_SKY, width=2.6)),
                text=[f"{v:.1f}%" if pd.notna(v) else "" for v in agg["Promedio_Cump"]],
                textposition="top center",
                textfont=dict(size=10.5, color=POLAR_NAVY),
                customdata=np.stack(
                    [agg["Mes"], agg["En_Meta"], agg["Evaluables"], agg["Pct_En_Meta"]],
                    axis=-1,
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Cumplimiento promedio: <b>%{y:.1f}%</b><br>"
                    "En meta: %{customdata[1]}/%{customdata[2]} (%{customdata[3]}%)<extra></extra>"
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
            bgcolor="#FAFCFF",
            bordercolor=POLAR_SILVER,
            borderwidth=1,
            borderpad=8,
            font=dict(size=12, color=POLAR_MUTED),
        )

    fig.add_annotation(
        text="Meta 100%",
        xref="paper",
        yref="y",
        x=0.99,
        y=100.0,
        xanchor="right",
        yanchor="bottom",
        showarrow=False,
        font=dict(size=10.5, color="#64748B"),
    )

    fig.update_layout(
        **_BASE_LAYOUT,
        height=height,
        margin=dict(l=10, r=16, t=34, b=24),
        hovermode="x unified",
        xaxis=dict(title="", gridcolor="rgba(0,0,0,0)", showline=True, linecolor=POLAR_SILVER),
        yaxis=dict(
            title="% Cumplimiento",
            range=y_range,
            gridcolor=POLAR_GRID,
            ticksuffix="%",
            zeroline=False,
            fixedrange=True,
        ),
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0.0),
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
    """Gráfica Meta vs Resultado Real (combinada barras+línea para volumen/tiempo; área spline para %)."""
    fig = go.Figure()
    if series_df is None or series_df.empty:
        fig.add_annotation(
            text=f"No se encontraron registros de Meta ni Real para {indicador}",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.5,
            showarrow=False,
            font=dict(size=13, color=POLAR_MUTED),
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

    # 1) Trazar Resultado Real primero si es barra (volumen/tiempo) para que la Meta quede por encima
    if has_real and not is_pct:
        bar_colors = [
            STATUS_OK if st == ESTADO_EN_META else (STATUS_FAIL if st == ESTADO_FUERA else POLAR_SKY)
            for st in df["Estado"]
        ]
        real_texts = [format_value(v, unidad) for v in df["Real"]]
        cump_texts = [
            f"{float(c):.1f}%" if pd.notna(c) else "Pendiente"
            for c in df["Cumplimiento_Pct"]
        ]
        fig.add_trace(
            go.Bar(
                x=x_vals,
                y=y_real,
                name="Resultado Real",
                marker=dict(color=bar_colors, opacity=0.86, cornerradius=5),
                customdata=np.stack([hover_labels, real_texts, cump_texts, df["Estado"]], axis=-1),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Real: <b>%{customdata[1]}</b><br>"
                    "Cumplimiento: %{customdata[2]} (%{customdata[3]})<extra></extra>"
                ),
            )
        )

    # 2) Trazar SIEMPRE la línea de Meta
    if has_meta:
        meta_texts = [format_value(v, unidad) for v in df["Meta"]]
        fig.add_trace(
            go.Scatter(
                x=x_vals,
                y=y_meta,
                mode="lines+markers",
                name="Meta",
                line=dict(color=POLAR_NAVY, width=2.2, dash="dot"),
                marker=dict(size=5, color=POLAR_NAVY),
                customdata=np.stack([hover_labels, meta_texts], axis=-1),
                hovertemplate="<b>%{customdata[0]}</b><br>Meta: <b>%{customdata[1]}</b><extra></extra>",
                connectgaps=True,
            )
        )

    # 3) Trazar Resultado Real como curva suave + área translúcida para porcentajes
    if has_real and is_pct:
        marker_borders = [
            STATUS_OK if st == ESTADO_EN_META else (STATUS_FAIL if st == ESTADO_FUERA else POLAR_NAVY)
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
                fill="tozeroy",
                fillcolor=POLAR_SKY_AREA,
                line=dict(color=POLAR_SKY, width=3, shape="spline", smoothing=0.42),
                marker=dict(size=8.5, color="#FFFFFF", line=dict(color=marker_borders, width=2.6)),
                customdata=np.stack([hover_labels, real_texts, cump_texts, df["Estado"]], axis=-1),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Real: <b>%{customdata[1]}</b><br>"
                    "Cumplimiento: %{customdata[2]} (%{customdata[3]})<extra></extra>"
                ),
                connectgaps=False,
            )
        )
    elif not has_real:
        fig.add_annotation(
            text="Sin valores reales registrados en este período — mostrando línea de Meta como referencia",
            xref="paper",
            yref="paper",
            x=0.5,
            y=0.18,
            showarrow=False,
            bgcolor="#FAFCFF",
            bordercolor=POLAR_SKY,
            borderwidth=1.2,
            borderpad=9,
            font=dict(size=12, color=POLAR_NAVY),
        )

    if highlight_label and highlight_label in x_vals:
        fig.add_vline(
            x=highlight_label,
            line_dash="dot",
            line_color=POLAR_SKY,
            line_width=1.8,
        )

    all_y = [v for v in (y_meta + y_real) if pd.notna(v)]
    y_axis_cfg: dict[str, object] = dict(
        title=f"{unidad}" if unidad else "Valor",
        gridcolor=POLAR_GRID,
        zeroline=False,
        fixedrange=True,
    )
    if is_pct:
        y_axis_cfg["ticksuffix"] = "%"
    if all_y:
        ymin, ymax = min(all_y), max(all_y)
        if abs(ymax - ymin) < 1e-9:
            pad = max(abs(ymax) * 0.22, 1.0 if not is_pct else 0.05)
            y_axis_cfg["range"] = [max(0.0, ymin - pad), ymax + pad]
        else:
            pad = (ymax - ymin) * 0.18
            y_axis_cfg["range"] = [max(0.0, ymin - pad) if ymin >= 0 else ymin - pad, ymax + pad]

    use_scroll = len(x_vals) > 20
    xaxis_cfg: dict[str, object] = dict(
        title=x_title,
        gridcolor="rgba(0,0,0,0)",
        showline=True,
        linecolor=POLAR_SILVER,
        tickangle=-35 if use_scroll or len(x_vals) > 10 else 0,
    )
    if use_scroll:
        xaxis_cfg["range"] = [-0.6, 15.5]
        xaxis_cfg["dtick"] = 2
        xaxis_cfg["rangeslider"] = dict(
            visible=True,
            thickness=0.10,
            bgcolor="#F4F7FA",
            bordercolor=POLAR_SILVER,
            borderwidth=1,
        )

    fig.update_layout(
        **_BASE_LAYOUT,
        height=height + (42 if use_scroll else 0),
        margin=dict(l=14, r=18, t=34, b=26),
        hovermode="x unified",
        dragmode="pan" if use_scroll else "zoom",
        xaxis=xaxis_cfg,
        yaxis=y_axis_cfg,
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0.0),
    )
    return fig


def chart_interannual_comparison(
    comp_df: pd.DataFrame,
    label_actual: str,
    label_anterior: str,
    height: int = 400,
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
            font=dict(size=13, color=POLAR_MUTED),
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
            font=dict(size=13, color=POLAR_MUTED),
        )
        fig.update_layout(**_BASE_LAYOUT, height=height)
        return fig

    y_labels = [(n[:32] + "…") if len(n) > 33 else n for n in df["Indicador"]]
    prev_vals = [float(v) if pd.notna(v) else 0.0 for v in df["Cump_Anterior_Pct"]]
    cur_vals = [float(v) if pd.notna(v) else 0.0 for v in df["Cump_Actual_Pct"]]
    cur_colors = [
        STATUS_OK if st == ESTADO_EN_META else (STATUS_FAIL if st == ESTADO_FUERA else STATUS_PEND)
        for st in df["Estado_Actual"]
    ]

    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=prev_vals,
            name=label_anterior,
            orientation="h",
            marker=dict(color=POLAR_METAL, cornerradius=5),
            hovertemplate=f"<b>%{{y}}</b><br>{label_anterior}: %{{x:.1f}}%<extra></extra>",
        )
    )
    fig.add_trace(
        go.Bar(
            y=y_labels,
            x=cur_vals,
            name=label_actual,
            orientation="h",
            marker=dict(color=cur_colors, cornerradius=5),
            text=[f" <b>{v:.1f}%</b>" if pd.notna(r) else " S/D" for v, r in zip(cur_vals, df["Cump_Actual_Pct"])],
            textposition="outside",
            hovertemplate=f"<b>%{{y}}</b><br>{label_actual}: <b>%{{x:.1f}}%</b><extra></extra>",
        )
    )
    fig.add_vline(x=100, line_dash="dot", line_color=POLAR_NAVY, line_width=1.8)

    dynamic_h = max(height, 40 * len(df) + 80)
    fig.update_layout(
        **_BASE_LAYOUT,
        barmode="group",
        height=min(dynamic_h, 680),
        margin=dict(l=12, r=60, t=34, b=28),
        xaxis=dict(
            range=[0, max(120, max(prev_vals + cur_vals + [100]) + 16)],
            title="% Cumplimiento",
            gridcolor=POLAR_GRID,
            ticksuffix="%",
            zeroline=False,
        ),
        yaxis=dict(autorange="reversed", title="", showgrid=False),
        legend=dict(orientation="h", yanchor="bottom", y=1.03, xanchor="left", x=0.0),
    )
    return fig
