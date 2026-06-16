# 模块2: AI Agent Docker 镜像
FROM python:3.10-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    && rm -rf /var/lib/apt/lists/*

COPY common/ /app/common/
RUN pip install --no-cache-dir /app/common/

COPY module-02-ai-agent/requirements.txt /app/module-02/requirements.txt
RUN pip install --no-cache-dir -r /app/module-02/requirements.txt

COPY module-02-ai-agent/src/ /app/module-02/src/

RUN useradd -m -u 1000 agent && chown -R agent:agent /app
USER agent

EXPOSE 8001

CMD ["uvicorn", "module-02.src.api.main:app", "--host", "0.0.0.0", "--port", "8001"]
