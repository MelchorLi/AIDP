
// 知识图谱 Schema 初始化脚本
// 创建约束、索引，确保数据一致性

// ── 节点约束 (唯一性 + 主键) ──

// 品牌
CREATE CONSTRAINT brand_id_unique IF NOT EXISTS
FOR (b:Brand) REQUIRE b.brand_id IS UNIQUE;

// 我方门店
CREATE CONSTRAINT store_id_unique IF NOT EXISTS
FOR (s:Store) REQUIRE s.store_id IS UNIQUE;

// 竞品门店
CREATE CONSTRAINT competitor_store_id_unique IF NOT EXISTS
FOR (cs:CompetitorStore) REQUIRE cs.store_id IS UNIQUE;

// 商圈
CREATE CONSTRAINT district_id_unique IF NOT EXISTS
FOR (d:BusinessDistrict) REQUIRE d.district_id IS UNIQUE;

// 商品
CREATE CONSTRAINT product_id_unique IF NOT EXISTS
FOR (p:Product) REQUIRE p.product_id IS UNIQUE;

// 诊断案例
CREATE CONSTRAINT case_id_unique IF NOT EXISTS
FOR (dc:DiagnosisCase) REQUIRE dc.case_id IS UNIQUE;

// 行业基准
CREATE CONSTRAINT benchmark_id_unique IF NOT EXISTS
FOR (ib:IndustryBenchmark) REQUIRE ib.benchmark_id IS UNIQUE;

// 价格弹性记录
CREATE CONSTRAINT elasticity_id_unique IF NOT EXISTS
FOR (pe:PriceElasticity) REQUIRE pe.record_id IS UNIQUE;

// ── 索引 (查询加速) ──

// 门店位置空间索引 (用于距离查询)
CREATE INDEX store_location IF NOT EXISTS
FOR (s:Store) ON (s.latitude, s.longitude);

CREATE INDEX competitor_store_location IF NOT EXISTS
FOR (cs:CompetitorStore) ON (cs.latitude, cs.longitude);

// 行业/品类索引
CREATE INDEX brand_category IF NOT EXISTS
FOR (b:Brand) ON (b.category);

CREATE INDEX product_category IF NOT EXISTS
FOR (p:Product) ON (p.category);

// 时间索引 (案例查询)
CREATE INDEX case_date IF NOT EXISTS
FOR (dc:DiagnosisCase) ON (dc.confirmed_date);

CREATE INDEX elasticity_region_month IF NOT EXISTS
FOR (pe:PriceElasticity) ON (pe.region_code, pe.period_month);
