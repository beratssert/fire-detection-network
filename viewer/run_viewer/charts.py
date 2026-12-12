"""Altair charts for the Streamlit run viewer.

Kept separate from page.py so tests that do not install Streamlit or Altair still run in CI.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import altair as alt
import pandas as pd

# High-contrast, colour-blind-friendly Okabe-Ito colours readable on a light projector background.
NODE_COLOURS: tuple[str, ...] = (
    "#0072B2",  # blue
    "#D55E00",  # vermilion
    "#009E73",  # bluish green
    "#CC79A7",  # reddish purple
    "#E69F00",  # orange
    "#56B4E9",  # sky blue
    "#000000",  # black
)


def time_chart(rows: Iterable[Mapping[str, object]], unit: str) -> alt.Chart:
    """Build a 24-hour UTC time-series line chart with points and one colour per node."""
    frame = pd.DataFrame(list(rows), columns=["time", "node", "value"])
    if not frame.empty:
        frame["time"] = pd.to_datetime(frame["time"], utc=True)

    return (
        alt.Chart(frame)
        .mark_line(point=True)
        .encode(
            x=alt.X(
                "time:T",
                title="Time (UTC)",
                scale=alt.Scale(type="utc"),
                axis=alt.Axis(format="%H:%M"),
            ),
            y=alt.Y(
                "value:Q",
                title=unit,
                scale=alt.Scale(zero=False),
            ),
            color=alt.Color(
                "node:N",
                title="Node",
                scale=alt.Scale(range=list(NODE_COLOURS)),
                legend=alt.Legend(orient="bottom"),
            ),
        )
    )
