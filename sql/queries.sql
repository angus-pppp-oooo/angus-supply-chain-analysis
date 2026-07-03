-- name: avg_delivery_time_by_warehouse
SELECT manufacturing_site            AS warehouse,
       COUNT(*)                      AS shipments,
       ROUND(AVG(lead_time_days), 1) AS avg_lead_days,
       ROUND(AVG(schedule_deviation_days), 1) AS avg_vs_schedule_days,
       ROUND(100.0 * AVG(on_time), 1) AS on_time_pct
FROM shipments
WHERE is_anomaly = 0 AND lead_time_days IS NOT NULL
GROUP BY manufacturing_site
HAVING COUNT(*) >= 150
ORDER BY avg_lead_days DESC;

-- name: late_shipments
SELECT id, country, manufacturing_site AS warehouse, shipment_mode AS carrier,
       scheduled_delivery_date, delivered_to_client_date,
       schedule_deviation_days AS days_late, freight_cost_usd
FROM shipments
WHERE is_anomaly = 0 AND schedule_deviation_days > 0
ORDER BY schedule_deviation_days DESC;

-- name: cost_per_shipment_by_route
SELECT route,
       COUNT(*)                              AS shipments,
       ROUND(AVG(freight_cost_usd), 0)       AS avg_freight_usd,
       ROUND(AVG(freight_per_kg), 2)         AS avg_freight_per_kg,
       ROUND(AVG(lead_time_days), 1)         AS avg_lead_days
FROM shipments
WHERE is_anomaly = 0 AND freight_cost_usd IS NOT NULL
GROUP BY route
HAVING COUNT(*) >= 50
ORDER BY avg_freight_per_kg DESC;

-- name: performance_ranking_warehouse_carrier
SELECT manufacturing_site AS warehouse,
       shipment_mode      AS carrier,
       COUNT(*)           AS shipments,
       ROUND(100.0 * AVG(on_time), 1)        AS on_time_pct,
       ROUND(AVG(lead_time_days), 1)         AS avg_lead_days,
       ROUND(AVG(freight_per_kg), 2)         AS avg_freight_per_kg,
       RANK() OVER (ORDER BY 100.0 * AVG(on_time) DESC,
                             AVG(lead_time_days) ASC) AS rank
FROM shipments
WHERE is_anomaly = 0
GROUP BY manufacturing_site, shipment_mode
HAVING COUNT(*) >= 50
ORDER BY rank
LIMIT 15;
