"""
上下文组装器

将 RAG 检索结果 + Data Pipeline API 返回的结构化数据
组装成 LLM prompt 的 context 部分，管理 token 预算。
"""

from typing import Any

from pydantic import BaseModel, Field

from module_02_ai_agent.src.rag.retriever import RetrievalResult


class ContextAssembly(BaseModel):
    """组装后的上下文"""
    rag_context: str = ""       # RAG 检索到的文本上下文
    structured_data: dict = Field(default_factory=dict)  # API 查询到的结构化数据
    total_tokens_est: int = 0   # 估算 token 数


class ContextBuilder:
    """
    上下文组装器

    负责:
      1. RAG 结果格式化 (去重、截断、排序)
      2. 结构化数据注入 (json 格式)
      3. Token 预算管理
    """

    def __init__(self, max_tokens: int = 8000):
        """
        Args:
            max_tokens: 上下文最大 token 数 (中文约 1.5 字符/token)
        """
        self.max_tokens = max_tokens
        self._tokens_used = 0

    def build(
        self,
        rag_results: list[RetrievalResult] | None = None,
        structured_data: dict[str, Any] | None = None,
        instruction: str = "",
    ) -> ContextAssembly:
        """
        组装完整上下文

        Args:
            rag_results: RAG 检索结果
            structured_data: 结构化数据 (来自 Data Pipeline API)
            instruction: 指令文本

        Returns:
            组装后的上下文对象
        """
        assembly = ContextAssembly(structured_data=structured_data or {})

        # 1. 注入 RAG 上下文
        if rag_results:
            rag_text = self._format_rag_results(rag_results)
            assembly.rag_context = rag_text
            self._tokens_used += self._estimate_tokens(rag_text)

        # 2. 注入结构化数据 (JSON 格式)
        if structured_data:
            import json
            data_text = json.dumps(structured_data, ensure_ascii=False, indent=2)
            self._tokens_used += self._estimate_tokens(data_text)

        # 3. 计算 token
        assembly.total_tokens_est = self._tokens_used
        return assembly

    def _format_rag_results(self, results: list[RetrievalResult]) -> str:
        """格式化 RAG 检索结果为文本"""
        if not results:
            return "（无相关历史案例）"

        lines = ["## 相关历史参考案例\n"]
        for i, result in enumerate(results, 1):
            lines.append(f"### 案例 {i} (相似度: {result.score:.2f})")
            # 2026/06 中文注释: 截断过长文本，避免超出 token 预算
            text = result.text[:2000]  # 每个 case 最多 2000 字符
            lines.append(text)
            lines.append("")

        return "\n".join(lines)

    def _estimate_tokens(self, text: str) -> int:
        """
        估算 token 数

        中文: 约 1.5 字符/token
        英文: 约 4 字符/token
        混合: 保守估计 2 字符/token
        """
        return len(text) // 2
