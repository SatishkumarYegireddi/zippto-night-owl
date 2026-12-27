"""Chart helpers. One look for every chart, and one fixed colour per thing."""
import plotly.graph_objects as go

INK, MUTED, GRID = "#191919", "#666666", "#e7e7e7"
BLUE, ORANGE, RED, GREY = "#257de0", "#f47230", "#ec4647", "#a3a8ae"
COLOURS = {"Night": BLUE, "Day": ORANGE, "Free delivery": "#00b894", "Control (pays ₹25)": "#6a4ce2"}


def style(fig, y_title="", x_title="", height=340, legend=True):
    fig.update_layout(
        height=height, margin=dict(l=8, r=16, t=16, b=8), paper_bgcolor="white", plot_bgcolor="white",
        font=dict(color=INK, size=13), showlegend=legend, bargap=0.35, hovermode="closest",
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title=None),
        hoverlabel=dict(bgcolor="white", font_color=INK), separators=".,")
    fig.update_xaxes(title=x_title, showgrid=False, linecolor=GRID, tickfont_color=MUTED, title_font_color=MUTED, automargin=True)
    fig.update_yaxes(title=y_title, gridcolor=GRID, zerolinecolor="#b5b5b5", tickfont_color=MUTED,
                     title_font_color=MUTED, automargin=True)
    return fig


def lines(table, x, y, split, y_title, x_title, fmt):
    """One line per value of `split`. Hovering shows every line at that point."""
    fig = go.Figure()
    for name, part in table.groupby(split, observed=True):
        fig.add_scatter(x=part[x], y=part[y], name=name, mode="lines+markers",
                        line=dict(color=COLOURS.get(name, BLUE), width=2), marker=dict(size=8),
                        hovertemplate=f"{name}: %{{y:{fmt}}}<extra></extra>")
    style(fig, y_title, x_title)
    fig.update_layout(hovermode="x unified")
    return fig


def bars(names, values, axis_title, fmt, signed=False, height=None):
    """Horizontal bars. With signed=True, losses are red and the label carries a minus sign."""
    colours = [RED if signed and v < 0 else BLUE for v in values]
    fig = go.Figure(go.Bar(x=list(values), y=[str(n) for n in names], orientation="h", marker=dict(color=colours, cornerradius=4),
                           text=[fmt(v) for v in values], textposition="outside", cliponaxis=False,
                           hovertemplate="%{y}: %{text}<extra></extra>"))
    style(fig, "", axis_title, height or 90 + 38 * len(names), legend=False)
    fig.update_yaxes(autorange="reversed", showgrid=False, type="category")
    low, high = min(0, min(values)), max(0, max(values))
    pad = (high - low) * 0.3 or 1
    fig.update_xaxes(showgrid=True, gridcolor=GRID, range=[low - (pad if low < 0 else 0), high + (pad if high > 0 else 0)])
    return fig


def waterfall(names, values, fmt):
    """Steps from revenue down to margin. The last bar is the total."""
    fig = go.Figure(go.Waterfall(
        x=names, y=values, measure=["relative"] * (len(names) - 1) + ["total"], text=[fmt(v) for v in values],
        textposition="outside", cliponaxis=False, connector=dict(line=dict(color=GRID, width=1)),
        increasing=dict(marker_color=BLUE), decreasing=dict(marker_color=GREY),
        totals=dict(marker_color=RED if values[-1] < 0 else BLUE), hovertemplate="%{x}: %{text}<extra></extra>"))
    style(fig, "₹ per order", "", 380, legend=False)
    running, points = 0, [0]
    for v in values[:-1]:
        running += v
        points.append(running)
    pad = (max(points) - min(points)) * 0.15 or 1
    fig.update_yaxes(range=[min(points) - (pad if min(points) < 0 else 0), max(points) + pad])
    return fig


def with_range(x, y, low, high, colour, name, y_title, x_title, fmt, band_name="95% range", dots=True):
    """A line with a shaded uncertainty band."""
    fig = go.Figure()
    fig.add_scatter(x=list(x) + list(x)[::-1], y=list(high) + list(low)[::-1], fill="toself", mode="lines",
                    line=dict(width=0), fillcolor="rgba(37,125,224,0.15)", name=band_name, hoverinfo="skip")
    fig.add_scatter(x=x, y=y, name=name, mode="lines+markers" if dots else "lines", line=dict(color=colour, width=2),
                    marker=dict(size=8), customdata=list(zip(low, high)),
                    hovertemplate=f"%{{x}}: %{{y:{fmt}}} (%{{customdata[0]:{fmt}}} to %{{customdata[1]:{fmt}}})<extra></extra>")
    return style(fig, y_title, x_title)
