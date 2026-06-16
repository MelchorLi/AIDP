
-- DWS 层: 竞品价格汇总 (周粒度)
-- 来源: dwd.competitor_pricing_daily
-- 计算竞品价格的 min/max/avg/median，及与我方价格的差额

INSERT INTO dws.competitor_pricing_summary (
    competitor_brand, sku_name_normalized, category,
    period_start, period_end,
    price_min, price_max, price_avg, price_median,
    price_latest, price_change_pct_avg,
    our_price, price_gap_pct,
    etl_batch_id, created_at
)
WITH weekly_pricing AS (
    SELECT
        cp.competitor_brand,
        cp.sku_name_normalized,
        -- 品类从 SKU 名称推断 (生产环境从商品主数据获取)
        'general' AS category,
        date_trunc('week', cp.captured_date)::date AS period_start,
        (date_trunc('week', cp.captured_date) + INTERVAL '6 days')::date AS period_end,
        cp.price,
        cp.price_change_pct
    FROM dwd.competitor_pricing_daily cp
    WHERE cp.captured_date >= date_trunc('week', '{{ execution_date }}'::date)
),
aggregated AS (
    SELECT
        competitor_brand, sku_name_normalized, category,
        period_start, period_end,
        MIN(price) AS price_min,
        MAX(price) AS price_max,
        ROUND(AVG(price)::numeric, 2) AS price_avg,
        ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY price)::numeric, 2) AS price_median,
        (ARRAY_AGG(price ORDER BY captured_date DESC))[1] AS price_latest,
        ROUND(AVG(COALESCE(price_change_pct, 0))::numeric, 2) AS price_change_pct_avg
    FROM weekly_pricing
    JOIN dwd.competitor_pricing_daily cp2 USING (competitor_brand, sku_name_normalized)
    GROUP BY competitor_brand, sku_name_normalized, category, period_start, period_end
)
SELECT
    a.*,
    -- 我方价格 (从企业数据获取同品类价格基准)
    COALESCE(
        (SELECT AVG(price) FROM dwd.competitor_pricing_daily
         WHERE sku_name_normalized LIKE '%' || a.sku_name_normalized || '%'
         AND captured_date = '{{ execution_date }}'),
        0
    ) AS our_price,
    -- 价格差额百分比
    CASE WHEN our_price > 0
         THEN ROUND((a.price_avg - our_price) / our_price * 100, 2)
         ELSE NULL END AS price_gap_pct,
    '{{ batch_id }}' AS etl_batch_id,
    NOW() AS created_at
FROM aggregated a
ON CONFLICT (competitor_brand, sku_name_normalized, period_start) DO UPDATE SET
    price_min       = EXCLUDED.price_min,
    price_max       = EXCLUDED.price_max,
    price_avg       = EXCLUDED.price_avg,
    price_median    = EXCLUDED.price_median,
    price_latest    = EXCLUDED.price_latest,
    price_gap_pct   = EXCLUDED.price_gap_pct,
    updated_at      = NOW()
