
-- DWS 层: 商品价格弹性计算
-- 来源: dwd.store_daily_summary + dwd.competitor_pricing_daily
-- 计算我方价格变化 vs 需求变化的弹性系数
-- 这是知识图谱的核心输入 (场景1: 历史价格弹性查询)

INSERT INTO dws.product_price_elasticity (
    region_code, product_category, period_month,
    our_price_avg, our_price_change_pct,   -- 我方价格变化
    demand_change_pct,                      -- 需求变化
    elasticity_coefficient,                 -- 弹性系数
    confidence_score,                       -- 置信度 (基于样本量)
    num_stores, num_weeks,
    etl_batch_id, created_at
)
WITH monthly_price AS (
    SELECT
        d.store_id,
        st.region_code,
        -- 按品类聚合 (生产环境从商品主数据获取)
        'general' AS product_category,
        date_trunc('month', d.date)::date AS period_month,
        AVG(d.avg_basket) AS basket_avg,
        SUM(d.sales_qty) AS total_qty,
        COUNT(DISTINCT d.date) AS active_days
    FROM dwd.store_daily_summary d
    JOIN ods.enterprise_store st ON d.store_id = st.store_id
    WHERE d.date >= date_trunc('month', CURRENT_DATE) - INTERVAL '12 months'
    GROUP BY d.store_id, st.region_code, date_trunc('month', d.date)
),
with_lag AS (
    SELECT
        *,
        LAG(basket_avg) OVER (
            PARTITION BY store_id, product_category
            ORDER BY period_month
        ) AS prev_basket_avg,
        LAG(total_qty) OVER (
            PARTITION BY store_id, product_category
            ORDER BY period_month
        ) AS prev_total_qty
    FROM monthly_price
)
SELECT
    region_code,
    product_category,
    period_month,
    ROUND(AVG(basket_avg)::numeric, 2) AS our_price_avg,
    -- 价格变化率
    CASE WHEN AVG(prev_basket_avg) > 0
         THEN ROUND((AVG(basket_avg) - AVG(prev_basket_avg)) / AVG(prev_basket_avg) * 100, 2)
         ELSE 0 END AS our_price_change_pct,
    -- 需求变化率
    CASE WHEN SUM(prev_total_qty) > 0
         THEN ROUND((SUM(total_qty) - SUM(prev_total_qty)) / SUM(prev_total_qty) * 100, 2)
         ELSE 0 END AS demand_change_pct,
    -- 弹性系数: 需求变化率 / 价格变化率
    -- |系数| > 1: 富有弹性, = 1: 单位弹性, < 1: 缺乏弹性
    CASE WHEN ABS(AVG(basket_avg) - AVG(prev_basket_avg)) > 0 AND SUM(prev_total_qty) > 0
         THEN ROUND(
             ((SUM(total_qty) - SUM(prev_total_qty)) / SUM(prev_total_qty))
             / ((AVG(basket_avg) - AVG(prev_basket_avg)) / AVG(prev_basket_avg)),
             3
         )
         ELSE 0 END AS elasticity_coefficient,
    -- 置信度: 基于参与计算的样本量
    CASE WHEN COUNT(*) >= 10 THEN 0.9
         WHEN COUNT(*) >= 5  THEN 0.7
         ELSE 0.5 END AS confidence_score,
    COUNT(DISTINCT store_id) AS num_stores,
    SUM(active_days) AS num_weeks,
    '{{ batch_id }}' AS etl_batch_id,
    NOW() AS created_at
FROM with_lag
WHERE prev_basket_avg IS NOT NULL
  AND prev_total_qty IS NOT NULL
GROUP BY region_code, product_category, period_month
HAVING COUNT(*) >= 3  -- 至少 3 家门店才有统计意义
ORDER BY period_month DESC
