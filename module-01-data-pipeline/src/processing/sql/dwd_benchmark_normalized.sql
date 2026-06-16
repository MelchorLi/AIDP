
-- DWD 层: 行业基准标准化
-- 来源: ods.external_industry_benchmark
-- 处理: 单位标准化、时间对齐、去除异常值

INSERT INTO dwd.industry_benchmark (
    industry_code, industry_name,
    metric_name, metric_name_cn,
    metric_value, metric_unit,
    percentile_p25, percentile_p50, percentile_p75,
    report_period, data_source,
    etl_batch_id, created_at
)
SELECT
    industry_code,
    -- 行业名称映射
    CASE industry_code
        WHEN 'RETAIL_001' THEN '综合零售'
        WHEN 'RETAIL_002' THEN '超市/便利店'
        WHEN 'RETAIL_003' THEN '餐饮服务'
        WHEN 'FASHION_001' THEN '服装零售'
        ELSE industry_code
    END AS industry_name,
    metric_name,
    -- 指标中文名映射
    CASE metric_name
        WHEN 'sales_per_sqm'     THEN '坪效'
        WHEN 'sales_per_capita'  THEN '人效'
        WHEN 'gross_margin'      THEN '毛利率'
        WHEN 'inventory_turnover' THEN '库存周转率'
        WHEN 'conversion_rate'   THEN '转化率'
        ELSE metric_name
    END AS metric_name_cn,
    metric_value,
    -- 单位标准化
    CASE
        WHEN metric_name IN ('gross_margin', 'conversion_rate') THEN '%'
        WHEN metric_name IN ('sales_per_sqm', 'sales_per_capita') THEN '元'
        ELSE ''
    END AS metric_unit,
    percentile_p25,
    percentile_p50,
    percentile_p75,
    report_period,
    data_source,
    '{{ batch_id }}' AS etl_batch_id,
    NOW()            AS created_at
FROM ods.external_industry_benchmark
WHERE metric_value > 0  -- 过滤非法值
  AND percentile_p50 BETWEEN percentile_p25 AND percentile_p75  -- 合理性校验
ON CONFLICT (industry_code, metric_name, report_period) DO UPDATE SET
    metric_value    = EXCLUDED.metric_value,
    percentile_p25  = EXCLUDED.percentile_p25,
    percentile_p50  = EXCLUDED.percentile_p50,
    percentile_p75  = EXCLUDED.percentile_p75,
    updated_at      = NOW()
