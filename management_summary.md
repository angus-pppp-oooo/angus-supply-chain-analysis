# Supply Chain Operations — Management Summary

**Dataset:** USAID SCMS delivery history — 10,324 shipments, 43 destination countries, 2006–2015.
**Mapping:** warehouse = manufacturing/fulfillment site, carrier = shipment mode, route = origin → destination country.
**Data quality:** 366 anomalous shipments excluded (5 delivered-before-order, 361 impossibly fast international); lead-time KPIs based on the 4,226 shipments with a captured PO date.

## Headline KPIs
| KPI | Value |
|---|---|
| On-time delivery rate | **88.1%** |
| Late shipments | **11.9%** (1,186 shipments) |
| Avg delay when late | 21 days |
| Median lead time (PO → delivery) | 102 days |
| Median freight cost / shipment | $6,759 |

## Which warehouse needs attention?
**Strides, Bangalore, India.** — it is both the least reliable major site (82.4% on-time vs 88.1% network average) and the most expensive per kg shipped ($59.06/kg).
Slowest site by lead time: **Aurobindo Unit III, India** at 134 days avg (1.1× peers) — the lead-time spread across major sites is modest, so reliability and cost are the differentiators, not raw speed.

## Which carrier should we prefer?
**Air** — highest on-time rate (90.4%). Cost-per-kg by mode shows
**Air Charter** is the costliest ($124.84/kg); Ocean is far cheaper per kg but slower —
use it for non-urgent replenishment, keep Air for urgent orders only.

## Bottlenecks found
1. **Slow site:** Aurobindo Unit III, India runs 1.1× the peer-average lead time.
2. **Problem route:** India -> Congo, DRC — only 64.7% on-time among top-volume routes.
3. **Costly mode:** Air Charter at $124.84/kg vs Ocean at $18.36/kg.
4. **Seasonality:** on-time dips to 83.9% in February; best in April.

## Top 3 recommendations
1. **Shift non-urgent volume from Air/Air Charter to Ocean.** Air Charter costs ~7× Ocean per kg. Even moving 20% of air freight to sea on plannable replenishment orders is a direct freight saving with no service loss if ordered earlier.
2. **Audit the slowest fulfillment site (Aurobindo Unit III, India).** Its lead time is 1.1× peers at similar product mix — investigate order-processing backlog and vendor responsiveness; consider dual-sourcing its top SKUs.
3. **Fix data capture at source.** 5,732 shipments lack a usable PO date and 1,786 lack a direct freight cost — you cannot manage lead time or cost you don't record. Mandate PO-date and freight fields at booking.

*Charts in `outputs/`: lead-time box plot, on-time bar chart, cost-vs-speed scatter, site×mode heatmap, seasonality line.*
