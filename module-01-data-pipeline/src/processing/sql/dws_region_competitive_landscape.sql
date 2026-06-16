
-- DWS 层: 区域竞争态势
-- 来源: dwd.competitor_store_snapshot + dwd.traffic_enriched + dwd.store_daily_summary
-- 计算每个区域的竞争密度、市场份额估计、竞品活跃度

INSERT INTO dws.region_competitive_landscape (
    region_code, snapshot_date,
    our_store_count, competitor_store_count,
    competitor_density_per_sqkm,  -- 每平方公里竞品数
    our_market_share_est,          -- 市场份额估计
    competitor_activity_score,     -- 竞品活跃度 (开店 - 闭店)
    avg_competitor_distance_km,    -- 平均竞品距离
    etl_batch_id, created_at
)
WITH our_stores AS (
    SELECT
        s.store_id,
        s.region_code,
        s.longitude,
        s.latitude,
        SUM(sd.sales_amount) AS total_sales
    FROM ods.enterprise_store s
    LEFT JOIN dwd.store_daily_summary sd
        ON s.store_id = sd.store_id
        AND sd.date >= CURRENT_DATE - INTERVAL '30 days'
    WHERE s.status = 'open'
    GROUP BY s.store_id, s.region_code, s.longitude, s.latitude
),
competitor_stores AS (
    SELECT
        competitor_id, competitor_name, brand,
        longitude, latitude, status
    FROM dwd.competitor_store_snapshot
    WHERE snapshot_date = CURRENT_DATE
      AND status = 'open'
),
region_area AS (
    -- 区域面积估算 (基于门店坐标的凸包面积, 生产环境用真实地理数据)
    SELECT
        region_code,
        -- 简化: 用经纬度跨度估算面积 (km²)
        (MAX(longitude) - MIN(longitude)) * 111.32
        * COS(RADIANS(AVG(latitude)))
        * (MAX(latitude) - MIN(latitude)) * 110.574
        AS area_sqkm
    FROM our_stores
    GROUP BY region_code
),
competitor_activity AS (
    SELECT
        cs.region_code,
        COUNT(DISTINCT CASE WHEN change_type = 'OPEN' THEN cc.competitor_id END) AS openings,
        COUNT(DISTINCT CASE WHEN change_type = 'CLOSE' THEN cc.competitor_id END) AS closures
    FROM dwd.competitor_store_change cc
    JOIN ods.enterprise_store cs
        ON earth_distance(
            ll_to_earth(cs.latitude, cs.longitude),
            ll_to_earth(cc.new_latitude, cc.new_longitude)
        ) < 5000  -- 5km 范围内
    WHERE cc.change_date >= CURRENT_DATE - INTERVAL '30 days'
    GROUP BY cs.region_code
)
SELECT
    r.region_code,
    CURRENT_DATE AS snapshot_date,
    COUNT(DISTINCT os.store_id) AS our_store_count,
    COUNT(DISTINCT comp.competitor_id) AS competitor_store_count,
    CASE WHEN ra.area_sqkm > 0
         THEN ROUND(COUNT(DISTINCT comp.competitor_id)::numeric / ra.area_sqkm, 4)
         ELSE 0 END AS competitor_density_per_sqkm,
    -- 市场份额估计: 我们的销售额 / (我们 + 假设竞品平均坪效 * 竞品数量)
    CASE WHEN SUM(os.total_sales) > 0
         THEN ROUND(
             SUM(os.total_sales) / (
                 SUM(os.total_sales)
                 + COUNT(DISTINCT comp.competitor_id) * 500000  -- 假设每家竞品月销售额 50 万
             ) * 100, 2)
         ELSE 100 END AS our_market_share_est,
    COALESCE(ca.openings, 0) - COALESCE(ca.closures, 0) AS competitor_activity_score,
    -- 平均竞品距离
    ROUND(AVG(
        earth_distance(
            ll_to_earth(os.latitude, os.longitude),
            ll_to_earth(comp.latitude, comp.longitude)
        )
    ) / 1000, 2) AS avg_competitor_distance_km,
    '{{ batch_id }}' AS etl_batch_id,
    NOW() AS created_at
FROM our_stores os
CROSS JOIN LATERAL (
    SELECT comp.*
    FROM competitor_stores comp
    WHERE earth_distance(
        ll_to_earth(os.latitude, os.longitude),
        ll_to_earth(comp.latitude, comp.longitude)
    ) < 5000  -- 5km
    ORDER BY earth_distance(
        ll_to_earth(os.latitude, os.longitude),
        ll_to_earth(comp.latitude, comp.longitude)
    )
    LIMIT 10
) comp
JOIN (
    SELECT DISTINCT region_code FROM our_stores
) r ON os.region_code = r.region_code
LEFT JOIN region_area ra ON r.region_code = ra.region_code
LEFT JOIN competitor_activity ca ON r.region_code = ca.region_code
GROUP BY r.region_code, ra.area_sqkm, ca.openings, ca.closures
ON CONFLICT (region_code, snapshot_date) DO UPDATE SET
    our_store_count              = EXCLUDED.our_store_count,
    competitor_store_count       = EXCLUDED.competitor_store_count,
    competitor_density_per_sqkm  = EXCLUDED.competitor_density_per_sqkm,
    our_market_share_est         = EXCLUDED.our_market_share_est,
    competitor_activity_score    = EXCLUDED.competitor_activity_score,
    avg_competitor_distance_km   = EXCLUDED.avg_competitor_distance_km,
    updated_at                   = NOW()
