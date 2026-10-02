from __future__ import annotations
from typing import Any, Dict, List
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

def render_gantt_waterfall(burst_results: Dict[str, Any]) -> go.Figure:
    """Build a microsecond-resolution Gantt waterfall chart mapping each worker's request timeline."""
    timings: List[Dict[str, Any]] = burst_results.get("timings", [])
    if not timings:
        fig = go.Figure()
        fig.update_layout(title="No Burst Telemetry Available")
        return fig

    # Normalize start times relative to minimum departure timestamp
    min_start_ns = min(t["request_sent_ns"] for t in timings)
    records = []
    
    for t in timings:
        start_us = (t["request_sent_ns"] - min_start_ns) / 1000.0
        ttfb_us = t.get("ttfb_ns", 1000000) / 1000.0
        duration_us = t.get("response_complete_ns", 1500000) / 1000.0
        end_us = start_us + duration_us
        
        records.append({
            "Worker": f"Worker-{t['worker_id']:02d}",
            "Start_us": start_us,
            "End_us": end_us,
            "Duration_us": duration_us,
            "TTFB_us": ttfb_us,
            "Pod": t.get("pod_name", "unknown"),
            "Status": str(t.get("status_code", 200)),
            "Trace": t.get("trace_id", "none")
        })

    df = pd.DataFrame(records)
    
    fig = px.timeline(
        df,
        x_start=pd.to_datetime(df["Start_us"], unit="us", origin="2026-01-01"),
        x_end=pd.to_datetime(df["End_us"], unit="us", origin="2026-01-01"),
        y="Worker",
        color="Pod",
        hover_data=["Duration_us", "TTFB_us", "Status", "Trace"],
        title="Microsecond Interleaving Waterfall (Cross-Pod Concurrency)",
        color_discrete_sequence=px.colors.qualitative.Plotly
    )
    
    fig.update_yaxes(autorange="reversed")
    fig.update_layout(
        xaxis_title="Time Offset (µs)",
        yaxis_title="Concurrent Workers",
        plot_bgcolor="#1e1e24",
        paper_bgcolor="#16161a",
        font=dict(color="#fffffe"),
        margin=dict(l=40, r=40, t=60, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )
    
    return fig
