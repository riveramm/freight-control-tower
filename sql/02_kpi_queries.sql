-- Freight Control Tower - the ten named queries behind the dashboard.
-- Business rule: a load is on time if it is delivered no more than 60 minutes after plan.
-- "Now" for the sample data is 2026-11-05 18:00.

-- name: kpi_snapshot
-- The four numbers across the top of the dashboard.
WITH params AS (SELECT '2026-11-05 18:00' AS as_of),
open_loads AS (
    SELECT * FROM loads WHERE status IN ('In Transit', 'Scheduled')
),
last7 AS (
    SELECT l.*
    FROM loads l, params p
    WHERE l.status = 'Delivered'
      AND l.actual_delivery_ts > datetime(p.as_of, '-7 days')
)
SELECT
    (SELECT ROUND(SUM(freight_value), 0) FROM open_loads)                  AS freight_value_in_motion,
    (SELECT COUNT(*) FROM open_loads)                                       AS active_loads,
    (SELECT COUNT(*) FROM open_loads WHERE status = 'In Transit')            AS in_transit,
    (SELECT ROUND(100.0 * SUM(julianday(actual_delivery_ts)
                  <= julianday(planned_delivery_ts) + 1.0/24) / COUNT(*), 1)
       FROM last7)                                                          AS otd_pct_7d,
    (SELECT COUNT(*) FROM last7)                                            AS delivered_7d;

-- name: weekly_otd
-- On-time delivery by week, for the trend line.
SELECT
    strftime('%Y-%m-%d', actual_delivery_ts, 'weekday 0', '-6 days')        AS week_start,
    COUNT(*)                                                                AS delivered,
    ROUND(100.0 * SUM(julianday(actual_delivery_ts)
          <= julianday(planned_delivery_ts) + 1.0/24) / COUNT(*), 1)        AS otd_pct
FROM loads
WHERE status = 'Delivered'
  AND actual_delivery_ts >= '2026-08-10'      -- first full week (Monday)
  AND actual_delivery_ts <  '2026-11-02'      -- last full week ends Sunday
GROUP BY week_start
ORDER BY week_start;

-- name: carrier_scorecard
-- One row per carrier: volume, service, tender acceptance and cost.
WITH delivered AS (
    SELECT l.*, ln.miles,
           (julianday(actual_delivery_ts) - julianday(planned_delivery_ts)) * 24 AS delay_hrs
    FROM loads l
    JOIN lanes ln ON ln.lane_id = l.lane_id
    WHERE l.status = 'Delivered'
)
SELECT
    c.carrier_name,
    c.mode,
    COUNT(*)                                                                AS loads,
    ROUND(100.0 * SUM(d.delay_hrs <= 1) / COUNT(*), 1)                      AS otd_pct,
    ROUND(100.0 * COUNT(*) / (COUNT(*) + SUM(d.tender_rejections)), 1)      AS tender_accept_pct,
    ROUND(AVG(CASE WHEN d.delay_hrs > 1 THEN d.delay_hrs END), 1)           AS avg_late_hrs,
    ROUND(SUM(d.linehaul_cost) / SUM(d.miles), 2)                           AS cost_per_mile
FROM delivered d
JOIN carriers c ON c.carrier_id = d.carrier_id
GROUP BY c.carrier_name, c.mode
ORDER BY otd_pct DESC;

-- name: worst_lanes
-- Lanes with the lowest on-time rate (minimum 20 loads).
SELECT
    ln.origin_city || ', ' || ln.origin_state || ' -> ' || dc.dc_name       AS lane,
    ln.miles,
    COUNT(*)                                                                AS loads,
    ROUND(100.0 * SUM(julianday(l.actual_delivery_ts)
          <= julianday(l.planned_delivery_ts) + 1.0/24) / COUNT(*), 1)      AS otd_pct
FROM loads l
JOIN lanes ln ON ln.lane_id = l.lane_id
JOIN dcs dc   ON dc.dc_id = ln.dest_dc_id
WHERE l.status = 'Delivered'
GROUP BY lane, ln.miles
HAVING COUNT(*) >= 20
ORDER BY otd_pct ASC
LIMIT 5;

-- name: detention_by_dc
-- Detention past 2 hours of free time, last 30 days.
SELECT
    dc.dc_name,
    COUNT(*)                                                                AS loads_with_detention,
    ROUND(AVG(l.detention_minutes), 0)                                      AS avg_wait_min,
    ROUND(SUM(l.detention_cost), 0)                                         AS detention_cost
FROM loads l
JOIN lanes ln ON ln.lane_id = l.lane_id
JOIN dcs dc   ON dc.dc_id = ln.dest_dc_id
WHERE l.status = 'Delivered'
  AND l.detention_minutes > 120
  AND l.actual_delivery_ts > datetime('2026-11-05 18:00', '-30 days')
GROUP BY dc.dc_name
ORDER BY detention_cost DESC;

-- name: inventory_risk
-- SKUs that run out before the next inbound arrives.
SELECT
    dc.dc_name,
    i.sku,
    s.description,
    i.on_hand_units,
    i.avg_daily_demand,
    ROUND(1.0 * i.on_hand_units / i.avg_daily_demand, 1)                    AS days_of_cover,
    CAST(julianday(i.inbound_eta) - julianday(i.snapshot_date) AS INT)      AS days_to_inbound
FROM inventory i
JOIN dcs dc ON dc.dc_id = i.dc_id
JOIN skus s ON s.sku = i.sku
WHERE 1.0 * i.on_hand_units / i.avg_daily_demand
      < COALESCE(julianday(i.inbound_eta) - julianday(i.snapshot_date), 999)
  AND 1.0 * i.on_hand_units / i.avg_daily_demand < 7
ORDER BY days_of_cover ASC;

-- name: open_exceptions
-- Everything that needs a person: running late, tender trouble, stock-outs.
WITH late_in_transit AS (
    SELECT l.load_id, 'Running late' AS exception_type,
           l.freight_value AS value_at_risk
    FROM loads l
    WHERE l.status = 'In Transit'
      AND EXISTS (SELECT 1 FROM load_events e
                  WHERE e.load_id = l.load_id AND e.event_type = 'ETA updated')
),
tender_trouble AS (
    SELECT l.load_id, 'Tender rejected' AS exception_type,
           l.freight_value AS value_at_risk
    FROM loads l
    WHERE l.status IN ('Scheduled', 'In Transit')
      AND l.tender_rejections >= 1
),
stockouts AS (
    -- value at risk = units short between running out and the inbound arriving
    SELECT i.dc_id || '-' || i.sku AS load_id, 'Stock-out risk' AS exception_type,
           (julianday(i.inbound_eta) - julianday(i.snapshot_date)
            - 1.0 * i.on_hand_units / i.avg_daily_demand)
           * i.avg_daily_demand * s.unit_cost AS value_at_risk
    FROM inventory i
    JOIN skus s ON s.sku = i.sku
    WHERE 1.0 * i.on_hand_units / i.avg_daily_demand
          < julianday(i.inbound_eta) - julianday(i.snapshot_date)
      AND 1.0 * i.on_hand_units / i.avg_daily_demand < 7
)
SELECT exception_type, COUNT(*) AS open_count, ROUND(SUM(value_at_risk), 0) AS value_at_risk
FROM (SELECT * FROM late_in_transit
      UNION ALL SELECT * FROM tender_trouble
      UNION ALL SELECT * FROM stockouts)
GROUP BY exception_type
ORDER BY open_count DESC;

-- name: risk_queue
-- Each open exception, ranked by dollars at risk. Score = share of the largest (0-100).
WITH items AS (
    SELECT 'Running late' AS risk, l.load_id AS ref,
           ln.origin_city || ', ' || ln.origin_state || ' -> ' || dc.dc_name AS where_at,
           (SELECT e.detail FROM load_events e
             WHERE e.load_id = l.load_id AND e.event_type = 'ETA updated'
             ORDER BY e.event_ts DESC LIMIT 1) AS detail,
           l.freight_value AS value_at_risk
    FROM loads l
    JOIN lanes ln ON ln.lane_id = l.lane_id
    JOIN dcs dc   ON dc.dc_id = ln.dest_dc_id
    WHERE l.status = 'In Transit'
      AND EXISTS (SELECT 1 FROM load_events e
                  WHERE e.load_id = l.load_id AND e.event_type = 'ETA updated')
    UNION ALL
    SELECT 'Tender rejected', l.load_id,
           ln.origin_city || ', ' || ln.origin_state || ' -> ' || dc.dc_name,
           l.tender_rejections || ' rejection(s), now with ' || c.carrier_name,
           l.freight_value
    FROM loads l
    JOIN lanes ln   ON ln.lane_id = l.lane_id
    JOIN dcs dc     ON dc.dc_id = ln.dest_dc_id
    JOIN carriers c ON c.carrier_id = l.carrier_id
    WHERE l.status IN ('Scheduled', 'In Transit') AND l.tender_rejections >= 1
    UNION ALL
    SELECT 'Stock-out risk', i.sku || ' ' || s.description, dc.dc_name,
           ROUND(1.0 * i.on_hand_units / i.avg_daily_demand, 1) || ' days cover, inbound in '
             || CAST(julianday(i.inbound_eta) - julianday(i.snapshot_date) AS INT) || ' days',
           (julianday(i.inbound_eta) - julianday(i.snapshot_date)
            - 1.0 * i.on_hand_units / i.avg_daily_demand) * i.avg_daily_demand * s.unit_cost
    FROM inventory i
    JOIN skus s ON s.sku = i.sku
    JOIN dcs dc ON dc.dc_id = i.dc_id
    WHERE 1.0 * i.on_hand_units / i.avg_daily_demand
          < julianday(i.inbound_eta) - julianday(i.snapshot_date)
      AND 1.0 * i.on_hand_units / i.avg_daily_demand < 7
)
SELECT risk, ref, where_at, detail,
       ROUND(value_at_risk, 0)                                              AS value_at_risk,
       CAST(ROUND(100.0 * value_at_risk
            / (SELECT MAX(value_at_risk) FROM items)) AS INT)               AS score
FROM items
ORDER BY value_at_risk DESC;

-- name: weather_impact
-- Late-September storm week vs. the rest of the period (GA/FL origins).
SELECT
    CASE WHEN weather_flag = 1 THEN 'Storm week' ELSE 'Normal' END          AS period,
    COUNT(*)                                                                AS loads,
    ROUND(100.0 * SUM(julianday(actual_delivery_ts)
          <= julianday(planned_delivery_ts) + 1.0/24) / COUNT(*), 1)        AS otd_pct
FROM loads l
JOIN lanes ln ON ln.lane_id = l.lane_id
WHERE l.status = 'Delivered' AND ln.origin_state IN ('GA', 'FL')
GROUP BY period;

-- name: recent_events
-- The latest 40 events for the live feed.
SELECT e.event_ts, e.event_type, e.detail, e.load_id,
       ln.origin_city || ', ' || ln.origin_state || ' -> ' || dc.dc_name    AS lane
FROM load_events e
JOIN loads l  ON l.load_id = e.load_id
JOIN lanes ln ON ln.lane_id = l.lane_id
JOIN dcs dc   ON dc.dc_id = ln.dest_dc_id
ORDER BY e.event_ts DESC, e.event_id DESC
LIMIT 40;
