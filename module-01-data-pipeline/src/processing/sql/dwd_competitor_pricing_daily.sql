
-- DWD 层: 竞品价格每日快照
-- 粒度: (competitor_brand, sku_name, captured_date)
-- 来源: ods.external_competitor_pricing
-- 处理: 去重、标准化、计算有效日期范围

INSERT INTO dwd.competitor_pricing_daily (
    competitor_brand, sku_name, sku_name_normalized,
    price, promotion_info, captured_date,
    prev_price, price_change_pct,
    etl_batch_id, created_at
)
WITH ranked AS (
    SELECT
        competitor_brand,
        sku_name,
        -- 标准化 SKU 名称: 去除空格、统一大小写
        LOWER(TRIM(sku_name))                          AS sku_name_normalized,
        price,
        promotion_info,
        captured_date,
        -- 同一 SKU 同一天可能有多次采集，取最新
        ROW_NUMBER() OVER (
            PARTITION BY competitor_brand, LOWER(TRIM(sku_name)), captured_date
            ORDER BY captured_date DESC
        ) AS rn
    FROM ods.external_competitor_pricing
    WHERE captured_date = '{{ execution_date }}'
),
with_prev AS (
    SELECT
        *,
        LAG(price) OVER (
            PARTITION BY competitor_brand, sku_name_normalized
            ORDER BY captured_date
        ) AS prev_price
    FROM ranked
    WHERE rn = 1
)
SELECT
    competitor_brand,
    sku_name,
    sku_name_normalized,
    price,
    promotion_info,
    captured_date,
    prev_price,
    CASE WHEN prev_price IS NOT NULL AND prev_price > 0
         THEN ROUND((price - prev_price) / prev_price * 100, 2)
         ELSE NULL END AS price_change_pct,
    '{{ batch_id }}'   AS etl_batch_id,
    NOW()              AS created_at
FROM with_prev
ON CONFLICT (competitor_brand, sku_name_normalized, captured_date) DO UPDATE SET
    price           = EXCLUDED.price,
    promotion_info  = EXCLUDED.promotion_info,
    prev_price      = EXCLUDED.prev_price,
    price_change_pct = EXCLUDED.price_change_pct,
    updated_at      = NOW()
