"""Generación de gráficas corporativas en Plotly priorizando gráficas de líneas."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.rules import STATUS_CUMPLE, STATUS_FUERA, STATUS_PENDIENTE, format_value

CORPORATE_BLUE = "#1B365D"
CORPORATE_SKY = "#0F4C81"
COLOR_CUMPLE = "#15803D"
COLOR_FUERA = "#B91C1C"
COLOR_ALERTA = "#D97706"
COLOR_PENDIENTE = "#64748B"


def _base_layout(fig: go.Figure, title: str, height: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(size=15, color="#0F172A", family="Segoe UI, Arial")),
        paper_bgcolor="rgba(255,255,255,0.96)",
        plot_bgcolor="rgba(255,255,255,0.96)",
        height=height,
        margin=dict(l=38, r=25, t=55, b=38),
        font=dict(color="#1E293B", family="Segoe UI, Arial", size=12),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(color="#1E293B", size=12),
        ),
        hovermode="x unified",
    )
    fig.update_xaxes(
        showgrid=False,
        linecolor="#CBD5E1",
        tickfont=dict(color="#334155", size=11),
        title_font=dict(color="#1E293B", size=12),
    )
    fig.update_yaxes(
        gridcolor="#E2E8F0",
        zerolinecolor="#CBD5E1",
        tickfont=dict(color="#334155", size=11),
        title_font=dict(color="#1E293B", size=12),
    )
    return fig


def chart_main_line_trend(
    df: pd.DataFrame,
    indicator_name: str | None = None,
    granularity: str = "Semanal",
    show_all_periods: bool = False,
    height: int = 410,
) -> go.Figure:
    """Gráfica principal de líneas para vista ejecutiva TV y seguimiento.

    - Si indicator_name está definido: traza Real vs Meta en su propia unidad.
    - Si es None: traza % de cumplimiento sobre evaluables (escala adimensional segura).
    """
    if df.empty:
        return _base_layout(go.Figure(), "Evolución temporal (sin datos)", height=height)

    if indicator_name:
        return chart_indicator_lines_meta_vs_real(
            df[df["Indicador"] == indicator_name],
            indicador=indicator_name,
            unit=str(df[df["Indicador"] == indicator_name]["Unidad"].iloc[0])
            if not df[df["Indicador"] == indicator_name].empty
            else "",
            granularity=granularity,
            show_all_periods=show_all_periods,
            height=height,
        )

    eval_df = df[df["evaluable"] == True].copy()  # noqa: E712
    if eval_df.empty:
        fig = go.Figure()
        fig.add_annotation(
            text="No hay registros evaluables con los filtros seleccionados.",
            showarrow=False,
            font=dict(size=14, color="#475569"),
        )
        return _base_layout(fig, "Tendencia de cumplimiento (registros evaluables)", height=height)

    if granularity == "Mensual":
        grp = (
            eval_df.groupby(["Mes", "Orden_Mes_Clave"], as_index=False)
            .agg(
                Evaluables=("evaluable", "sum"),
                Cumplen=("estado", lambda s: int((s == STATUS_CUMPLE).sum())),
                Fuera=("estado", lambda s: int((s == STATUS_FUERA).sum())),
            )
            .sort_values("Orden_Mes_Clave")
        )
        x_col = "Mes"
    else:
        grp = (
            eval_df.groupby(["Semana_Etiqueta", "Orden_Periodo"], as_index=False)
            .agg(
                Evaluables=("evaluable", "sum"),
                Cumplen=("estado", lambda s: int((s == STATUS_CUMPLE).sum())),
                Fuera=("estado", lambda s: int((s == STATUS_FUERA).sum())),
            )
            .sort_values("Orden_Periodo")
        )
        x_col = "Semana_Etiqueta"

    grp["Tasa_Pct"] = grp["Cumplen"] / grp["Evaluables"] * 100.0
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            name="% Cumplimiento (Evaluables)",
            x=grp[x_col],
            y=grp["Tasa_Pct"],
            mode="lines+markers+text",
            line=dict(color=CORPORATE_BLUE, width=3.5),
            marker=dict(
                size=11,
                color=[COLOR_CUMPLE if v >= 85 else (COLOR_ALERTA if v >= 60 else COLOR_FUERA) for v in grp["Tasa_Pct"]],
                line=dict(width=2, color="#FFFFFF"),
            ),
            text=[f"{v:.1f}%" for v in grp["Tasa_Pct"]],
            textposition="top center",
            textfont=dict(color="#0F172A", size=11),
            customdata=grp[["Cumplen", "Evaluables", "Fuera"]],
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Cumplimiento: %{y:.1f}%<br>"
                "Cumplen: %{customdata[0]} / %{customdata[1]} evaluables<br>"
                "Fuera de meta: %{customdata[2]}<extra></extra>"
            ),
        )
    )
    fig.add_hline(
        y=100,
        line_dash="dash",
        line_color=COLOR_ALERTA,
        annotation_text="Objetivo 100%",
        annotation_position="top left",
    )
    fig.update_yaxes(range=[0, 118], ticksuffix="%")
    return _base_layout(
        fig,
        f"Tendencia {granularity.lower()} de cumplimiento (% sobre evaluables — haz clic en un punto para ver detalle)",
        height=height,
    )


def chart_indicator_lines_meta_vs_real(
    series_df: pd.DataFrame,
    indicador: str,
    unit: str,
    granularity: str = "Semanal",
    show_all_periods: bool = False,
    height: int = 380,
) -> go.Figure:
    """Gráfica de líneas diferenciadas Meta vs Real para un único indicador."""
    if series_df.empty:
        return _base_layout(go.Figure(), f"{indicador} (sin datos)", height=height)

    work = series_df.copy()
    if granularity == "Mensual":
        agg = (
            work.groupby(["Mes", "Orden_Mes_Clave"], as_index=False)
            .agg(
                Meta=("Meta", "mean"),
                Real=("Real", "mean"),
                estado=("estado", "last"),
            )
            .sort_values("Orden_Mes_Clave")
        )
        x_col = "Mes"
        plot_df = agg if (show_all_periods or agg["Real"].notna().sum() == 0) else agg[agg["Real"].notna()]
    else:
        work = work.sort_values(["Fecha_Inicio", "Orden_Periodo"])
        x_col = "Semana_Etiqueta"
        has_real = work["Real"].notna()
        plot_df = work if (show_all_periods or has_real.sum() == 0) else work[has_real]

    if plot_df.empty or (plot_df["Meta"].isna().all() and plot_df["Real"].isna().all()):
        fig = go.Figure()
        fig.add_annotation(
            text="Este indicador no tiene metas ni resultados reales cargados aún.",
            showarrow=False,
            font=dict(size=13, color="#475569"),
        )
        return _base_layout(fig, f"{indicador} ({unit})", height=height)

    scale = 100.0 if unit == "%" else 1.0
    meta_y = plot_df["Meta"] * scale
    real_y = plot_df["Real"] * scale

    marker_colors = [
        COLOR_CUMPLE
        if st == STATUS_CUMPLE
        else (COLOR_FUERA if st == STATUS_FUERA else CORPORATE_SKY)
        for st in plot_df["estado"]
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            name="Resultado Real",
            x=plot_df[x_col],
            y=real_y,
            mode="lines+markers+text",
            line=dict(color=CORPORATE_BLUE, width=3.5),
            marker=dict(size=10, color=marker_colors, line=dict(width=1.5, color="#FFFFFF")),
            text=[format_value(v, unit) if pd.notna(v) else "" for v in plot_df["Real"]],
            textposition="top center",
            textfont=dict(color="#0F172A", size=10),
            connectgaps=False,
            hovertemplate="<b>%{x}</b><br>Real: %{text}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Meta",
            x=plot_df[x_col],
            y=meta_y,
            mode="lines+markers",
            line=dict(color=COLOR_ALERTA, width=2.5, dash="dash"),
            marker=dict(size=6, color=COLOR_ALERTA),
            text=[format_value(v, unit) if pd.notna(v) else "" for v in plot_df["Meta"]],
            connectgaps=False,
            hovertemplate="<b>%{x}</b><br>Meta: %{text}<extra></extra>",
        )
    )

    all_vals = pd.concat([meta_y.dropna(), real_y.dropna()])
    if not all_vals.empty:
        max_v = float(all_vals.max())
        min_v = float(all_vals.min())
        pad_top = max(max_v * 0.22, 0.0005 if unit == "%" else 1.0)
        low = 0.0 if min_v >= 0 else min_v * 1.15
        if unit == "%":
            tickformat = ".3f" if max_v < 1.0 else ".1f"
            fig.update_yaxes(ticksuffix="%", tickformat=tickformat, range=[low, max_v + pad_top])
        else:
            fig.update_yaxes(range=[low, max_v + pad_top])

    return _base_layout(fig, f"Meta vs Real — {indicador} ({unit})", height=height)


def chart_status_evolution_lines(df: pd.DataFrame, granularity: str = "Semanal", height: int = 360) -> go.Figure:
    """Gráfica de líneas con la evolución de registros Cumple, Fuera de meta y Pendientes."""
    if df.empty:
        return _base_layout(go.Figure(), "Evolución de estados (sin datos)", height=height)

    if granularity == "Mensual":
        grp = (
            df.groupby(["Mes", "Orden_Mes_Clave"], as_index=False)
            .agg(
                Cumplen=("estado", lambda s: int((s == STATUS_CUMPLE).sum())),
                Fuera=("estado", lambda s: int((s == STATUS_FUERA).sum())),
                Pendientes=("estado", lambda s: int((s == STATUS_PENDIENTE).sum())),
            )
            .sort_values("Orden_Mes_Clave")
        )
        x_col = "Mes"
    else:
        grp = (
            df.groupby(["Semana_Etiqueta", "Orden_Periodo"], as_index=False)
            .agg(
                Cumplen=("estado", lambda s: int((s == STATUS_CUMPLE).sum())),
                Fuera=("estado", lambda s: int((s == STATUS_FUERA).sum())),
                Pendientes=("estado", lambda s: int((s == STATUS_PENDIENTE).sum())),
            )
            .sort_values("Orden_Periodo")
        )
        x_col = "Semana_Etiqueta"

    fig = go.Figure()
    for col, label, color in [
        ("Cumplen", STATUS_CUMPLE, COLOR_CUMPLE),
        ("Fuera", STATUS_FUERA, COLOR_FUERA),
        ("Pendientes", STATUS_PENDIENTE, COLOR_PENDIENTE),
    ]:
        fig.add_trace(
            go.Scatter(
                name=label,
                x=grp[x_col],
                y=grp[col],
                mode="lines+markers",
                line=dict(color=color, width=2.5),
                marker=dict(size=6),
            )
        )
    return _base_layout(fig, f"Evolución {granularity.lower()} del estado de los indicadores", height=height)


def chart_department_performance(dept_df: pd.DataFrame) -> go.Figure:
    """Gráfica de barras del % de cumplimiento entre registros evaluables por departamento."""
    if dept_df.empty:
        return _base_layout(go.Figure(), "Desempeño por departamento (sin datos)")

    plot_df = dept_df.copy()
    plot_df["Tasa_Plot"] = plot_df["Tasa_Cumplimiento_Pct"].fillna(0.0)
    plot_df["Etiqueta"] = plot_df.apply(
        lambda r: f"{r['Tasa_Plot']:.1f}% ({r['Cumplen']}/{r['Evaluables']})"
        if r["Evaluables"] > 0
        else "Sin evaluables",
        axis=1,
    )

    fig = go.Figure(
        go.Bar(
            x=plot_df["Departamento"],
            y=plot_df["Tasa_Plot"],
            text=plot_df["Etiqueta"],
            textposition="outside",
            textfont=dict(color="#0F172A", size=12),
            marker_color=CORPORATE_SKY,
        )
    )
    fig.add_hline(y=100, line_dash="dash", line_color="#475569", annotation_text="100%")
    fig.update_yaxes(range=[0, 120], ticksuffix="%")
    return _base_layout(fig, "Cumplimiento entre registros evaluables por departamento")


def chart_status_distribution(df: pd.DataFrame) -> go.Figure:
    """Distribución general de estados (Cumple, Fuera de meta, Pendiente)."""
    counts = (
        df["estado"]
        .value_counts()
        .reindex([STATUS_CUMPLE, STATUS_FUERA, STATUS_PENDIENTE], fill_value=0)
        .reset_index()
    )
    counts.columns = ["Estado", "Registros"]

    color_map = {
        STATUS_CUMPLE: COLOR_CUMPLE,
        STATUS_FUERA: COLOR_FUERA,
        STATUS_PENDIENTE: COLOR_PENDIENTE,
    }

    fig = px.pie(
        counts,
        names="Estado",
        values="Registros",
        hole=0.55,
        color="Estado",
        color_discrete_map=color_map,
    )
    fig.update_traces(
        textinfo="value+percent",
        textfont=dict(color="#0F172A", size=12),
        hovertemplate="<b>%{label}</b><br>Registros: %{value} (%{percent})<extra></extra>",
    )
    return _base_layout(fig, "Distribución de estados de los registros")


def chart_department_indicators_pct(ind_df: pd.DataFrame, dept_name: str) -> go.Figure:
    """Gráfica de tendencia / puntos de % de cumplimiento de cada indicador del departamento."""
    if ind_df.empty:
        return _base_layout(go.Figure(), f"Indicadores de {dept_name} (sin datos)")

    plot_df = ind_df.sort_values("Tasa_Cumplimiento_Pct", ascending=True, na_position="first").copy()
    plot_df["Tasa_Plot"] = plot_df["Tasa_Cumplimiento_Pct"].fillna(0.0)
    plot_df["Etiqueta"] = plot_df.apply(
        lambda r: f"{r['Tasa_Plot']:.1f}% ({r['Cumplen']}/{r['Evaluables']})"
        if r["Evaluables"] > 0
        else "Sin datos reales",
        axis=1,
    )
    colors = [
        COLOR_PENDIENTE
        if row["Evaluables"] == 0
        else (COLOR_CUMPLE if row["Tasa_Plot"] >= 99.9 else (COLOR_ALERTA if row["Tasa_Plot"] >= 50 else COLOR_FUERA))
        for _, row in plot_df.iterrows()
    ]

    fig = go.Figure(
        go.Bar(
            y=plot_df["Indicador"],
            x=plot_df["Tasa_Plot"],
            orientation="h",
            marker_color=colors,
            text=plot_df["Etiqueta"],
            textposition="outside",
            textfont=dict(color="#0F172A", size=11),
        )
    )
    fig.update_xaxes(range=[0, 130], ticksuffix="%")
    fig.add_vline(x=100, line_dash="dash", line_color="#64748B")
    height = max(320, 48 * len(plot_df) + 90)
    return _base_layout(fig, f"% Cumplimiento por indicador — {dept_name}", height=height)


def chart_department_indicators_status(ind_df: pd.DataFrame, dept_name: str) -> go.Figure:
    """Distribución de registros por indicador dentro de un departamento."""
    if ind_df.empty:
        return _base_layout(go.Figure(), f"Estatus por indicador — {dept_name}")

    plot_df = ind_df.sort_values("Indicador", ascending=False).copy()
    fig = go.Figure()
    for col, label, color in [
        ("Cumplen", STATUS_CUMPLE, COLOR_CUMPLE),
        ("Fuera_de_Meta", STATUS_FUERA, COLOR_FUERA),
        ("Pendientes", STATUS_PENDIENTE, COLOR_PENDIENTE),
    ]:
        fig.add_trace(
            go.Bar(
                name=label,
                y=plot_df["Indicador"],
                x=plot_df[col],
                orientation="h",
                marker_color=color,
            )
        )
    fig.update_layout(barmode="stack")
    height = max(320, 48 * len(plot_df) + 90)
    return _base_layout(fig, f"Distribución de registros por indicador — {dept_name}", height=height)


def chart_indicator_meta_vs_real(
    series_df: pd.DataFrame,
    indicador: str,
    unit: str,
    show_all_periods: bool = False,
    height: int = 380,
) -> go.Figure:
    """Alias en líneas para comparación Meta vs Real de un indicador."""
    return chart_indicator_lines_meta_vs_real(
        series_df,
        indicador=indicador,
        unit=unit,
        granularity="Semanal",
        show_all_periods=show_all_periods,
        height=height,
    )


def chart_evolution_lines(
    df: pd.DataFrame,
    granularity: str = "Semanal",
    indicator_name: str | None = None,
) -> go.Figure:
    """Gráfica de líneas cronológicas para evolución semanal o mensual."""
    return chart_main_line_trend(
        df,
        indicator_name=indicator_name,
        granularity=granularity,
        show_all_periods=True,
        height=390,
    )
