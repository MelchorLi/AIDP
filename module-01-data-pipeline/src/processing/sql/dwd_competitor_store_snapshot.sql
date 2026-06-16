
-- DWD 层: 竞品门店快照 + 变化检测
-- 来源: ods.location_competitor_poi
-- 输出: dwd.competitor_store_snapshot + dwd.competitor_store_change

-- 1. 快照: 当前竞品门店状态
INSERT INTO dwd.competitor_store_snapshot (
    competitor_id, competitor_name, brand,
    longitude, latitude, status,
    opened_date, closed_date, snapshot_date,
    etl_batch_id, created_at
)
SELECT
    competitor_id,
    competitor_name,
    brand,
    longitude,
    latitude,
    CASE
        WHEN closed_date IS NOT NULL AND closed_date <= CURRENT_DATE THEN 'closed'
        ELSE 'open'
    END AS status,
    opened_date,
    closed_date,
    CURRENT_DATE   AS snapshot_date,
    '{{ batch_id }}' AS etl_batch_id,
    NOW()
FROM ods.location_competitor_poi
ON CONFLICT (competitor_id, snapshot_date) DO UPDATE SET
    status       = EXCLUDED.status,
    closed_date  = EXCLUDED.closed_date,
    updated_at   = NOW();

-- 2. 变化检测: 对比前后两天快照，识别门店开/关/迁址
INSERT INTO dwd.competitor_store_change (
    competitor_id, competitor_name, brand,
    change_type, change_date,
    old_longitude, old_latitude,
    new_longitude, new_latitude,
    etl_batch_id, created_at
)
WITH today AS (
    SELECT * FROM dwd.competitor_store_snapshot
    WHERE snapshot_date = CURRENT_DATE
),
yesterday AS (
    SELECT * FROM dwd.competitor_store_snapshot
    WHERE snapshot_date = CURRENT_DATE - INTERVAL '1 day'
)
-- 新开: 今天有，昨天没有
SELECT
    t.competitor_id, t.competitor_name, t.brand,
    'OPEN'           AS change_type,
    CURRENT_DATE     AS change_date,
    NULL, NULL, t.longitude, t.latitude,
    '{{ batch_id }}' AS etl_batch_id,
    NOW()
FROM today t
LEFT JOIN yesterday y ON t.competitor_id = y.competitor_id
WHERE y.competitor_id IS NULL

UNION ALL

-- 闭店: 昨天有，今天没有 (或今天状态为 closed)
SELECT
    y.competitor_id, y.competitor_name, y.brand,
    'CLOSE'          AS change_type,
    CURRENT_DATE     AS change_date,
    y.longitude, y.latitude, NULL, NULL,
    '{{ batch_id }}' AS etl_batch_id,
    NOW()
FROM yesterday y
LEFT JOIN today t ON y.competitor_id = t.competitor_id
WHERE t.competitor_id IS NULL
   OR (t.status = 'closed' AND y.status = 'open')

UNION ALL

-- 迁址: 坐标变化超过 100 米
SELECT
    t.competitor_id, t.competitor_name, t.brand,
    'RELOCATE'       AS change_type,
    CURRENT_DATE     AS change_date,
    y.longitude, y.latitude,
    t.longitude, t.latitude,
    '{{ batch_id }}' AS etl_batch_id,
    NOW()
FROM today t
JOIN yesterday y ON t.competitor_id = y.competitor_id
WHERE earth_distance(
    ll_to_earth(t.latitude, t.longitude),
    ll_to_earth(y.latitude, y.longitude)
) > 100  -- 100 米
