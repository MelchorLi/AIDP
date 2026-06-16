"""
Agent 编排引擎

使用 ReAct (Reasoning + Acting) 模式，集成:
  - 工具调用 (Data Tools + KG Tools)
  - RAG 检索
  - Prompt 模板渲染
  - Pydantic 输出校验
  - HITL 检查点
"""

import json
from typing import Any, Optional

from openai import AsyncOpenAI
from pydantic import BaseModel

from common.config import get_settings
from common.errors import AgentInferenceError, AgentOutputValidationError
from common.logger import get_trace_id, logger
from common.utils.metrics import record_ai_inference
from module_02_ai_agent.src.agent.hitl import HITLManager
from module_02_ai_agent.src.prompt.loader import PromptLoader
from module_02_ai_agent.src.rag.context_builder import ContextAssembly, ContextBuilder
from module_02_ai_agent.src.rag.retriever import MultiStageRetriever


class AgentConfig(BaseModel):
    """Agent 配置"""
    scenario: str  # "competitor_monitor" / "health_diagnosis" / "procurement_recommend"
    model: str = "gpt-4o"
    temperature: float = 0.0
    max_iterations: int = 5  # 最大 ReAct 循环次数
    confidence_threshold: float = 0.7  # 低于此阈值触发 HITL
    enable_rag: bool = True
    enable_kg: bool = True
    enable_hitl: bool = True


class AgentOrchestrator:
    """
    AI Agent 编排器

    工作流程:
      1. 接收用户输入 → 加载 Prompt 模板
      2. RAG 检索 → 获取历史案例
      3. 工具调用 → 获取实时数据
      4. KG 查询 → 获取关系知识
      5. LLM 推理 → 生成结构化输出
      6. 输出校验 → Pydantic 验证
      7. HITL 检查 → 低置信度人工审核
    """

    def __init__(self, config: AgentConfig):
        self.config = config
        settings = get_settings()
        self.llm_client = AsyncOpenAI(
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        self.prompt_loader = PromptLoader()
        self.retriever = MultiStageRetriever()
        self.context_builder = ContextBuilder()
        self.hitl = HITLManager() if config.enable_hitl else None

    async def run(self, user_input: dict[str, Any]) -> dict[str, Any]:
        """
        执行 Agent 推理

        Args:
            user_input: 用户输入数据 (根据场景不同而异)

        Returns:
            Agent 结构化输出
        """
        import time
        start_time = time.time()
        trace_id = get_trace_id()

        logger.info(
            f"Agent 推理开始: scenario={self.config.scenario}",
            extra={"extra_scenario": self.config.scenario},
        )

        input_tokens = 0
        output_tokens = 0
        confidence = 0.0

        try:
            # 1. 加载 Prompt 模板
            system_prompt, human_prompt = self.prompt_loader.load(
                self.config.scenario, **user_input
            )

            # 2. RAG 检索 (增强上下文)
            rag_results = []
            if self.config.enable_rag:
                rag_results = await self._retrieve_context(user_input)

            # 3. 组装上下文
            context = self.context_builder.build(
                rag_results=rag_results,
                structured_data=user_input,
                instruction=human_prompt,
            )

            # 4. LLM 推理
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": self._build_user_message(human_prompt, context)},
            ]

            response = await self.llm_client.chat.completions.create(
                model=self.config.model,
                messages=messages,
                temperature=self.config.temperature,
                response_format={"type": "json_object"},
                max_tokens=2000,
            )

            output_text = response.choices[0].message.content or "{}"
            input_tokens = response.usage.prompt_tokens if response.usage else 0
            output_tokens = response.usage.completion_tokens if response.usage else 0

            # 5. 输出解析 + 校验
            output_data = json.loads(output_text)
            validated = self._validate_output(output_data)

            confidence = validated.get("confidence", 0.8)

            # 6. HITL 检查点
            if (
                self.config.enable_hitl
                and self.hitl
                and confidence < self.config.confidence_threshold
            ):
                logger.info(
                    f"HITL 触发: confidence={confidence:.2f} < threshold={self.config.confidence_threshold}"
                )
                validated = await self.hitl.submit_for_review(
                    scenario=self.config.scenario,
                    input_data=user_input,
                    output_data=validated,
                    confidence=confidence,
                )

            elapsed = time.time() - start_time

            # 7. 记录指标
            record_ai_inference(
                scenario=self.config.scenario,
                model=self.config.model,
                duration=elapsed,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                confidence=confidence,
                status="success",
            )

            logger.info(
                f"Agent 推理完成: scenario={self.config.scenario}, elapsed={elapsed:.1f}s",
                extra={"extra_confidence": confidence},
            )

            return validated

        except json.JSONDecodeError as e:
            raise AgentOutputValidationError(
                f"LLM 输出不是合法 JSON: {e}",
                raw_output=output_text if 'output_text' in dir() else "",
            )
        except AgentInferenceError:
            raise
        except Exception as e:
            elapsed = time.time() - start_time
            record_ai_inference(
                scenario=self.config.scenario,
                model=self.config.model,
                duration=elapsed,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                confidence=0.0,
                status="error",
            )
            raise AgentInferenceError(
                f"Agent 推理失败: {e}",
                agent_name=self.config.scenario,
            )

    async def _retrieve_context(self, user_input: dict) -> list:
        """根据场景选择合适的 RAG Collection"""
        scenario_collection_map = {
            "competitor_monitor": "competitor_alerts",
            "health_diagnosis": "health_diagnoses",
            "procurement_recommend": "procurement_knowledge",
        }
        collection = scenario_collection_map.get(
            self.config.scenario, "industry_knowledge"
        )

        # 构建查询文本
        query = json.dumps(user_input, ensure_ascii=False)

        results = await self.retriever.retrieve(
            query=query,
            collection=collection,
            top_k=5,
        )
        return results

    def _build_user_message(self, human_prompt: str, context: ContextAssembly) -> str:
        """组装发送给 LLM 的完整 user message"""
        parts = [human_prompt]

        if context.rag_context:
            parts.append(f"\n\n{context.rag_context}")

        if context.structured_data:
            import json
            data_str = json.dumps(context.structured_data, ensure_ascii=False, indent=2)
            parts.append(f"\n\n## 结构化数据\n```json\n{data_str}\n```")

        return "\n".join(parts)

    def _validate_output(self, output_data: dict) -> dict:
        """校验 LLM 输出格式"""
        # 子类可覆盖以使用场景特定的 Pydantic Model 校验
        return output_data
