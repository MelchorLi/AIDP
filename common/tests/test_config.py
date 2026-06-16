"""
common.config 单元测试
"""

import os

import pytest
from pydantic import ValidationError

from common.config import Settings, get_settings


class TestSettings:
    """配置加载测试"""

    def test_default_values(self):
        """验证默认值 —— 不依赖 .env 文件"""
        settings = Settings()
        assert settings.postgres_host == "localhost"
        assert settings.postgres_port == 5432
        assert settings.postgres_db == "ai_platform"
        assert settings.environment == "dev"
        assert settings.log_level == "INFO"

    def test_postgres_dsn(self):
        """验证 PostgreSQL 连接字符串生成"""
        settings = Settings(postgres_password="test123")
        dsn = settings.postgres_dsn
        assert "postgresql+asyncpg://" in dsn
        assert "admin:test123@localhost:5432/ai_platform" in dsn

    def test_environment_override(self, monkeypatch):
        """验证环境变量可覆盖默认值"""
        monkeypatch.setenv("POSTGRES_HOST", "pg.example.com")
        monkeypatch.setenv("POSTGRES_PORT", "5433")
        monkeypatch.setenv("ENVIRONMENT", "staging")
        settings = Settings()
        assert settings.postgres_host == "pg.example.com"
        assert settings.postgres_port == 5433
        assert settings.environment == "staging"

    def test_invalid_environment(self):
        """验证非法环境值抛出 ValidationError"""
        with pytest.raises(ValidationError):
            Settings(environment="invalid")

    def test_invalid_log_level(self):
        """验证非法日志级别抛出 ValidationError"""
        with pytest.raises(ValidationError):
            Settings(log_level="TRACE")

    def test_get_settings_singleton(self):
        """验证 get_settings() 单例缓存"""
        s1 = get_settings()
        s2 = get_settings()
        assert s1 is s2
