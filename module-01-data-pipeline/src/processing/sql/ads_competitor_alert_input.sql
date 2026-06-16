
-- ADS 层: 竞品告警输入数据 (场景1预计算)
-- 为 AI Agent 预关联好所有需要的数据，Agent 直接查询此表
-- 粒度: (competitor_brand, region_code, snapshot_date)

INSERT INTO ads.competitor_alert_input (
    competitor_brand, region_code, snapshot_date,
    -- 价格变化
    competitor_price_avg, competitor_price_change_pct, price_gap_pct,
    -- 门店变化
    competitor_store_count, new_openings, new_closures, relocations,
    -- 自身影响
    our_revenue, our_revenue_wow_pct, our_market_share_est,
    affected_store_ids,
    -- 弹性参考
    price_elasticity_coefficient,
    etl_batch_id, created_at
)
SELECT
    cp.competitor_brand,
    rl.region_code,
    CURRENT_DATE AS snapshot_date,
    -- 价格
    cp.price_avg        AS competitor_price_avg,
    cp.price_change_pct_avg AS competitor_price_change_pct,
    cp.price_gap_pct,
    -- 门店变化
    rl.competitor_store_count,
    SUM(cc.change_type = 'OPEN') FILTER (
        WHERE cc.change_date >= CURRENT_DATE - INTERVAL '7 days'
    ) AS new_openings,
    SUM(cc.change_type = 'CLOSE') FILTER (
        WHERE cc.change_date >= CURRENT_DATE - INTERVAL '7 days'
    ) AS new_closures,
    SUM(cc.change_type = 'RELOCATE') FILTER (
        WHERE cc.change_date >= CURRENT_DATE - INTERVAL '7 days'
    ) AS relocations,
    -- 自身影响
    SUM(sh.total_revenue) FILTER (
        WHERE sh.period_type = 'weekly'
          AND sh.period_start >= date_trunc('week', CURRENT_DATE)
    ) AS our_revenue,
    AVG(sh.revenue_wow_pct) AS our_revenue_wow_pct,
    rl.our_market_share_est,
    -- 受影响门店
    ARRAY_AGG(DISTINCT os.store_id) AS affected_store_ids,
    -- 弹性系数 (从 DWS 弹性表获取)
    (SELECT elasticity_coefficient
     FROM dws.product_price_elasticity pe
     WHERE pe.region_code = rl.region_code
       AND pe.period_month = date_trunc('month', CURRENT_DATE)
     ORDER BY pe.confidence_score DESC
     LIMIT 1
    ) AS price_elasticity_coefficient,
    '{{ batch_id }}' AS etl_batch_id,
    NOW() AS created_at
FROM dws.competitor_pricing_summary cp
JOIN dws.region_competitive_landscape rl
    ON cp.period_start = rl.snapshot_date
LEFT JOIN dwd.competitor_store_change cc
    ON cc.brand = cp.competitor_brand
    AND cc.change_date = CURRENT_DATE
LEFT JOIN dws.store_health_metrics sh
    ON sh.region_code = rl.region_code
LEFT JOIN ods.enterprise_store os
    ON os.region_code = rl.region_code AND os.status = 'open'
WHERE cp.period_start = date_trunc('week', CURRENT_DATE)::date
GROUP BY
    cp.competitor_brand, rl.region_code,
    cp.price_avg, cp.price_change_pct_avg, cp.price_gap_pct,
    rl.competitor_store_count, rl.our_market_share_est
ON CONFLICT (competitor_brand, region_code, snapshot_date) DO UPDATE SET
    competitor_price_avg         = EXCLUDED.competitor_price_avg,
    competitor_price_change_pct  = EXCLUDED.competitor_price_change_pct,
    price_gap_pct                = EXCLUDED.price_gap_pct,
    competitor_store_count       = EXCLUDED.competitor_store_count,
    new_openings                 = EXCLUDED.new_openings,
    new_closures                 = EXCLUDED.new_closures,
    our_revenue                  = EXCLUDED.our_revenue,
    our_revenue_wow_pct          = EXCLUDED.our_revenue_wow_pct,
    affected_store_ids           = EXCLUDED.affected_store_ids,
    price_elasticity_coefficient = EXCLUDED.price_elasticity_coefficient,
    updated_at                   = NOW()
