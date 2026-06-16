# 模块1: 数据链路 Docker 镜像
# 构建: docker build -t ai-platform-pipeline:latest -f module-01-data-pipeline/Dockerfile .
FROM python:3.10-slim

WORKDIR /app

# 安装系统依赖 (psycopg2 / asyncpg 编译需要)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖
COPY common/ /app/common/
RUN pip install --no-cache-dir /app/common/

COPY module-01-data-pipeline/requirements.txt /app/module-01/requirements.txt
RUN pip install --no-cache-dir -r /app/module-01/requirements.txt

# 复制源代码
COPY module-01-data-pipeline/src/ /app/module-01/src/

# 使用非 root 用户运行
RUN useradd -m -u 1000 pipeline && chown -R pipeline:pipeline /app
USER pipeline

EXPOSE 8000

CMD ["uvicorn", "module-01.src.serving.main:app", "--host", "0.0.0.0", "--port", "8000"]
