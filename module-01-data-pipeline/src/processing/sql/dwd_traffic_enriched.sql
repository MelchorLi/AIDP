
-- DWD 层: 商圈人流增强数据
-- 粒度: (store_id, date)
-- 来源: ods.location_traffic_daily + ods.location_catchment_profile
-- 增加人口统计学上下文

INSERT INTO dwd.traffic_enriched (
    store_id, date,
    visitor_count, pass_through_count, dwell_time_avg,
    resident_population, working_population, avg_income,
    visitor_rate_per_1000,  -- 千人到访率
    etl_batch_id, created_at
)
SELECT
    t.store_id,
    t.date,
    t.visitor_count,
    t.pass_through_count,
    t.dwell_time_avg,
    c.resident_population,
    c.working_population,
    c.avg_income,
    -- 千人到访率: 每千名居民的到访人数
    CASE WHEN c.resident_population > 0
         THEN ROUND(t.visitor_count::numeric / c.resident_population * 1000, 2)
         ELSE NULL END AS visitor_rate_per_1000,
    '{{ batch_id }}' AS etl_batch_id,
    NOW()            AS created_at
FROM ods.location_traffic_daily t
LEFT JOIN ods.location_catchment_profile c
    ON t.store_id = c.store_id
WHERE t.date = '{{ execution_date }}'
ON CONFLICT (store_id, date) DO UPDATE SET
    visitor_count         = EXCLUDED.visitor_count,
    pass_through_count    = EXCLUDED.pass_through_count,
    dwell_time_avg        = EXCLUDED.dwell_time_avg,
    visitor_rate_per_1000 = EXCLUDED.visitor_rate_per_1000,
    updated_at            = NOW()
