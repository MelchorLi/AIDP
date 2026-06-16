"""
数据库连接池管理

为 PostgreSQL、Neo4j、Milvus 提供统一的异步连接池。
所有连接参数从全局配置读取，连接池大小根据环境自动调整。
"""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from common.config import get_settings

# ── PostgreSQL 异步连接池 ──

_postgres_engine = None
_postgres_sessionmaker = None


def _get_postgres_engine():
    """懒加载 PostgreSQL 引擎（避免导入时连接数据库）"""
    global _postgres_engine, _postgres_sessionmaker
    if _postgres_engine is None:
        settings = get_settings()
        # dev 环境使用 NullPool 避免连接池在热重载时的问题
        poolclass = NullPool if settings.environment == "dev" else None
        _postgres_engine = create_async_engine(
            settings.postgres_dsn,
            echo=False,
            pool_size=10,
            max_overflow=20,
            poolclass=poolclass,
            pool_pre_ping=True,  # 连接前检测有效性
        )
        _postgres_sessionmaker = async_sessionmaker(
            _postgres_engine,
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _postgres_engine, _postgres_sessionmaker


async def get_postgres_session() -> AsyncGenerator[AsyncSession, None]:
    """获取 PostgreSQL 异步会话 (用于 FastAPI 依赖注入)"""
    _, sessionmaker = _get_postgres_engine()
    async with sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def get_postgres_session_ctx() -> AsyncGenerator[AsyncSession, None]:
    """获取 PostgreSQL 异步会话 (用于非 FastAPI 上下文)"""
    _, sessionmaker = _get_postgres_engine()
    async with sessionmaker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def close_postgres():
    """关闭 PostgreSQL 连接池 (用于应用 shutdown)"""
    global _postgres_engine, _postgres_sessionmaker
    if _postgres_engine:
        await _postgres_engine.dispose()
        _postgres_engine = None
        _postgres_sessionmaker = None


# ── Neo4j 连接管理 ──
# Neo4j 官方 Python 驱动自带连接池，不需要额外封装

_neo4j_driver = None


def get_neo4j_driver():
    """获取 Neo4j 驱动实例（懒加载）"""
    global _neo4j_driver
    if _neo4j_driver is None:
        from neo4j import AsyncGraphDatabase

        settings = get_settings()
        _neo4j_driver = AsyncGraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            max_connection_lifetime=3600,
            max_connection_pool_size=50,
        )
    return _neo4j_driver


async def close_neo4j():
    """关闭 Neo4j 驱动"""
    global _neo4j_driver
    if _neo4j_driver:
        await _neo4j_driver.close()
        _neo4j_driver = None


# ── Redis 连接管理 ──

import redis.asyncio as aioredis

_redis_client = None


def get_redis_client() -> aioredis.Redis:
    """获取 Redis 异步客户端（懒加载）"""
    global _redis_client
    if _redis_client is None:
        settings = get_settings()
        _redis_client = aioredis.Redis(
            host=settings.redis_host,
            port=settings.redis_port,
            db=settings.redis_db,
            decode_responses=True,
        )
    return _redis_client


async def close_redis():
    """关闭 Redis 连接"""
    global _redis_client
    if _redis_client:
        await _redis_client.close()
        _redis_client = None


# ── 应用生命周期管理 ──

async def init_all_connections():
    """初始化所有数据库连接（在 FastAPI startup 事件中调用）"""
    # 触发懒加载，提前建立连接
    _get_postgres_engine()
    get_neo4j_driver()
    get_redis_client()


async def close_all_connections():
    """关闭所有数据库连接（在 FastAPI shutdown 事件中调用）"""
    await close_postgres()
    await close_neo4j()
    await close_redis()
