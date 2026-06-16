# CLAUDE.md - AI Native Data Platform 项目指导文档

## 🎯 项目概述

你正在协助开发一个 **AI Native 数据平台**，包含三大核心模块：
1. **智能数据链路** (Data Pipeline) - 域外/位置/企业数据的采集、清洗、服务化
2. **AI Agent 系统** - 基于大模型的智能编排、RAG、Human-in-the-Loop
3. **知识图谱** - 多模态知识抽取、本体建模、语义资产

**技术栈总览**：
- 主语言：Python 3.10+ (AI/后端) + SQL (ODPS/Hive) + Cypher (Neo4j)
- 框架：FastAPI, LangChain, PySpark, SQLAlchemy
- 基础设施：Docker, Redis, PostgreSQL, Milvus, Neo4j, Kafka
- 测试：pytest (传统) + 黄金数据集 (AI评测)

---

## 📐 架构原则（必须遵守）

### 1. 模块隔离
- 三个核心模块独立部署，通过 REST API / 消息队列通信
- 每个模块有独立的 `requirements.txt` 和 `Dockerfile`
- 共享代码放在 `common/` 目录，禁止跨模块直接导入

### 2. 分层测试策略
- **确定性逻辑**（ETL、数据清洗、API调用）：使用 pytest + assert
- **AI 逻辑**（LLM输出、RAG检索）：使用黄金数据集 + 语义相似度评测
- **回归门禁**：每次代码变更必须跑全量评测，指标不下降才允许合并

### 3. 配置管理
- 所有环境变量通过 `.env` 管理，使用 Pydantic Settings 校验
- 不同环境 (dev/staging/prod) 配置分离
- 敏感信息（API Key、数据库密码）禁止硬编码

### 4. 可观测性
- 统一日志格式（JSON），包含 `trace_id` 用于链路追踪
- Prometheus metrics 暴露关键指标（QPS、延迟、Token消耗）
- 所有 AI 推理请求记录输入输出（用于 Badcase 分析）

---

## 🏗️ 项目结构规范

```
ai-native-data-platform/
├── common/                    # 共享库 (所有模块依赖)
│   ├── config.py             # 配置管理 (Pydantic Settings)
│   ├── models.py             # 共享数据模型
│   ├── logger.py             # 统一日志
│   └── utils/
│       ├── db_connectors.py  # 数据库连接池
│       └── metrics.py        # Prometheus 埋点
│
├── module-01-data-pipeline/   # 数据链路模块
│   ├── src/
│   │   ├── ingestion/        # 数据采集 (域外/位置/企业)
│   │   ├── processing/       # ETL清洗 (SQL + PySpark)
│   │   ├── serving/          # 数据服务API (FastAPI)
│   │   └── orchestration/    # Airflow DAG
│   └── tests/                # 传统单元测试
│
├── module-02-ai-agent/        # AI Agent 模块
│   ├── src/
│   │   ├── rag/              # 向量检索 + RAG
│   │   ├── agent/            # Agent编排 + Tools + HITL
│   │   ├── prompt/           # Prompt模板管理
│   │   ├── eval/             # ⭐ 评测体系（核心）
│   │   └── api/              # 推理API
│   └── tests/                # AI专项测试
│
├── module-03-knowledge-graph/ # 知识图谱模块
│   ├── src/
│   │   ├── extraction/       # NER + 关系抽取 + 实体对齐
│   │   ├── ontology/         # Schema定义 + 验证
│   │   ├── graph_db/         # Neo4j操作
│   │   ├── semantic_assets/  # 语义资产管理
│   │   └── api/              # 图谱查询API
│   └── tests/
│
├── docker-compose.yml         # 本地开发环境
├── .github/workflows/ci.yml   # CI/CD 流水线
└── scripts/                   # 运维脚本
```

---

## 🔧 开发规范

### Python 代码规范
- 使用 **类型注解** (Type Hints) 标注所有函数
- 使用 **Pydantic** 做数据校验，禁止使用原生 dict 传递复杂对象
- 异步 I/O 使用 `async/await` + `httpx` / `aiohttp`
- 代码格式化：**black** + **isort** + **ruff**

### SQL 规范
- 所有表必须有主键、创建/更新时间戳
- 大数据量处理优先使用 SQL (ODPS)，避免 Python 循环
- 复杂清洗逻辑写在 `.sql` 文件中，用 Jinja2 模板参数化

### 测试规范
- **模块1 & 3**：pytest + 覆盖率要求 > 80%
- **模块2（AI）**：
  - 维护 `golden_dataset/` 下的 JSONL 文件
  - 每次 PR 必须运行 `scripts/run_regression.py`
  - 评测报告作为 PR 评论自动展示

### Git 提交规范
- 格式：`<type>(<scope>): <subject>`
- Type: feat / fix / docs / test / refactor / perf
- Scope: pipeline / agent / graph / common / eval
- 示例：`feat(agent): add human-in-the-loop decision queue`

---

## 🧪 AI 评测体系特殊规范（重要！）

### 黄金数据集 (Golden Dataset) 格式
```json
{
  "id": "test_case_001",
  "input": {
    "query": "找出杭州地区最近一周采购价格异常的商品",
    "context": {"region": "Hangzhou", "time_range": "7d"}
  },
  "expected": {
    "entities": ["商品A", "商品B"],
    "reasoning_steps": ["筛选区域", "计算价格方差", "标记异常"],
    "key_metrics": ["价格标准差", "环比变化率"]
  },
  "eval_metrics": {
    "min_similarity": 0.85,      // 语义相似度阈值
    "must_contain": ["异常", "采购"], // 必须包含的关键词
    "forbidden": ["错误数据"]     // 禁止出现的词
  }
}
```

### 评测通过标准
- **召回率** (RAG检索)：Top-5 命中率 > 95%
- **答案相关性** (LLM-as-Judge)：平均分 > 4.0/5.0
- **格式合规率**：100% 符合 JSON Schema
- **Badcase 率**：相比上一版本，新增 Badcase < 5%

### 自愈闭环
- 所有 Badcase 自动记录到 `badcase_archive/`
- 每周批量分析，生成 Prompt 优化建议
- 优化后的 Prompt 在下一轮回归中验证

---

## 🔄 CI/CD 流水线门禁

```
代码提交 (PR)
    ↓
[阶段1] 单元测试 (模块1 & 3 + common)
    → 失败则阻断
    ↓
[阶段2] AI 冒烟测试 (20个核心Case, < 5分钟)
    → 失败则阻断
    ↓
[阶段3] 全量回归评测 (完整Golden Dataset)
    → 生成评测报告，人工审核
    ↓
[阶段4] 指标校验
    → 准确率不下降 + 延迟不增加 > 5%
    → 通过则允许合并
```

---

## 📦 环境配置模板

### .env.example
```bash
# 数据库
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_DB=ai_platform
POSTGRES_USER=admin
POSTGRES_PASSWORD=change_me

# 向量数据库
MILVUS_HOST=localhost
MILVUS_PORT=19530

# 图数据库
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=change_me

# LLM API
OPENAI_API_KEY=sk-xxx
OPENAI_BASE_URL=https://api.openai.com/v1
AZURE_OPENAI_ENDPOINT=xxx

# 数据源
ODPS_ACCESS_ID=xxx
ODPS_ACCESS_KEY=xxx
ODPS_PROJECT=ai_platform

# 服务配置
SERVICE_PORT=8000
LOG_LEVEL=INFO
ENVIRONMENT=dev  # dev/staging/prod
```

---

## 🚀 开发工作流 (当用户请求开发某功能时)

### 步骤1：理解需求
- 确认功能属于哪个模块（pipeline / agent / graph）
- 识别是确定性逻辑还是 AI 逻辑
- 评估是否需要新增或修改数据模型

### 步骤2：生成代码
- **确定性逻辑**：优先 SQL → 次选 PySpark → 最后 Python
- **AI 逻辑**：LangChain/LlamaIndex + Pydantic 校验输出
- **API 接口**：FastAPI + 自动生成 OpenAPI 文档
- 所有代码必须包含类型注解和 docstring

### 步骤3：生成测试
- 对应模块的 `tests/` 目录下创建测试文件
- 确定性逻辑用 pytest + 固定输入输出
- AI 逻辑：添加 Case 到黄金数据集，而非写 assert

### 步骤4：更新文档
- 如果新增 API，更新 `docs/api_reference.md`
- 如果修改数据模型，更新对应 README
- 复杂逻辑需要在代码中添加注释说明

---

## ⚠️ 常见陷阱提醒

1. **不要在大模型循环中使用同步 HTTP 请求** → 必须用 `async/await`
2. **不要把大量数据加载到 Python 内存** → 用数据库分页/游标
3. **不要在 Prompt 中硬编码业务规则** → 规则写到配置文件或知识库
4. **不要跳过 AI 评测直接合并代码** → 必须跑回归测试
5. **不要在生产环境使用 debug 模式** → FastAPI 设置 `debug=False`

---

## 📝 交互示例

**当用户说**："帮我实现数据采购验收的质检功能"

你的思考流程：
1. 识别：这属于 **模块1 (数据链路)** + **模块2 (AI质检)** 的交叉功能
2. 拆分：
   - 模块1：提供采购数据的 API 接口（SQL 查询）
   - 模块2：LLM 分析数据质量（多模态检测 + 异常识别）
3. 生成：
   - `module-01/src/serving/purchase_api.py` - 数据接口
   - `module-02/src/agent/tools/purchase_quality_tool.py` - 质检工具
   - `module-02/src/prompt/templates/purchase_validation.yaml` - Prompt
   - `module-02/tests/golden_dataset/purchase_cases.jsonl` - 测试用例
4. 提醒用户运行回归测试

---

## 🎯 当前项目里程碑

- [ ] Phase 1: 基础数据链路搭建 (SQL + ODPS)
- [ ] Phase 2: RAG + Agent 核心实现
- [ ] Phase 3: 评测体系建立 (黄金数据集 + 门禁)
- [ ] Phase 4: 知识图谱 + 实体抽取
- [ ] Phase 5: 三模块集成 + 端到端测试

---

> **最后提醒**：这是一个**生产级 AI 原生平台**，代码质量、可观测性、可维护性都是最高优先级。每次生成代码时，请优先考虑"如何让下游开发者容易理解和扩展"，而非"最短路径实现"。🚀


