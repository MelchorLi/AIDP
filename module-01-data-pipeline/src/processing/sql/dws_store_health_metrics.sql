
-- DWS 层: 门店健康度指标周/月汇总
-- 粒度: (store_id, period_type, period_start)
-- 来源: dwd.store_daily_summary + dwd.traffic_enriched + dwd.industry_benchmark
-- 计算环比/同比变化率

INSERT INTO dws.store_health_metrics (
    store_id, period_type, period_start, period_end,
    total_revenue, total_orders, avg_basket,
    customer_count, conversion_rate, units_per_transaction,
    revenue_wow_pct, revenue_mom_pct, revenue_yoy_pct,
    etl_batch_id, created_at
)
WITH weekly AS (
    SELECT
        d.store_id,
        'weekly' AS period_type,
        date_trunc('week', d.date)::date AS period_start,
        (date_trunc('week', d.date) + INTERVAL '6 days')::date AS period_end,
        SUM(d.sales_amount) AS total_revenue,
        SUM(d.order_count) AS total_orders,
        CASE WHEN SUM(d.order_count) > 0
             THEN SUM(d.sales_amount) / SUM(d.order_count)
             ELSE 0 END AS avg_basket,
        SUM(t.visitor_count) AS customer_count,
        CASE WHEN SUM(t.visitor_count) > 0
             THEN SUM(d.order_count)::float / SUM(t.visitor_count)
             ELSE 0 END AS conversion_rate,
        CASE WHEN SUM(d.order_count) > 0
             THEN SUM(d.sales_qty)::float / SUM(d.order_count)
             ELSE 0 END AS units_per_transaction
    FROM dwd.store_daily_summary d
    LEFT JOIN dwd.traffic_enriched t
        ON d.store_id = t.store_id AND d.date = t.date
    WHERE d.date >= date_trunc('week', '{{ execution_date }}'::date - INTERVAL '12 weeks')
    GROUP BY d.store_id, date_trunc('week', d.date)
),
with_lag AS (
    SELECT
        *,
        LAG(total_revenue) OVER (PARTITION BY store_id ORDER BY period_start) AS prev_week_revenue,
        LAG(total_revenue, 4) OVER (PARTITION BY store_id ORDER BY period_start) AS prev_4w_revenue,
        LAG(total_revenue, 52) OVER (PARTITION BY store_id ORDER BY period_start) AS prev_52w_revenue
    FROM weekly
)
SELECT
    store_id, period_type, period_start, period_end,
    total_revenue, total_orders, avg_basket,
    customer_count, conversion_rate, units_per_transaction,
    CASE WHEN prev_week_revenue > 0
         THEN ROUND((total_revenue - prev_week_revenue) / prev_week_revenue * 100, 2)
         ELSE NULL END AS revenue_wow_pct,
    CASE WHEN prev_4w_revenue > 0
         THEN ROUND((total_revenue - prev_4w_revenue) / prev_4w_revenue * 100, 2)
         ELSE NULL END AS revenue_mom_pct,
    CASE WHEN prev_52w_revenue > 0
         THEN ROUND((total_revenue - prev_52w_revenue) / prev_52w_revenue * 100, 2)
         ELSE NULL END AS revenue_yoy_pct,
    '{{ batch_id }}' AS etl_batch_id,
    NOW() AS created_at
FROM with_lag
WHERE period_start = date_trunc('week', '{{ execution_date }}'::date)::date
ON CONFLICT (store_id, period_type, period_start) DO UPDATE SET
    total_revenue     = EXCLUDED.total_revenue,
    total_orders      = EXCLUDED.total_orders,
    avg_basket        = EXCLUDED.avg_basket,
    customer_count    = EXCLUDED.customer_count,
    conversion_rate   = EXCLUDED.conversion_rate,
    revenue_wow_pct   = EXCLUDED.revenue_wow_pct,
    revenue_mom_pct   = EXCLUDED.revenue_mom_pct,
    revenue_yoy_pct   = EXCLUDED.revenue_yoy_pct,
    updated_at        = NOW()
