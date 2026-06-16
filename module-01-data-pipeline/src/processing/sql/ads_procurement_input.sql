
-- ADS 层: 智能采购推荐输入数据 (场景3预计算)
-- 粒度: (store_id, sku_id, snapshot_date)
-- 关联库存、销售速度、价格弹性、竞品价格

INSERT INTO ads.procurement_input (
    store_id, sku_id, sku_name, category, snapshot_date,
    current_stock_qty, safety_stock, stock_days_remaining,
    sales_velocity_30d, daily_avg_sales_qty,
    competitor_price_avg, our_price, price_gap_pct,
    price_elasticity_coefficient,
    seasonal_factor, supplier_lead_time_days,
    profit_margin_pct, margin_opportunity,
    urgency_score, priority_rank,
    etl_batch_id, created_at
)
WITH inventory_status AS (
    SELECT
        inv.store_id,
        inv.sku_id,
        inv.sku_name,
        'general' AS category,
        inv.stock_qty   AS current_stock_qty,
        inv.safety_stock,
        -- 库存可销天数
        CASE WHEN COALESCE(sd.daily_avg_qty, 0) > 0
             THEN ROUND(inv.stock_qty / sd.daily_avg_qty, 1)
             ELSE 999 END AS stock_days_remaining,
        COALESCE(sd.sales_qty_30d, 0)   AS sales_velocity_30d,
        COALESCE(sd.daily_avg_qty, 0)   AS daily_avg_sales_qty,
        -- 季节性因子: 去年同期销量 / 年均销量 (简化: 1.0 = 无季节性)
        COALESCE(sd.seasonal_factor, 1.0) AS seasonal_factor
    FROM ods.enterprise_inventory inv
    LEFT JOIN LATERAL (
        -- 最近 30 天销售汇总
        SELECT
            SUM(sales_qty) AS sales_qty_30d,
            SUM(sales_qty) / 30.0 AS daily_avg_qty
        FROM dwd.store_daily_summary
        WHERE store_id = inv.store_id
          AND date >= CURRENT_DATE - INTERVAL '30 days'
    ) sd ON TRUE
    WHERE inv.stock_qty IS NOT NULL
),
pricing_context AS (
    SELECT
        ist.store_id,
        ist.sku_id,
        -- 我方当前价格
        (SELECT AVG(price) FROM dwd.competitor_pricing_daily
         WHERE sku_name_normalized LIKE '%' || ist.sku_name || '%'
           AND captured_date = CURRENT_DATE
         LIMIT 1) AS our_price,
        -- 竞品平均价格
        cp.price_avg AS competitor_price_avg,
        cp.price_gap_pct,
        -- 价格弹性
        pe.elasticity_coefficient,
        pe.confidence_score
    FROM inventory_status ist
    LEFT JOIN dws.competitor_pricing_summary cp
        ON cp.sku_name_normalized LIKE '%' || ist.sku_name || '%'
        AND cp.period_start = date_trunc('week', CURRENT_DATE)::date
    LEFT JOIN dws.product_price_elasticity pe
        ON pe.product_category = ist.category
        AND pe.period_month = date_trunc('month', CURRENT_DATE)
)
SELECT
    ist.store_id,
    ist.sku_id,
    ist.sku_name,
    ist.category,
    CURRENT_DATE AS snapshot_date,
    ist.current_stock_qty,
    ist.safety_stock,
    ist.stock_days_remaining,
    ist.sales_velocity_30d,
    ist.daily_avg_sales_qty,
    pc.competitor_price_avg,
    COALESCE(pc.our_price, 0) AS our_price,
    COALESCE(pc.price_gap_pct, 0) AS price_gap_pct,
    COALESCE(pc.elasticity_coefficient, 0) AS price_elasticity_coefficient,
    ist.seasonal_factor,
    -- 供应商交货周期 (从采购系统获取，默认 7 天)
    7 AS supplier_lead_time_days,
    -- 利润率 (从财务系统获取，默认 30%)
    30.0 AS profit_margin_pct,
    -- 毛利机会: (竞品价格 - 我方价格) * 日均销量 * 30 天 * 利润率
    CASE WHEN pc.our_price > 0 AND pc.price_gap_pct > 0
         THEN (pc.competitor_price_avg - pc.our_price)
              * ist.daily_avg_sales_qty * 30
              * 0.30
         ELSE 0 END AS margin_opportunity,
    -- 紧急度评分 (0-100): 库存紧张 * 0.4 + 销售速度 * 0.3 + 毛利机会 * 0.3
    LEAST(100,
        (CASE WHEN ist.stock_days_remaining <= ist.supplier_lead_time_days THEN 100
              WHEN ist.stock_days_remaining <= ist.supplier_lead_time_days * 2 THEN 60
              WHEN ist.stock_days_remaining <= ist.supplier_lead_time_days * 4 THEN 30
              ELSE 0 END) * 0.4
        + (CASE WHEN ist.sales_velocity_30d > 0
                THEN LEAST(100, ist.daily_avg_sales_qty / NULLIF(ist.safety_stock, 0) * 100)
                ELSE 0 END) * 0.3
        + LEAST(100, COALESCE(pc.price_gap_pct, 0)) * 0.3
    ) AS urgency_score,
    -- 优先级排名
    ROW_NUMBER() OVER (
        PARTITION BY ist.store_id
        ORDER BY
            (CASE WHEN ist.stock_days_remaining <= 7 THEN 100
                  WHEN ist.stock_days_remaining <= 14 THEN 60
                  WHEN ist.stock_days_remaining <= 30 THEN 30
                  ELSE 0 END) * 0.4
            + (CASE WHEN ist.sales_velocity_30d > 0
                    THEN LEAST(100, ist.daily_avg_sales_qty / NULLIF(ist.safety_stock, 0) * 100)
                    ELSE 0 END) * 0.3
            + LEAST(100, COALESCE(pc.price_gap_pct, 0)) * 0.3
        DESC
    ) AS priority_rank,
    '{{ batch_id }}' AS etl_batch_id,
    NOW() AS created_at
FROM inventory_status ist
LEFT JOIN pricing_context pc
    ON ist.store_id = pc.store_id AND ist.sku_id = pc.sku_id
WHERE ist.stock_days_remaining <= 60  -- 只关注 60 天内需要补货的商品
ON CONFLICT (store_id, sku_id, snapshot_date) DO UPDATE SET
    current_stock_qty       = EXCLUDED.current_stock_qty,
    stock_days_remaining    = EXCLUDED.stock_days_remaining,
    sales_velocity_30d      = EXCLUDED.sales_velocity_30d,
    competitor_price_avg    = EXCLUDED.competitor_price_avg,
    price_gap_pct           = EXCLUDED.price_gap_pct,
    urgency_score           = EXCLUDED.urgency_score,
    priority_rank           = EXCLUDED.priority_rank,
    margin_opportunity      = EXCLUDED.margin_opportunity,
    updated_at              = NOW()
