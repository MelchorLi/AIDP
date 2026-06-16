# 模块3: 知识图谱 Docker 镜像
FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY common/ /app/common/
RUN pip install --no-cache-dir /app/common/

COPY module-03-knowledge-graph/requirements.txt /app/module-03/requirements.txt
RUN pip install --no-cache-dir -r /app/module-03/requirements.txt

COPY module-03-knowledge-graph/src/ /app/module-03/src/

RUN useradd -m -u 1000 graph && chown -R graph:graph /app
USER graph

EXPOSE 8002

CMD ["uvicorn", "module-03.src.api.main:app", "--host", "0.0.0.0", "--port", "8002"]
