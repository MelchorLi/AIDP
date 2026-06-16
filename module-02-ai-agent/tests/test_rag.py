"""
模块2: RAG 单元测试
"""

import pytest

from module_02_ai_agent.src.rag.context_builder import ContextBuilder, ContextAssembly
from module_02_ai_agent.src.rag.retriever import MultiStageRetriever, RetrievalResult
from module_02_ai_agent.src.rag.vector_store import VectorDocument


class TestContextBuilder:
    """上下文组装器"""

    def test_empty_context(self):
        builder = ContextBuilder(max_tokens=4000)
        assembly = builder.build()
        assert isinstance(assembly, ContextAssembly)
        assert assembly.rag_context == ""
        assert assembly.total_tokens_est == 0

    def test_with_rag_results(self):
        builder = ContextBuilder(max_tokens=4000)
        rag_results = [
            RetrievalResult(
                doc_id="doc_1",
                text="历史案例: 门店S003在2025年出现类似问题",
                score=0.95,
                source="competitor_alerts",
                metadata={},
            ),
        ]
        assembly = builder.build(rag_results=rag_results)
        assert "历史案例" in assembly.rag_context
        assert assembly.total_tokens_est > 0

    def test_with_structured_data(self):
        builder = ContextBuilder(max_tokens=4000)
        data = {"store_id": "S001", "revenue_30d": 150000}
        assembly = builder.build(structured_data=data)
        assert assembly.structured_data == data

    def test_token_budget(self):
        """测试 token 预算 —— 长文本应被截断"""
        builder = ContextBuilder(max_tokens=100)
        rag_results = [
            RetrievalResult(
                doc_id="doc_long",
                text="这是一个很长的文本" * 500,  # 约 5000 字符
                score=0.95,
                source="test",
                metadata={},
            ),
        ]
        assembly = builder.build(rag_results=rag_results)
        # 每个 case 最多 2000 字符
        assert len(assembly.rag_context) <= 2500


class TestRetriever:
    """多阶段检索器"""

    def test_build_filter_expr_string(self):
        retriever = MultiStageRetriever()
        expr = retriever._build_filter_expr({"source": "benchmark_2026"})
        assert 'source == "benchmark_2026"' in expr

    def test_build_filter_expr_list(self):
        retriever = MultiStageRetriever()
        expr = retriever._build_filter_expr({"brand": ["星巴克", "瑞幸"]})
        assert "brand in" in expr
        assert "星巴克" in expr

    def test_build_filter_expr_empty(self):
        retriever = MultiStageRetriever()
        expr = retriever._build_filter_expr({})
        assert expr == ""
        expr = retriever._build_filter_expr(None)
        assert expr == ""


class TestVectorDocument:
    """向量文档模型"""

    def test_create_document(self):
        doc = VectorDocument(
            doc_id="test_001",
            text="测试文档内容",
            embedding=[0.1, 0.2, 0.3],
            metadata={"source": "test", "year": "2026"},
        )
        assert doc.doc_id == "test_001"
        assert len(doc.embedding) == 3
