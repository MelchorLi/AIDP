"""
模块3: 知识图谱 FastAPI 入口

提供 KG 查询 API, 端口 8002。
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from common.errors import PlatformError
from common.logger import get_trace_id, logger, set_trace_id, setup_logger
from common.utils.db_connectors import close_all_connections, init_all_connections
from module_03_knowledge_graph.src.api.kg_api import router as kg_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logger(level="INFO")
    logger.info("模块3 (知识图谱) 启动中...")
    await init_all_connections()
    logger.info("模块3 (知识图谱) 启动完成")
    yield
    logger.info("模块3 (知识图谱) 关闭中...")
    await close_all_connections()
    logger.info("模块3 (知识图谱) 已关闭")


app = FastAPI(
    title="AI Native Data Platform - 知识图谱模块",
    description="知识图谱查询 API",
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


@app.exception_handler(PlatformError)
async def platform_error_handler(request: Request, exc: PlatformError):
    return JSONResponse(status_code=500, content={
        "success": False, "message": str(exc), "code": exc.code,
        "details": exc.details, "trace_id": get_trace_id(),
    })


@app.get("/health", tags=["system"])
async def health_check():
    return {"status": "healthy", "module": "knowledge-graph", "trace_id": get_trace_id()}


app.include_router(kg_router, prefix="/api/v1/graph", tags=["知识图谱"])
