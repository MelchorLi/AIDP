# 模块2: AI Agent 系统

## 概述
基于大模型的智能编排系统，包含 RAG 检索、Agent 工具调用、Human-in-the-Loop 决策、评测体系。

## 目录结构
```
src/
├── rag/           # 向量检索 + RAG
├── agent/         # Agent编排 + Tools + HITL
│   └── tools/     # Agent 工具集
├── prompt/        # Prompt模板管理
│   └── templates/ # YAML Prompt 模板
├── eval/          # 评测体系（核心）
└── api/           # 推理API
```

## 评测体系
AI 输出不通过传统 assert 验证，而是通过黄金数据集 + 语义相似度评测。
```bash
python scripts/run_regression.py --mode full
```

## 本地运行
```bash
pip install -r requirements.txt
uvicorn src.api.main:app --reload --port 8001
```
