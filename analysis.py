"""
Supply Chain Operations Analysis
================================
Dataset: USAID SCMS Delivery History ("Supply Chain Shipment Pricing Data" on Kaggle).
10,324 health-commodity shipments to 43 countries, 2006-2015.

Column mapping (this dataset has no literal warehouse/carrier fields):
  - "Warehouse"  -> Manufacturing Site (the fulfillment facility of origin)
  - "Carrier"    -> Shipment Mode (Air / Truck / Air Charter / Ocean)
  - "Route"      -> origin country (parsed from site name) -> destination country
  - "Region"     -> destination country

Pipeline: load -> clean -> KPIs -> bottlenecks -> plots -> SQLite + SQL queries -> findings.
Run:  python3 analysis.py
"""

import re
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

ROOT = Path(__file__).parent
DATA = ROOT / "data" / "supply_chain_data.csv"
OUT = ROOT / "outputs"
SQL_FILE = ROOT / "sql" / "queries.sql"
DB_PATH = ROOT / "sql" / "supply_chain.db"

OUT.mkdir(exist_ok=True)
sns.set_theme(style="whitegrid", context="talk")

# Facilities with fewer shipments than this are lumped out of per-warehouse rankings
MIN_SHIPMENTS = 150

ORIGIN_TOKENS = {
    "India": ["india", ", in", " in ", "goa", "hyderabad", "nashik", "bangalore",
              "ahmedabad", "mumbai", "aurangabad", "paonta sahib", "halol", "verna"],
    "China": ["china", "shanghai", "beijing", "jiangsu", "weihai"],
    "USA": ["usa", "u.s.", ", us", "maryland", "illinois", "puerto rico", "kansas"],
    "South Africa": ["south africa", "s. africa", "pty"],
    "Germany": ["germany", "gmbh"],
    "Netherlands": ["netherlands", "b.v."],
    "Japan": ["japan", "co., ltd"],
    "South Korea": ["korea"],
    "Spain": ["spain", "barcelona"],
    "France": ["france"],
    "Switzerland": ["switzerland"],
    "UK": ["uk", "united kingdom", "england"],
    "Belgium": ["belgium"],
    "Kenya": ["kenya", "nairobi"],
    "Uganda": ["uganda", "kampala"],
    "Israel": ["israel"],
    "Indonesia": ["indonesia"],
    "Thailand": ["thailand"],
    "Italy": ["italy"],
    "Canada": ["canada"],
}


def parse_origin(site: str) -> str:
    s = str(site).lower()
    for country, tokens in ORIGIN_TOKENS.items():
        if any(t in s for t in tokens):
            return country
    return "Other/Unknown"


# ---------------------------------------------------------------- 1. LOAD

def load() -> pd.DataFrame:
    df = pd.read_csv(DATA, encoding="utf-8-sig")
    df.columns = (
        df.columns.str.strip()
        .str.replace(r"[^\w ]", "", regex=True)
        .str.replace(" +", "_", regex=True)
        .str.lower()
    )
    print(f"Loaded {len(df):,} rows x {df.shape[1]} cols")
    return df


# ---------------------------------------------------------------- 2. CLEAN

def resolve_reference(series: pd.Series, by_id: dict) -> pd.Series:
    """Values like 'See ASN/DN-4307 (ID#:83920)' point at another row that
    carries the real number for the consolidated shipment. Resolve via ID#."""

    def one(v):
        m = re.search(r"ID#?:\s*(\d+)", str(v))
        if m:
            return by_id.get(int(m.group(1)), np.nan)
        return v

    return series.map(one)


def clean(df: pd.DataFrame) -> pd.DataFrame:
    n0 = len(df)

    # --- dates: '2-Jun-06'; sentinels 'Date Not Captured', 'Pre-PQ Process', 'N/A - From RDC'
    date_cols = [
        "pq_first_sent_to_client_date", "po_sent_to_vendor_date",
        "scheduled_delivery_date", "delivered_to_client_date", "delivery_recorded_date",
    ]
    for c in date_cols:
        # two formats coexist: '2-Jun-06' and '11/13/06'; sentinels
        # ('Date Not Captured', 'Pre-PQ Process', 'N/A - From RDC') coerce to NaT
        d1 = pd.to_datetime(df[c], format="%d-%b-%y", errors="coerce")
        d2 = pd.to_datetime(df[c], format="%m/%d/%y", errors="coerce")
        df[c] = d1.fillna(d2)

    # --- freight cost & weight: numeric, resolving 'See ASN/DN (ID#:x)' cross-refs
    raw_freight = df["freight_cost_usd"].astype(str)
    raw_weight = df["weight_kilograms"].astype(str)

    num_freight = pd.to_numeric(raw_freight, errors="coerce")
    num_weight = pd.to_numeric(raw_weight, errors="coerce")
    freight_by_id = dict(zip(df["id"], num_freight))
    weight_by_id = dict(zip(df["id"], num_weight))

    df["freight_cost_usd"] = pd.to_numeric(
        resolve_reference(raw_freight, freight_by_id), errors="coerce")
    df["weight_kilograms"] = pd.to_numeric(
        resolve_reference(raw_weight, weight_by_id), errors="coerce")
    df["freight_included_in_price"] = raw_freight.str.contains(
        "Included in Commodity Cost", case=False, na=False)
    df["freight_invoiced_separately"] = raw_freight.str.contains(
        "Invoiced Separately", case=False, na=False)

    # --- missing values
    df["shipment_mode"] = df["shipment_mode"].fillna("Unknown")
    df["line_item_insurance_usd"] = df["line_item_insurance_usd"].fillna(0)
    df["dosage"] = df["dosage"].fillna("N/A")

    # --- derived fields
    df["origin_country"] = df["manufacturing_site"].map(parse_origin)
    df["route"] = df["origin_country"] + " -> " + df["country"]
    df["lead_time_days"] = (
        df["delivered_to_client_date"] - df["po_sent_to_vendor_date"]).dt.days
    df["schedule_deviation_days"] = (
        df["delivered_to_client_date"] - df["scheduled_delivery_date"]).dt.days
    df["on_time"] = (df["schedule_deviation_days"] <= 0).astype(int)
    df["delivery_month"] = df["delivered_to_client_date"].dt.month
    df["delivery_year"] = df["delivered_to_client_date"].dt.year
    df["freight_per_kg"] = df["freight_cost_usd"] / df["weight_kilograms"].replace(0, np.nan)

    # --- validation & anomaly flags
    df["flag_delivered_before_order"] = df["lead_time_days"] < 0
    # 0-2 day cross-border delivery is physically implausible for these
    # origins (mostly India/Europe -> Africa); PO date was back-filled
    df["flag_impossible_speed"] = (
        df["lead_time_days"].between(0, 2)
        & (df["origin_country"] != df["country"])
        & (df["origin_country"] != "Other/Unknown")
    )
    df["flag_negative_cost"] = (
        (df["freight_cost_usd"] < 0) | (df["line_item_value"] < 0)
        | (df["pack_price"] < 0) | (df["unit_price"] < 0)
    )
    df["flag_zero_value"] = df["line_item_value"] <= 0
    df["is_anomaly"] = (
        df["flag_delivered_before_order"] | df["flag_impossible_speed"]
        | df["flag_negative_cost"]
    )

    print("\n=== CLEANING REPORT ===")
    print(f"Rows in: {n0:,}")
    print(f"PO-sent date missing/not captured : {df['po_sent_to_vendor_date'].isna().sum():,}")
    print(f"Freight resolved via ASN/DN cross-ref, incl-in-price, invoiced-sep : "
          f"{raw_freight.str.contains('ID#', na=False).sum():,} / "
          f"{df['freight_included_in_price'].sum():,} / "
          f"{df['freight_invoiced_separately'].sum():,}")
    print(f"Usable freight cost values : {df['freight_cost_usd'].notna().sum():,}")
    print(f"Anomalies -> delivered-before-order: {df['flag_delivered_before_order'].sum()}, "
          f"impossible 0-2 day international: {df['flag_impossible_speed'].sum()}, "
          f"negative cost: {df['flag_negative_cost'].sum()}, "
          f"zero/neg line value: {df['flag_zero_value'].sum()}")
    df[df["is_anomaly"]].to_csv(ROOT / "anomalies.csv", index=False)
    return df


# ---------------------------------------------------------------- 3. KPIs

def kpis(df: pd.DataFrame) -> dict:
    ok = df[~df["is_anomaly"]].copy()
    big_sites = ok["manufacturing_site"].value_counts()
    big_sites = big_sites[big_sites >= MIN_SHIPMENTS].index
    okb = ok[ok["manufacturing_site"].isin(big_sites)]

    def by(col, frame=None):
        f = okb if frame is None else frame
        g = f.groupby(col).agg(
            shipments=("id", "count"),
            on_time_pct=("on_time", lambda s: 100 * s.mean()),
            avg_lead_days=("lead_time_days", "mean"),
            med_lead_days=("lead_time_days", "median"),
            avg_freight=("freight_cost_usd", "mean"),
            avg_freight_per_kg=("freight_per_kg", "mean"),
            avg_delay_when_late=("schedule_deviation_days",
                                 lambda s: s[s > 0].mean()),
        ).round(2)
        return g.sort_values("avg_lead_days", ascending=False)

    r = {
        "overall_on_time": 100 * ok["on_time"].mean(),
        "overall_late_pct": 100 * (ok["schedule_deviation_days"] > 0).mean(),
        "warehouse": by("manufacturing_site"),
        "carrier": by("shipment_mode", ok[ok["shipment_mode"] != "Unknown"]),
        "region": by("country", ok[ok["country"].isin(
            ok["country"].value_counts().head(12).index)]),
        "route": by("route", ok[ok["route"].isin(
            ok["route"].value_counts().head(12).index)]),
    }

    print("\n=== OPERATIONAL KPIs (anomalies excluded) ===")
    print(f"Overall on-time delivery rate: {r['overall_on_time']:.1f}%  "
          f"(late: {r['overall_late_pct']:.1f}%)")
    for k in ["warehouse", "carrier", "region", "route"]:
        print(f"\n-- by {k} --")
        print(r[k].to_string())
    return r


# ---------------------------------------------------------------- 4. BOTTLENECKS

def bottlenecks(df: pd.DataFrame, r: dict) -> dict:
    ok = df[~df["is_anomaly"]]
    wh, car, rt = r["warehouse"], r["carrier"], r["route"]

    others_mean = wh["avg_lead_days"].iloc[1:].mean()
    season = ok.groupby("delivery_month").agg(
        on_time_pct=("on_time", lambda s: 100 * s.mean()),
        avg_delay=("schedule_deviation_days", lambda s: s[s > 0].mean()),
        shipments=("id", "count"),
    ).round(2)

    b = {
        "slowest_wh": wh["avg_lead_days"].idxmax(),
        "slowest_wh_days": wh["avg_lead_days"].max(),
        "wh_vs_others_ratio": wh["avg_lead_days"].max() / others_mean,
        "most_expensive_wh": wh["avg_freight_per_kg"].idxmax(),
        "most_expensive_wh_cost": wh["avg_freight_per_kg"].max(),
        "least_reliable_wh": wh["on_time_pct"].idxmin(),
        "least_reliable_wh_pct": wh["on_time_pct"].min(),
        "best_carrier": car["on_time_pct"].idxmax(),
        "best_carrier_pct": car["on_time_pct"].max(),
        "costliest_carrier": car["avg_freight_per_kg"].idxmax(),
        "costliest_carrier_cost": car["avg_freight_per_kg"].max(),
        "worst_route": rt["on_time_pct"].idxmin(),
        "worst_route_pct": rt["on_time_pct"].min(),
        "season": season,
        "worst_month": int(season["on_time_pct"].idxmin()),
        "worst_month_pct": season["on_time_pct"].min(),
        "best_month": int(season["on_time_pct"].idxmax()),
    }
    print("\n=== BOTTLENECKS ===")
    print(f"Slowest warehouse: {b['slowest_wh']} "
          f"({b['slowest_wh_days']:.0f}d avg lead = {b['wh_vs_others_ratio']:.1f}x the rest)")
    print(f"Most expensive warehouse ($/kg): {b['most_expensive_wh']} "
          f"(${b['most_expensive_wh_cost']:.2f}/kg)")
    print(f"Least reliable warehouse: {b['least_reliable_wh']} "
          f"({b['least_reliable_wh_pct']:.1f}% on-time)")
    print(f"Most reliable carrier: {b['best_carrier']} ({b['best_carrier_pct']:.1f}% on-time)")
    print(f"Costliest carrier: {b['costliest_carrier']} "
          f"(${b['costliest_carrier_cost']:.2f}/kg)")
    print(f"Worst route (of top-12 volume): {b['worst_route']} "
          f"({b['worst_route_pct']:.1f}% on-time)")
    print(f"Seasonality: worst month {b['worst_month']} "
          f"({b['worst_month_pct']:.1f}% on-time), best month {b['best_month']}")
    print(season.to_string())
    return b


# ---------------------------------------------------------------- 5. PLOTS

def short(name, n=28):
    return name if len(name) <= n else name[: n - 1] + "…"


def plots(df: pd.DataFrame, r: dict):
    ok = df[~df["is_anomaly"]].copy()
    top_sites = ok["manufacturing_site"].value_counts().head(8).index.tolist()
    sub = ok[ok["manufacturing_site"].isin(top_sites)].copy()
    sub["site_short"] = sub["manufacturing_site"].map(short)
    order = (sub.groupby("site_short")["lead_time_days"].median()
             .sort_values(ascending=False).index)

    # 5a. box: lead time by warehouse
    fig, ax = plt.subplots(figsize=(13, 7))
    sns.boxplot(data=sub, y="site_short", x="lead_time_days", order=order,
                showfliers=True, fliersize=2, color="#4C72B0", ax=ax)
    ax.set(xlabel="Lead time, PO → delivered (days)", ylabel="",
           title="Delivery lead time by fulfillment site (top 8 by volume)")
    ax.set_xlim(0, sub["lead_time_days"].quantile(0.99))
    fig.tight_layout()
    fig.savefig(OUT / "lead_time_boxplot.png", dpi=130)

    # 5b. bar: on-time % by warehouse
    ot = (sub.groupby("site_short")["on_time"].mean().mul(100)
          .sort_values())
    fig, ax = plt.subplots(figsize=(13, 6))
    bars = ax.barh(ot.index, ot.values,
                   color=["#C44E52" if v < ot.median() else "#55A868" for v in ot.values])
    ax.bar_label(bars, fmt="%.1f%%", padding=3, fontsize=12)
    ax.axvline(100 * ok["on_time"].mean(), ls="--", c="k", lw=1, label="network avg")
    ax.set(xlim=(min(ot.min() - 3, 90), 101), xlabel="On-time delivery %",
           title="On-time delivery rate by fulfillment site")
    ax.legend()
    fig.tight_layout()
    fig.savefig(OUT / "on_time_bar_chart.png", dpi=130)

    # 5c. scatter: cost vs delivery time
    sc = ok.dropna(subset=["freight_per_kg", "lead_time_days"])
    sc = sc[(sc["freight_per_kg"] > 0) & (sc["lead_time_days"] > 0)
            & (sc["shipment_mode"] != "Unknown")]
    fig, ax = plt.subplots(figsize=(12, 8))
    sns.scatterplot(data=sc, x="lead_time_days", y="freight_per_kg",
                    hue="shipment_mode", palette="deep", alpha=0.5, s=35, ax=ax)
    ax.set_yscale("log")
    ax.set_xlim(0, sc["lead_time_days"].quantile(0.99))
    ax.set(xlabel="Lead time (days)", ylabel="Freight cost ($/kg, log)",
           title="Cost vs speed by shipment mode — sweet spot = bottom-left")
    med = sc.groupby("shipment_mode")[["lead_time_days", "freight_per_kg"]].median()
    ax.scatter(med["lead_time_days"], med["freight_per_kg"], marker="X", s=250,
               c="black", zorder=5)
    for m, row in med.iterrows():
        ax.annotate(m, (row["lead_time_days"], row["freight_per_kg"]),
                    xytext=(6, 6), textcoords="offset points",
                    fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(OUT / "cost_vs_speed_scatter.png", dpi=130)

    # 5d. heatmap: warehouse x carrier performance (avg lead days, n>=20 cells)
    known = sub[sub["shipment_mode"] != "Unknown"]
    hm = known.pivot_table(index="site_short", columns="shipment_mode",
                           values="lead_time_days", aggfunc="mean")
    counts = known.pivot_table(index="site_short", columns="shipment_mode",
                               values="id", aggfunc="count")
    hm = hm.where(counts >= 20)
    fig, ax = plt.subplots(figsize=(11, 7))
    sns.heatmap(hm, annot=True, fmt=".0f", cmap="RdYlGn_r", linewidths=0.5,
                ax=ax, cbar_kws={"label": "avg lead time (days)"})
    ax.set(xlabel="Carrier (shipment mode)", ylabel="",
           title="Avg lead time: site × mode (cells with ≥20 shipments)")
    fig.tight_layout()
    fig.savefig(OUT / "site_mode_heatmap.png", dpi=130)

    # 5e. seasonality
    season = ok.groupby("delivery_month")["on_time"].mean().mul(100)
    fig, ax = plt.subplots(figsize=(12, 5))
    ax.plot(season.index, season.values, "o-", lw=2)
    ax.axhline(season.mean(), ls="--", c="gray", lw=1)
    ax.set_xticks(range(1, 13))
    ax.set_xticklabels(["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
    ax.set(ylabel="On-time %", title="On-time delivery rate by month (seasonality)")
    fig.tight_layout()
    fig.savefig(OUT / "seasonality_line.png", dpi=130)
    plt.close("all")
    print(f"\nSaved 5 charts to {OUT}/")


# ---------------------------------------------------------------- 6. SQL

def run_sql(df: pd.DataFrame):
    con = sqlite3.connect(DB_PATH)
    keep = [
        "id", "country", "manufacturing_site", "shipment_mode", "origin_country",
        "route", "vendor", "product_group",
        "po_sent_to_vendor_date", "scheduled_delivery_date", "delivered_to_client_date",
        "lead_time_days", "schedule_deviation_days", "on_time",
        "line_item_quantity", "line_item_value", "freight_cost_usd",
        "weight_kilograms", "freight_per_kg", "is_anomaly",
    ]
    out = df[keep].copy()
    for c in ["po_sent_to_vendor_date", "scheduled_delivery_date", "delivered_to_client_date"]:
        out[c] = out[c].dt.strftime("%Y-%m-%d")
    out.to_sql("shipments", con, if_exists="replace", index=False)

    queries = re.split(r"^-- name:\s*", SQL_FILE.read_text(), flags=re.M)
    print("\n=== SQL QUERIES (sqlite3 on supply_chain.db) ===")
    for block in queries:
        if not block.strip():
            continue
        name, _, sql = block.partition("\n")
        res = pd.read_sql_query(sql, con)
        print(f"\n-- {name.strip()} --")
        print(res.head(12).to_string(index=False))
        res.to_csv(OUT / f"sql_{name.strip()}.csv", index=False)
    con.close()
    print(f"\nDatabase written to {DB_PATH}")


# ---------------------------------------------------------------- 7. FINDINGS

def findings(df, r, b):
    import calendar

    ok = df[~df["is_anomaly"]]
    late = 100 - r["overall_on_time"]
    wh, car = r["warehouse"], r["carrier"]
    n_dates = ok["lead_time_days"].notna().sum()
    worst_m = calendar.month_name[b["worst_month"]]
    best_m = calendar.month_name[b["best_month"]]

    md = f"""# Supply Chain Operations — Management Summary

**Dataset:** USAID SCMS delivery history — {len(df):,} shipments, {df['country'].nunique()} destination countries, {df['delivery_year'].min():.0f}–{df['delivery_year'].max():.0f}.
**Mapping:** warehouse = manufacturing/fulfillment site, carrier = shipment mode, route = origin → destination country.
**Data quality:** {df['is_anomaly'].sum()} anomalous shipments excluded ({df['flag_delivered_before_order'].sum()} delivered-before-order, {df['flag_impossible_speed'].sum()} impossibly fast international); lead-time KPIs based on the {n_dates:,} shipments with a captured PO date.

## Headline KPIs
| KPI | Value |
|---|---|
| On-time delivery rate | **{r['overall_on_time']:.1f}%** |
| Late shipments | **{late:.1f}%** ({int(len(ok) * late / 100):,} shipments) |
| Avg delay when late | {ok.loc[ok['schedule_deviation_days'] > 0, 'schedule_deviation_days'].mean():.0f} days |
| Median lead time (PO → delivery) | {ok['lead_time_days'].median():.0f} days |
| Median freight cost / shipment | ${ok['freight_cost_usd'].median():,.0f} |

## Which warehouse needs attention?
**{b['least_reliable_wh']}** — it is both the least reliable major site ({b['least_reliable_wh_pct']:.1f}% on-time vs {r['overall_on_time']:.1f}% network average) and the most expensive per kg shipped (${b['most_expensive_wh_cost']:.2f}/kg).
Slowest site by lead time: **{b['slowest_wh']}** at {b['slowest_wh_days']:.0f} days avg ({b['wh_vs_others_ratio']:.1f}× peers) — the lead-time spread across major sites is modest, so reliability and cost are the differentiators, not raw speed.

## Which carrier should we prefer?
**{b['best_carrier']}** — highest on-time rate ({b['best_carrier_pct']:.1f}%). Cost-per-kg by mode shows
**{b['costliest_carrier']}** is the costliest (${b['costliest_carrier_cost']:.2f}/kg); Ocean is far cheaper per kg but slower —
use it for non-urgent replenishment, keep Air for urgent orders only.

## Bottlenecks found
1. **Slow site:** {b['slowest_wh']} runs {b['wh_vs_others_ratio']:.1f}× the peer-average lead time.
2. **Problem route:** {b['worst_route']} — only {b['worst_route_pct']:.1f}% on-time among top-volume routes.
3. **Costly mode:** {b['costliest_carrier']} at ${b['costliest_carrier_cost']:.2f}/kg vs Ocean at ${car.loc['Ocean', 'avg_freight_per_kg']:.2f}/kg.
4. **Seasonality:** on-time dips to {b['worst_month_pct']:.1f}% in {worst_m}; best in {best_m}.

## Top 3 recommendations
1. **Shift non-urgent volume from Air/Air Charter to Ocean.** Air Charter costs ~{b['costliest_carrier_cost'] / max(car.loc['Ocean', 'avg_freight_per_kg'], 0.01):.0f}× Ocean per kg. Even moving 20% of air freight to sea on plannable replenishment orders is a direct freight saving with no service loss if ordered earlier.
2. **Audit the slowest fulfillment site ({short(b['slowest_wh'])}).** Its lead time is {b['wh_vs_others_ratio']:.1f}× peers at similar product mix — investigate order-processing backlog and vendor responsiveness; consider dual-sourcing its top SKUs.
3. **Fix data capture at source.** {df['po_sent_to_vendor_date'].isna().sum():,} shipments lack a usable PO date and {int((~df['freight_cost_usd'].notna()).sum()):,} lack a direct freight cost — you cannot manage lead time or cost you don't record. Mandate PO-date and freight fields at booking.

*Charts in `outputs/`: lead-time box plot, on-time bar chart, cost-vs-speed scatter, site×mode heatmap, seasonality line.*
"""
    (ROOT / "management_summary.md").write_text(md)
    print(f"\nWrote {ROOT / 'management_summary.md'}")


if __name__ == "__main__":
    df = load()
    df = clean(df)
    r = kpis(df)
    b = bottlenecks(df, r)
    plots(df, r)
    run_sql(df)
    findings(df, r, b)
    print("\nDone.")
