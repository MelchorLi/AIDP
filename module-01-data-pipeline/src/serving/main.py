"""
模块1: 数据链路 FastAPI 入口

提供数据查询服务, 端口 8000。
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from common.errors import PlatformError
from common.logger import get_trace_id, logger, set_trace_id, setup_logger
from common.utils.db_connectors import close_all_connections, init_all_connections
from common.utils.metrics import api_requests_total, api_request_duration_seconds
from module_01_data_pipeline.src.serving.catalog_api import router as catalog_router
from module_01_data_pipeline.src.serving.competitor_api import router as competitor_router
from module_01_data_pipeline.src.serving.health_api import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理"""
    setup_logger(level="INFO")
    logger.info("模块1 (数据链路) 启动中...")
    await init_all_connections()
    logger.info("模块1 (数据链路) 启动完成")
    yield
    logger.info("模块1 (数据链路) 关闭中...")
    await close_all_connections()
    logger.info("模块1 (数据链路) 已关闭")


app = FastAPI(
    title="AI Native Data Platform - 数据链路模块",
    description="数据查询服务 API (ODS/DWD/DWS/ADS)",
    version="1.0.0",
    lifespan=lifespan,
)

# 跨域配置
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 中间件: trace_id 注入 ──

@app.middleware("http")
async def trace_id_middleware(request: Request, call_next):
    trace_id = request.headers.get("X-Trace-Id", "")
    trace_id = set_trace_id(trace_id)
    response = await call_next(request)
    response.headers["X-Trace-Id"] = trace_id
    return response


# ── 中间件: 指标记录 ──

@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    import time
    start = time.time()
    response = await call_next(request)
    duration = time.time() - start
    # 简化 endpoint 名称避免高基数
    endpoint = request.url.path.split("/")[3] if len(request.url.path.split("/")) > 3 else "root"
    api_requests_total.labels(
        method=request.method,
        endpoint=endpoint,
        status_code=str(response.status_code),
    ).inc()
    api_request_duration_seconds.labels(
        method=request.method, endpoint=endpoint
    ).observe(duration)
    return response


# ── 全局异常处理 ──

@app.exception_handler(PlatformError)
async def platform_error_handler(request: Request, exc: PlatformError):
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": str(exc),
            "code": exc.code,
            "details": exc.details,
            "trace_id": get_trace_id(),
        },
    )


@app.exception_handler(Exception)
async def general_error_handler(request: Request, exc: Exception):
    logger.exception(f"未捕获异常: {exc}")
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "message": "内部服务错误",
            "trace_id": get_trace_id(),
        },
    )


# ── 健康检查 ──

@app.get("/health", tags=["system"])
async def health_check():
    return {"status": "healthy", "module": "data-pipeline", "trace_id": get_trace_id()}


# ── 注册路由 ──

app.include_router(catalog_router, prefix="/api/v1/catalog", tags=["数据目录"])
app.include_router(competitor_router, prefix="/api/v1/competitor", tags=["竞品数据"])
app.include_router(health_router, prefix="/api/v1/health", tags=["健康度数据"])
