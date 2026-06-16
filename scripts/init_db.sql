-- 数据库初始化脚本
-- 在 PostgreSQL 首次启动时自动执行 (docker-entrypoint-initdb.d)
-- 创建数据仓库分层 Schema

-- ODS 层 (操作数据存储 - 原始数据)
CREATE SCHEMA IF NOT EXISTS ods;
COMMENT ON SCHEMA ods IS '操作数据存储层 - 原始接入数据';

-- DWD 层 (数据仓库明细 - 清洗标准化)
CREATE SCHEMA IF NOT EXISTS dwd;
COMMENT ON SCHEMA dwd IS '数据仓库明细层 - 清洗标准化后的数据';

-- DWS 层 (数据仓库服务 - 轻度汇总)
CREATE SCHEMA IF NOT EXISTS dws;
COMMENT ON SCHEMA dws IS '数据仓库服务层 - 轻度汇总数据';

-- ADS 层 (应用数据服务 - 面向应用)
CREATE SCHEMA IF NOT EXISTS ads;
COMMENT ON SCHEMA ads IS '应用数据服务层 - 面向具体应用场景';

-- 数据质量日志表 (ODS 层)
CREATE TABLE IF NOT EXISTS ods.data_quality_failure_log (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    batch_id        UUID NOT NULL,
    table_name      VARCHAR(200) NOT NULL,
    check_name      VARCHAR(200) NOT NULL,
    check_type      VARCHAR(100) NOT NULL,
    severity        VARCHAR(10) NOT NULL CHECK (severity IN ('error', 'warn')),
    failed_count    INTEGER NOT NULL DEFAULT 0,
    detail          JSONB,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_dq_log_table ON ods.data_quality_failure_log(table_name, created_at);
CREATE INDEX IF NOT EXISTS idx_dq_log_batch ON ods.data_quality_failure_log(batch_id);

-- 数据目录元数据表
CREATE TABLE IF NOT EXISTS ods.data_catalog_metadata (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    table_name      VARCHAR(200) NOT NULL UNIQUE,
    schema_name     VARCHAR(100) NOT NULL,
    description     TEXT,
    columns_meta    JSONB NOT NULL DEFAULT '[]',
    lineage_up      TEXT[] DEFAULT '{}',
    lineage_down    TEXT[] DEFAULT '{}',
    quality_rules   JSONB DEFAULT '[]',
    last_updated    TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMENT ON TABLE ods.data_catalog_metadata IS '数据目录元数据 - 自描述的数据资产目录';
