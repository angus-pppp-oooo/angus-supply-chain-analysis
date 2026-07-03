# Supply Chain Operations Analysis

End-to-end analysis of 10,324 international shipments that extracts operational KPIs (on-time rate, lead time, freight cost), identifies underperforming warehouses, carriers and routes, and produces data-backed recommendations with charts, SQL queries, and a one-page management summary.

## Data source

**USAID SCMS Delivery History** — published on Kaggle as
[Supply Chain Shipment Pricing Data](https://www.kaggle.com/datasets/shashwatwork/supply-chain-shipment-pricing-data):
10,324 health-commodity shipments to 43 countries, 2006–2015.

The CSV ships with this repo at `data/supply_chain_data.csv` (3.8 MB). If you need to
re-download it: the Kaggle page above requires an account, and the original host
(data.usaid.gov) is offline; a byte-identical mirror lives in the GitHub LFS repo
`Mining-Team6/tugas-besar-datamining-kelompok6` under `data/raw/SCMS_Delivery_History_Dataset.csv`.

## Key findings

- **88.1% of shipments arrive on time**; the 11.9% that are late (1,186 shipments) run **21 days late on average**.
- **Bottleneck warehouse: Strides, Bangalore** — least reliable major site (82.4% on-time) *and* most expensive per kg shipped ($59/kg). Aurobindo Unit III is the slowest (134-day average lead time), but the speed spread across sites is modest (~1.1×) — reliability and cost separate the sites, not raw speed.
- **Best carrier: Air** (90.4% on-time). **Air Charter costs ~7× Ocean per kg** ($125 vs $18) — shifting plannable replenishment volume to Ocean is the biggest direct saving.
- **Worst route: India → DR Congo** — only 64.7% on-time, with 66-day average delays when late.
- **Seasonal dip:** on-time rate falls to 83.9% in February (vs a 92.0% peak in April).

Full detail in [FINDINGS.md](FINDINGS.md); one-pager in [management_summary.md](management_summary.md).

## How to run

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python analysis.py
```

One run regenerates everything: charts in `outputs/`, the SQLite database and query
results (`sql/supply_chain.db`, `outputs/sql_*.csv`), `anomalies.csv`, and
`management_summary.md`. The four required SQL queries live in
[sql/queries.sql](sql/queries.sql) and are executed against the `shipments` table.

## Definitions (column mapping)

The dataset has no literal warehouse/carrier fields, so:

| Term | Dataset field |
|---|---|
| **Warehouse** | `Manufacturing Site` — the fulfillment facility of origin |
| **Carrier** | `Shipment Mode` — Air / Air Charter / Truck / Ocean |
| **Route** | origin country (parsed from the site name) → destination `Country` |
| **Region** | destination `Country` |
| **Order date** | `PO Sent to Vendor Date` |
| **Promised date** | `Scheduled Delivery Date` |
| **On-time** | `Delivered to Client Date` ≤ `Scheduled Delivery Date` |
| **Lead time** | days from PO sent to delivered (measurable on the 4,226 direct-drop shipments with a captured PO date; RDC-fulfilled orders have no vendor PO) |

## Data cleaning notes

- Dates arrive in two formats (`2-Jun-06`, `11/13/06`) plus sentinel strings (`Date Not Captured`, `N/A - From RDC`, `Pre-PQ Process`).
- Freight cost and weight contain cross-references (`See ASN/DN-4307 (ID#:83920)`) — resolved by following the reference; 2,445 values recovered.
- 366 anomalous shipments are flagged and excluded from KPIs (`anomalies.csv`): 5 delivered before the PO was sent, 361 cross-border deliveries with physically impossible 0–2-day lead times (back-filled PO dates). No negative costs exist in the data.
