
-- DWD 层: 门店每日经营摘要
-- 粒度: (store_id, date) 每天一行
-- 来源: ods.enterprise_sales_daily + ods.enterprise_store + ods.enterprise_promotion
-- 执行: 每日凌晨 04:00 (依赖 ODS 采集完成)

INSERT INTO dwd.store_daily_summary (
    store_id, date, region_code,
    sales_amount, sales_qty, order_count, avg_basket,
    active_skus, promotion_active, promotion_ids,
    etl_batch_id, created_at
)
SELECT
    s.store_id,
    s.sale_date            AS date,
    st.region_code,
    SUM(s.sales_amount)    AS sales_amount,
    SUM(s.sales_qty)       AS sales_qty,
    COUNT(DISTINCT s.order_id) AS order_count,
    CASE WHEN COUNT(DISTINCT s.order_id) > 0
         THEN SUM(s.sales_amount) / COUNT(DISTINCT s.order_id)
         ELSE 0 END        AS avg_basket,
    COUNT(DISTINCT s.sku_id) AS active_skus,
    CASE WHEN p.promotion_id IS NOT NULL THEN TRUE ELSE FALSE END AS promotion_active,
    ARRAY_AGG(DISTINCT p.promotion_id) FILTER (WHERE p.promotion_id IS NOT NULL) AS promotion_ids,
    '{{ batch_id }}'       AS etl_batch_id,
    NOW()                  AS created_at
FROM ods.enterprise_sales_daily s
JOIN ods.enterprise_store st ON s.store_id = st.store_id
LEFT JOIN ods.enterprise_promotion p
    ON s.store_id = ANY(p.store_ids)
    AND s.sale_date BETWEEN p.start_date AND p.end_date
WHERE s.sale_date = '{{ execution_date }}'
GROUP BY s.store_id, s.sale_date, st.region_code,
         CASE WHEN p.promotion_id IS NOT NULL THEN TRUE ELSE FALSE END
ON CONFLICT (store_id, date) DO UPDATE SET
    sales_amount     = EXCLUDED.sales_amount,
    sales_qty        = EXCLUDED.sales_qty,
    order_count      = EXCLUDED.order_count,
    avg_basket       = EXCLUDED.avg_basket,
    active_skus      = EXCLUDED.active_skus,
    promotion_active = EXCLUDED.promotion_active,
    promotion_ids    = EXCLUDED.promotion_ids,
    updated_at       = NOW()
