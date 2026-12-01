"""Generación de gráficas corporativas limpias en Plotly."""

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
COLOR_PENDIENTE = "#94A3B8"


def _base_layout(fig: go.Figure, title: str, height: int = 360) -> go.Figure:
    fig.update_layout(
        template="plotly_white",
        title=dict(text=title, font=dict(size=15, color="#0F172A", family="Segoe UI, Arial")),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        height=height,
        margin=dict(l=35, r=25, t=55, b=40),
        font=dict(color="#1E293B", family="Segoe UI, Arial", size=12),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1,
            font=dict(color="#1E293B", size=12),
        ),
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
            customdata=plot_df[["Departamento_Cod", "Evaluables", "Cumplen", "Fuera_de_Meta"]],
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Cumplimiento: %{y:.1f}%<br>"
                "Cumplen: %{customdata[2]} / %{customdata[1]} evaluables<br>"
                "Fuera de meta: %{customdata[3]}<extra></extra>"
            ),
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


def chart_department_stacked_status(dept_df: pd.DataFrame) -> go.Figure:
    """Barras apiladas por departamento comparando Cumple, Fuera de meta y Pendiente."""
    if dept_df.empty:
        return _base_layout(go.Figure(), "Estado por departamento")

    fig = go.Figure()
    for col, label, color in [
        ("Cumplen", STATUS_CUMPLE, COLOR_CUMPLE),
        ("Fuera_de_Meta", STATUS_FUERA, COLOR_FUERA),
        ("Pendientes", STATUS_PENDIENTE, COLOR_PENDIENTE),
    ]:
        fig.add_trace(
            go.Bar(
                name=label,
                x=dept_df["Departamento"],
                y=dept_df[col],
                marker_color=color,
            )
        )
    fig.update_layout(barmode="stack")
    return _base_layout(fig, "Registros por estado en cada departamento")


def chart_department_indicators_pct(ind_df: pd.DataFrame, dept_name: str) -> go.Figure:
    """Barras horizontales con el % de cumplimiento de cada indicador del departamento."""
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
            customdata=plot_df[["Unidad", "Tipo_Indicador", "Evaluables", "Pendientes"]],
            hovertemplate=(
                "<b>%{y}</b><br>"
                "Cumplimiento: %{x:.1f}%<br>"
                "Unidad: %{customdata[0]} | Tipo: %{customdata[1]}<br>"
                "Evaluables: %{customdata[2]} | Pendientes: %{customdata[3]}<extra></extra>"
            ),
        )
    )
    fig.update_xaxes(range=[0, 130], ticksuffix="%")
    fig.add_vline(x=100, line_dash="dash", line_color="#64748B")
    height = max(320, 48 * len(plot_df) + 90)
    return _base_layout(fig, f"% Cumplimiento por indicador — {dept_name}", height=height)


def chart_department_indicators_status(ind_df: pd.DataFrame, dept_name: str) -> go.Figure:
    """Barras apiladas mostrando cuántos registros Cumplen, Fuera de meta y Pendientes tiene cada indicador."""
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
    """Gráfica de comparación Meta vs Real para un solo indicador (misma unidad)."""
    if series_df.empty:
        return _base_layout(go.Figure(), f"{indicador} (sin datos)", height=height)

    has_real_df = series_df[series_df["Real"].notna()]
    if show_all_periods or has_real_df.empty:
        valid_df = series_df[series_df["Meta"].notna() | series_df["Real"].notna()].copy()
    else:
        # Mostrar solo los períodos que ya tienen resultado Real cargado para evitar barras diminutas
        valid_df = has_real_df.copy()

    if valid_df.empty:
        fig = go.Figure()
        fig.add_annotation(
            text="Sin metas ni resultados reales cargados aún en este rango.",
            showarrow=False,
            font=dict(size=13, color="#475569"),
        )
        return _base_layout(fig, f"{indicador} ({unit})", height=height)

    scale = 100.0 if unit == "%" else 1.0
    meta_y = valid_df["Meta"] * scale
    real_y = valid_df["Real"] * scale

    bar_colors = [
        COLOR_CUMPLE
        if st == STATUS_CUMPLE
        else (COLOR_FUERA if st == STATUS_FUERA else CORPORATE_SKY)
        for st in valid_df["estado"]
    ]

    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Real",
            x=valid_df["Semana_Etiqueta"],
            y=real_y,
            marker_color=bar_colors,
            text=[format_value(v, unit) for v in valid_df["Real"]],
            textposition="outside",
            textfont=dict(color="#0F172A", size=11),
            hovertemplate="<b>%{x}</b><br>Real: %{text}<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            name="Meta",
            x=valid_df["Semana_Etiqueta"],
            y=meta_y,
            mode="lines+markers",
            line=dict(color=COLOR_ALERTA, width=2.5, dash="dash"),
            marker=dict(size=7, color=COLOR_ALERTA),
            text=[format_value(v, unit) for v in valid_df["Meta"]],
            hovertemplate="<b>%{x}</b><br>Meta: %{text}<extra></extra>",
        )
    )

    if unit == "%":
        max_pct = max(
            float(meta_y.max()) if meta_y.notna().any() else 0.0,
            float(real_y.max()) if real_y.notna().any() else 0.0,
        )
        tickformat = ".3f" if max_pct < 1.0 else ".1f"
        fig.update_yaxes(
            ticksuffix="%",
            tickformat=tickformat,
            range=[0, max(max_pct * 1.25, 0.001) if max_pct > 0 else 100],
        )
    else:
        max_val = max(
            float(meta_y.max()) if meta_y.notna().any() else 0.0,
            float(real_y.max()) if real_y.notna().any() else 0.0,
        )
        if max_val > 0:
            fig.update_yaxes(range=[0, max_val * 1.22])

    return _base_layout(fig, f"Meta vs Real — {indicador} ({unit})", height=height)


def chart_evolution_lines(
    df: pd.DataFrame,
    granularity: str = "Semanal",
    indicator_name: str | None = None,
) -> go.Figure:
    """Gráfica de líneas cronológicas para evolución semanal o mensual."""
    if df.empty:
        return _base_layout(go.Figure(), "Evolución temporal (sin datos)")

    if indicator_name:
        sub = df[df["Indicador"] == indicator_name].copy()
        if sub.empty:
            return _base_layout(go.Figure(), "Sin registros para este indicador")
        unit = str(sub["Unidad"].iloc[0])
        scale = 100.0 if unit == "%" else 1.0

        if granularity == "Mensual":
            agg = (
                sub.groupby(["Mes", "Orden_Mes_Clave"], as_index=False)
                .agg(Meta=("Meta", "mean"), Real=("Real", "mean"))
                .sort_values("Orden_Mes_Clave")
            )
            x_col = "Mes"
        else:
            agg = sub.sort_values(["Fecha_Inicio", "Orden_Periodo"]).copy()
            x_col = "Semana_Etiqueta"

        fig = go.Figure()
        fig.add_trace(
            go.Scatter(
                name="Resultado Real",
                x=agg[x_col],
                y=agg["Real"] * scale,
                mode="lines+markers",
                line=dict(color=CORPORATE_BLUE, width=3),
                marker=dict(size=8),
                connectgaps=False,
                text=[format_value(v, unit) for v in agg["Real"]],
                hovertemplate="<b>%{x}</b><br>Real: %{text}<extra></extra>",
            )
        )
        fig.add_trace(
            go.Scatter(
                name="Meta",
                x=agg[x_col],
                y=agg["Meta"] * scale,
                mode="lines",
                line=dict(color=COLOR_ALERTA, width=2, dash="dot"),
                connectgaps=False,
                text=[format_value(v, unit) for v in agg["Meta"]],
                hovertemplate="<b>%{x}</b><br>Meta: %{text}<extra></extra>",
            )
        )
        if unit == "%":
            max_pct = max(
                float((agg["Meta"] * scale).max()) if agg["Meta"].notna().any() else 0.0,
                float((agg["Real"] * scale).max()) if agg["Real"].notna().any() else 0.0,
            )
            fig.update_yaxes(
                ticksuffix="%",
                tickformat=".3f" if max_pct < 1.0 else ".1f",
            )
        return _base_layout(fig, f"Evolución {granularity.lower()} — {indicator_name} ({unit})", height=390)

    eval_df = df[df["evaluable"] == True].copy()  # noqa: E712
    if eval_df.empty:
        return _base_layout(go.Figure(), "Sin registros evaluables para trazar evolución")

    if granularity == "Mensual":
        grp = (
            eval_df.groupby(["Mes", "Orden_Mes_Clave"], as_index=False)
            .agg(
                Evaluables=("evaluable", "sum"),
                Cumplen=("estado", lambda s: int((s == STATUS_CUMPLE).sum())),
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
            )
            .sort_values("Orden_Periodo")
        )
        x_col = "Semana_Etiqueta"

    grp["Tasa_Pct"] = grp["Cumplen"] / grp["Evaluables"] * 100.0
    fig = go.Figure(
        go.Scatter(
            name="% Cumplimiento (Evaluables)",
            x=grp[x_col],
            y=grp["Tasa_Pct"],
            mode="lines+markers",
            line=dict(color=CORPORATE_BLUE, width=3),
            marker=dict(size=8),
            customdata=grp[["Cumplen", "Evaluables"]],
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Cumplimiento: %{y:.1f}%<br>"
                "Cumplen: %{customdata[0]} / %{customdata[1]} evaluables<extra></extra>"
            ),
        )
    )
    fig.add_hline(y=100, line_dash="dash", line_color="#64748B")
    fig.update_yaxes(range=[0, 114], ticksuffix="%")
    return _base_layout(
        fig,
        f"Evolución {granularity.lower()} del % de cumplimiento (solo registros evaluables)",
        height=390,
    )
