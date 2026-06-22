#!/usr/bin/env python3
"""pmm-sim interactive dashboard.

Usage:
    source .venv/bin/activate
    streamlit run dashboard.py
"""

import streamlit as st
import polars as pl
import plotly.express as px
import plotly.graph_objects as go
import glob, os, re, math

st.set_page_config(page_title="pmm-sim explorer", layout="wide")
st.title("pmm-sim dashboard")
st.markdown("PropAMM benchmark explorer — 2 slots, 8 PMMs, 6 call types")

# ---------------------------------------------------------------------------
# Load data
# ---------------------------------------------------------------------------
DATA_DIR = os.path.join(os.path.dirname(__file__), "datasets")


@st.cache_data
def load_all() -> pl.DataFrame:
    """Read all parquet files, parse call_type from filename."""
    rows = []
    for fpath in sorted(glob.glob(os.path.join(DATA_DIR, "*.parquet"))):
        fname = os.path.basename(fpath)
        # filename: {slot}_{call_type}_{pmm}_{market}_{timestamp}.parquet
        parts = fname.split("_")
        if len(parts) >= 4:
            slot = parts[0]
            call_type = parts[1]
            pmm = parts[2]
        else:
            call_type = "unknown"
            pmm = "unknown"
        df = pl.read_parquet(fpath).with_columns(
            call_type=pl.lit(call_type),
        )
        rows.append(df)
    full = pl.concat(rows)
    # compute derived columns
    full = full.with_columns(
        rate=pl.col("amount_out") / pl.col("amount_in"),
    )
    return full


df = load_all()

# ---------------------------------------------------------------------------
# Sidebar controls
# ---------------------------------------------------------------------------
st.sidebar.header("Filters")

slots = sorted(df["slot"].unique().to_list())
slot = st.sidebar.selectbox("Slot", slots, index=len(slots) - 1)

pmms = sorted(df.filter(pl.col("slot") == slot)["pmm"].unique().to_list())
pmm_sel = st.sidebar.multiselect("PMM(s)", pmms, default=pmms)

call_types = sorted(
    df.filter((pl.col("slot") == slot) & (pl.col("pmm").is_in(pmm_sel)))[
        "call_type"
    ].unique().to_list()
)
call_sel = st.sidebar.multiselect("Call type(s)", call_types, default=call_types)

amt_min = float(df["amount_in"].min())
amt_max = float(df["amount_in"].max())
amt_range = st.sidebar.slider(
    "Amount in range",
    min_value=amt_min,
    max_value=amt_max,
    value=(amt_min, amt_max),
    step=1.0,
)

# ---------------------------------------------------------------------------
# Filter
# ---------------------------------------------------------------------------
mask = (
    (pl.col("slot") == slot)
    & (pl.col("pmm").is_in(pmm_sel))
    & (pl.col("call_type").is_in(call_sel))
    & (pl.col("amount_in").is_between(amt_range[0], amt_range[1]))
)
sub = df.filter(mask)

if sub.is_empty():
    st.warning("No data matches the current filter.")
    st.stop()

st.sidebar.markdown(f"**Rows: {len(sub):,}**")

# Color key
sub = sub.with_columns(
    color_key=pl.col("pmm") + " | " + pl.col("call_type")
)

# ---------------------------------------------------------------------------
# Tabs
# ---------------------------------------------------------------------------
tab1, tab2, tab3, tab4 = st.tabs(
    ["Exchange rate", "Spread", "Compute units", "Summary table"]
)

# ---------- Tab 1: Exchange rate ------------------------------------------
with tab1:
    st.subheader("amount_out / amount_in vs input size")
    fig = px.scatter(
        sub.to_pandas(),
        x="amount_in",
        y="rate",
        color="color_key",
        hover_data=["pmm", "call_type", "amount_out"],
        opacity=0.7,
        labels={"rate": "Exchange rate (out/in)", "amount_in": "Input amount"},
    )
    fig.update_traces(marker=dict(size=4))
    fig.update_layout(legend=dict(itemsizing="constant", font=dict(size=9)))
    st.plotly_chart(fig, use_container_width=True)

# ---------- Tab 2: Spread -------------------------------------------------
with tab2:
    st.subheader("Spread (bps) vs input size")
    fig = px.scatter(
        sub.to_pandas(),
        x="amount_in",
        y="spread_bps",
        color="color_key",
        hover_data=["pmm", "call_type"],
        opacity=0.7,
        labels={"spread_bps": "Spread (bps)", "amount_in": "Input amount"},
    )
    fig.update_traces(marker=dict(size=4))
    fig.update_layout(legend=dict(itemsizing="constant", font=dict(size=9)))
    st.plotly_chart(fig, use_container_width=True)

# ---------- Tab 3: Compute units ------------------------------------------
with tab3:
    st.subheader("Compute units vs input size")
    fig = px.scatter(
        sub.to_pandas(),
        x="amount_in",
        y="compute_units",
        color="color_key",
        hover_data=["pmm", "call_type"],
        opacity=0.7,
        labels={
            "compute_units": "Compute units",
            "amount_in": "Input amount",
        },
    )
    fig.update_traces(marker=dict(size=4))
    fig.update_layout(legend=dict(itemsizing="constant", font=dict(size=9)))
    st.plotly_chart(fig, use_container_width=True)

# ---------- Tab 4: Summary table ------------------------------------------
with tab4:
    st.subheader("Aggregate by (PMM, call type)")
    agg = sub.group_by(["pmm", "call_type"]).agg(
        pl.len().alias("n_swaps"),
        pl.col("amount_in").mean().alias("avg_amount_in"),
        pl.col("rate").mean().alias("avg_rate"),
        pl.col("rate").std().alias("rate_std"),
        pl.col("spread_bps").mean().alias("avg_spread_bps"),
        pl.col("compute_units").mean().alias("avg_cu"),
        pl.col("compute_units").std().alias("cu_std"),
    ).sort(["pmm", "call_type"])

    st.dataframe(
        agg.to_pandas().round(4),
        use_container_width=True,
        hide_index=True,
    )

    csv = agg.write_csv()
    st.download_button(
        "Download summary CSV", data=csv, file_name="pmm_summary.csv"
    )
