# 模块1: 智能数据链路

## 概述
负责域外/位置/企业数据的采集、ETL清洗、服务化。采用分层数据仓库架构：ODS → DWD → DWS → ADS。

## 目录结构
```
src/
├── ingestion/      # 数据采集（域外/位置/企业）
├── processing/     # ETL清洗（SQL + PySpark）
├── serving/        # 数据服务API（FastAPI）
└── orchestration/  # Airflow DAG
```

## 本地运行
```bash
pip install -r requirements.txt
uvicorn src.serving.main:app --reload --port 8000
```

## 测试
```bash
pytest tests/ -v --cov=src
```
