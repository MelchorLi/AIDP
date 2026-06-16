# 模块3: 知识图谱

## 概述
多模态知识抽取、本体建模、图数据库操作、语义资产管理。

## 目录结构
```
src/
├── extraction/      # NER + 关系抽取 + 实体对齐
├── ontology/        # Schema定义 + 验证
├── graph_db/        # Neo4j操作
├── semantic_assets/ # 语义资产管理
└── api/             # 图谱查询API
```

## 本地运行
```bash
pip install -r requirements.txt
uvicorn src.api.main:app --reload --port 8002
```

## 测试
```bash
pytest tests/ -v --cov=src
```
