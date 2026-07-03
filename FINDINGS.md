# Findings — Supply Chain Operations Analysis

Detailed results behind the [README](README.md) headlines. All KPIs exclude the 366
flagged anomalies; lead-time figures use the 4,226 shipments with a captured PO date.
Numbers regenerate with `python analysis.py` (see `outputs/console_report.txt` for the
full tables).

## 1. Headline KPIs

| KPI | Value |
|---|---|
| On-time delivery rate | **88.1%** |
| Late shipments | 11.9% (1,186 shipments) |
| Average delay when late | 21 days |
| Median lead time (PO → delivery) | 102 days |
| Median freight cost per shipment | $6,759 |

## 2. Warehouse (fulfillment site) performance

![On-time by warehouse](outputs/on_time_bar_chart.png)

- **Strides, Bangalore is the site that needs attention**: worst on-time rate among
  major sites (**82.4%**) and the highest freight cost per kg (**$59.06/kg**).
- **Aurobindo Unit III (India) is the slowest**: 134-day average lead time. But the
  spread across major sites is only ~1.1× — speed is not what separates them.
- The reliable outliers are **Trinity Biotech (99.8% on-time)** and **ABBVIE
  Ludwigshafen (92.9%)**, showing the network can run well above average.

![Lead time by warehouse](outputs/lead_time_boxplot.png)

Every major site shows a long right tail (90-day-plus outliers) — late shipments are a
tail-risk problem, not a uniform slowness problem.

## 3. Carrier (shipment mode) performance

![Cost vs speed](outputs/cost_vs_speed_scatter.png)

| Mode | Shipments | On-time % | Avg lead (days) | Freight $/kg |
|---|---|---|---|---|
| Air | 6,111 | **90.4** | 111 | 27.99 |
| Air Charter | 650 | 88.5 | 81 | **124.84** |
| Truck | 2,476 | 81.6 | 99 | 12.03 |
| Ocean | 371 | 82.5 | 177 | 18.36 |

- **Air is the most reliable carrier** and should be preferred for urgent orders.
- **Air Charter is the cost outlier at ~7× Ocean per kg** — it buys ~30 days over
  regular Air at 4.5× the cost.
- **Truck is the cost sweet spot ($12/kg)** where ground routing is feasible.
- Ocean is cheapest for heavy freight but slow (177-day avg) and the least punctual —
  usable only for plannable replenishment ordered well ahead.

![Site × mode heatmap](outputs/site_mode_heatmap.png)

## 4. Route bottlenecks

- **India → DR Congo is the standout problem route**: 64.7% on-time (worst of the
  top-12 volume routes) and 66-day average delays when late, driven by a cluster of
  shipments scheduled for Aug 2013 that all arrived ~165 days late in Feb 2014 — a
  single disruption event, visible in `outputs/sql_late_shipments.csv`.
- Costliest per kg: **Germany → Côte d'Ivoire ($197/kg)** and **India → Nigeria
  ($126/kg)** — Nigeria's high unit cost reflects heavy air-freight reliance.

## 5. Seasonality

![Seasonality](outputs/seasonality_line.png)

On-time performance dips to **83.9% in February** (post-holiday backlog pattern) and
peaks at **92.0% in April**. The February dip also has the longest average delays
(34 days vs a 13–26-day range in other months).

## 6. Data quality (matters operationally)

- **5,732 of 10,324 shipments have no usable PO date** (5,404 are RDC-fulfilled with no
  vendor PO; 328 simply "Date Not Captured") — lead time is unmanageable where it isn't
  recorded.
- **1,786 shipments have no directly usable freight cost** (bundled into commodity cost
  or invoiced separately); another 2,445 were recovered by resolving `See ASN/DN`
  cross-references.
- 366 anomalies excluded (see `anomalies.csv`): 5 delivered-before-order, 361
  impossible 0–2-day international deliveries — symptoms of back-filled dates.

## 7. Recommendations

1. **Shift plannable volume from Air/Air Charter to Ocean or Truck.** Air Charter runs
   ~7× Ocean per kg; even a 20% shift of non-urgent air freight is a direct saving with
   no service loss if ordered earlier.
2. **Audit Strides (reliability + cost) and Aurobindo (speed).** Dual-source their top
   SKUs; investigate order-processing backlog at Aurobindo and freight contracting at
   Strides.
3. **Mandate PO-date and freight-cost capture at booking.** Over half the network's
   lead time is currently unmeasurable, and a fifth of freight spend is invisible.
