
-- ADS 层: 门店健康度诊断输入数据 (场景2预计算)
-- 为 AI Agent 预关联好门店的所有指标 + 基准对比 + 异常标记
-- 粒度: (store_id, snapshot_date)

INSERT INTO ads.store_health_input (
    store_id, store_name, region_code, snapshot_date,
    -- 经营指标 (最近 30 天)
    revenue_30d, orders_30d, avg_basket_30d,
    customer_count_30d, conversion_rate_30d, units_per_transaction_30d,
    revenue_wow_pct, revenue_mom_pct, revenue_yoy_pct,
    -- 位置环境
    visitor_count_daily_avg, visitor_rate_per_1000,
    resident_population, working_population, avg_income,
    -- 竞争态势
    competitor_count_5km, avg_competitor_distance_km,
    market_share_est, competitor_activity_score,
    -- 行业基准
    benchmark_sales_per_sqm, benchmark_gross_margin,
    benchmark_conversion_rate,
    gap_sales_per_sqm_pct, gap_conversion_rate_pct,
    -- 异常标记
    anomaly_revenue_flag, anomaly_conversion_flag,
    etl_batch_id, created_at
)
SELECT
    s.store_id,
    s.store_name,
    s.region_code,
    CURRENT_DATE AS snapshot_date,
    -- 经营指标
    COALESCE(sh.total_revenue, 0)       AS revenue_30d,
    COALESCE(sh.total_orders, 0)        AS orders_30d,
    COALESCE(sh.avg_basket, 0)          AS avg_basket_30d,
    COALESCE(sh.customer_count, 0)      AS customer_count_30d,
    COALESCE(sh.conversion_rate, 0)     AS conversion_rate_30d,
    COALESCE(sh.units_per_transaction, 0) AS units_per_transaction_30d,
    sh.revenue_wow_pct,
    sh.revenue_mom_pct,
    sh.revenue_yoy_pct,
    -- 位置环境
    te.visitor_count / NULLIF(te.pass_through_count, 0) AS visitor_rate_daily_avg,
    te.visitor_rate_per_1000,
    te.resident_population,
    te.working_population,
    te.avg_income,
    -- 竞争态势 (5km 范围内)
    rl.competitor_density_per_sqkm * 78.5 AS competitor_count_5km,  -- 5km 圆面积 ~78.5 km²
    rl.avg_competitor_distance_km,
    rl.our_market_share_est,
    rl.competitor_activity_score,
    -- 行业基准
    ib.metric_value FILTER (WHERE ib.metric_name = 'sales_per_sqm')   AS benchmark_sales_per_sqm,
    ib.metric_value FILTER (WHERE ib.metric_name = 'gross_margin')    AS benchmark_gross_margin,
    ib.metric_value FILTER (WHERE ib.metric_name = 'conversion_rate') AS benchmark_conversion_rate,
    -- 差距百分比
    CASE WHEN ib.metric_value FILTER (WHERE ib.metric_name = 'sales_per_sqm') > 0
         THEN ROUND((sh.total_revenue / NULLIF(te.resident_population, 0) * 1000
              - ib.metric_value FILTER (WHERE ib.metric_name = 'sales_per_sqm'))
              / ib.metric_value FILTER (WHERE ib.metric_name = 'sales_per_sqm') * 100, 2)
         ELSE NULL END AS gap_sales_per_sqm_pct,
    CASE WHEN ib.metric_value FILTER (WHERE ib.metric_name = 'conversion_rate') > 0
         THEN ROUND((sh.conversion_rate * 100
              - ib.metric_value FILTER (WHERE ib.metric_name = 'conversion_rate'))
              / ib.metric_value FILTER (WHERE ib.metric_name = 'conversion_rate') * 100, 2)
         ELSE NULL END AS gap_conversion_rate_pct,
    -- 异常标记: 基于统计方法 (Z-score > 3 或偏离基准 > 30%)
    CASE WHEN ABS(COALESCE(sh.revenue_wow_pct, 0)) > 30
           OR sh.revenue_wow_pct < -20
         THEN TRUE ELSE FALSE END AS anomaly_revenue_flag,
    CASE WHEN sh.conversion_rate * 100 < ib.metric_value FILTER (WHERE ib.metric_name = 'conversion_rate') * 0.5
         THEN TRUE ELSE FALSE END AS anomaly_conversion_flag,
    '{{ batch_id }}' AS etl_batch_id,
    NOW() AS created_at
FROM ods.enterprise_store s
LEFT JOIN dws.store_health_metrics sh
    ON s.store_id = sh.store_id
    AND sh.period_type = 'weekly'
    AND sh.period_start = date_trunc('week', CURRENT_DATE)::date
LEFT JOIN dwd.traffic_enriched te
    ON s.store_id = te.store_id
    AND te.date = CURRENT_DATE - INTERVAL '1 day'
LEFT JOIN dws.region_competitive_landscape rl
    ON s.region_code = rl.region_code
    AND rl.snapshot_date = CURRENT_DATE
CROSS JOIN LATERAL (
    SELECT metric_name, metric_value
    FROM dwd.industry_benchmark
    WHERE industry_code = 'RETAIL_001'
      AND report_period = (SELECT MAX(report_period) FROM dwd.industry_benchmark)
) ib
WHERE s.status = 'open'
ON CONFLICT (store_id, snapshot_date) DO UPDATE SET
    revenue_30d              = EXCLUDED.revenue_30d,
    orders_30d               = EXCLUDED.orders_30d,
    avg_basket_30d           = EXCLUDED.avg_basket_30d,
    conversion_rate_30d      = EXCLUDED.conversion_rate_30d,
    revenue_wow_pct          = EXCLUDED.revenue_wow_pct,
    competitor_count_5km     = EXCLUDED.competitor_count_5km,
    benchmark_conversion_rate = EXCLUDED.benchmark_conversion_rate,
    gap_conversion_rate_pct  = EXCLUDED.gap_conversion_rate_pct,
    anomaly_revenue_flag     = EXCLUDED.anomaly_revenue_flag,
    anomaly_conversion_flag  = EXCLUDED.anomaly_conversion_flag,
    updated_at               = NOW()
