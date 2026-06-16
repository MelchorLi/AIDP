"""
模块2: AI Agent FastAPI 入口

提供 AI 推理 API, 端口 8001。
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from common.errors import PlatformError
from common.logger import get_trace_id, logger, set_trace_id, setup_logger
from common.utils.metrics import api_requests_total, api_request_duration_seconds
from module_02_ai_agent.src.api.competitor import router as competitor_router
from module_02_ai_agent.src.api.health import router as health_router
from module_02_ai_agent.src.api.procurement import router as procurement_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logger(level="INFO")
    logger.info("模块2 (AI Agent) 启动中...")
    yield
    logger.info("模块2 (AI Agent) 关闭中...")


app = FastAPI(
    title="AI Native Data Platform - AI Agent 模块",
    description="AI 推理服务 API (竞品监控/健康诊断/采购推荐)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def trace_id_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id", "")
    trace_id = set_trace_id(trace_id)
    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    return response


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    import time
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    endpoint = request.url.path.split("/")[3] if len(request.url.path.split("/")) > 3 else "root"
    api_requests_total.labels(method=request.method, endpoint=endpoint, status_code=str(response.status_code)).inc()
    api_request_duration_seconds.labels(method=request.method, endpoint=endpoint).observe(duration)
    return response


@app.exception_handler(PlatformError)
async def platform_error_handler(request: Request, exc: PlatformError):
    return JSONResponse(status_code=500, content={
        "success": False, "message": str(exc), "code": exc.code,
        "details": exc.details, "trace_id": get_trace_id(),
    })


@app.get("/health", tags=["system"])
async def health_check():
    return {"status": "healthy", "module": "ai-agent", "trace_id": get_trace_id()}


# 注册路由
app.include_router(competitor_router, prefix="/api/v1/agent/competitor", tags=["竞品监控"])
app.include_router(health_router, prefix="/api/v1/agent/health", tags=["健康诊断"])
app.include_router(procurement_router, prefix="/api/v1/agent/procurement", tags=["采购推荐"])
