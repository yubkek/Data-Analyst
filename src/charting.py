import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

CATEGORICAL_PALETTE = [
    "#2a78d6",  # blue
    "#008300",  # green
    "#e87ba4",  # magenta
    "#eda100",  # yellow
    "#1baf7a",  # aqua
    "#eb6834",  # orange
    "#4a3aa7",  # violet
    "#e34948",  # red
]

SEQUENTIAL_BLUE = [
    "#cde2fb",
    "#9ec5f4",
    "#6da7ec",
    "#3987e5",
    "#256abf",
    "#184f95",
    "#0d366b",
]


def _pick_axes(df: pd.DataFrame) -> tuple[str | None, str | None]:
    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    non_numeric_cols = [c for c in df.columns if c not in numeric_cols]
    x = non_numeric_cols[0] if non_numeric_cols else (df.columns[0] if len(df.columns) else None)
    y = numeric_cols[0] if numeric_cols else None
    return x, y


def build_chart(df: pd.DataFrame, spec: dict) -> go.Figure | None:
    if df is None or df.empty or len(df.columns) == 0:
        return None

    chart_type = (spec or {}).get("chart_type") or "table"
    x = (spec or {}).get("x")
    y = (spec or {}).get("y")
    series = (spec or {}).get("series")

    if chart_type == "table":
        return None

    if x not in df.columns:
        x = None
    if y not in df.columns:
        y = None
    if series not in df.columns:
        series = None

    if x is None or y is None:
        fallback_x, fallback_y = _pick_axes(df)
        x = x or fallback_x
        y = y or fallback_y

    if x is None or y is None:
        return None

    common = {"color_discrete_sequence": CATEGORICAL_PALETTE}

    try:
        if chart_type == "line":
            fig = px.line(df, x=x, y=y, color=series, markers=True, **common)
        elif chart_type == "scatter":
            fig = px.scatter(df, x=x, y=y, color=series, **common)
        elif chart_type == "pie":
            fig = px.pie(df, names=x, values=y, color_discrete_sequence=CATEGORICAL_PALETTE)
        else:
            fig = px.bar(df, x=x, y=y, color=series, **common)
    except Exception:
        return None

    fig.update_layout(
        margin=dict(l=10, r=10, t=30, b=10),
        plot_bgcolor="#fcfcfb",
        paper_bgcolor="#fcfcfb",
        font_color="#0b0b0b",
        legend_title_text=series or "",
    )
    fig.update_xaxes(gridcolor="#e1e0d9", linecolor="#c3c2b7")
    fig.update_yaxes(gridcolor="#e1e0d9", linecolor="#c3c2b7")
    return fig
