"""
AI 评测引擎

加载黄金数据集，运行测试用例，计算评测指标，生成评测报告。
这是 CI/CD 阶段2-3 的核心组件。
"""

import json
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from common.config import get_settings
from common.logger import logger
from module_02_ai_agent.src.eval.metrics import (
    compute_format_compliance,
    compute_llm_as_judge_score,
    compute_must_contain,
    compute_recall_at_k,
    compute_semantic_similarity,
)
from module_02_ai_agent.src.eval.badcase_archive import BadcaseArchiver


class EvalReport(BaseModel):
    """评测报告"""
    evaluation_id: str
    timestamp: str
    mode: str  # smoke / full
    total_cases: int
    executed_cases: int
    passed_cases: int
    failed_cases: int
    duration_seconds: float
    metrics: dict  # 汇总指标
    per_case_results: list[dict]
    badcase_count: int
    new_badcase_count: int


class EvalRunner:
    """
    评测执行器

    用法:
        runner = EvalRunner()
        report = await runner.run_full(dataset_dir="tests/golden_dataset")
        report = await runner.run_smoke(dataset_dir="tests/golden_dataset", max_cases=20)
    """

    def __init__(self):
        self.settings = get_settings()
        self.badcase_archiver = BadcaseArchiver()
        # Agent 将在 Phase 3 实现后注入
        self._agent_orchestrator = None  # 类型: Optional[AgentOrchestrator]

    async def run_full(self, dataset_dir: str) -> EvalReport:
        """全量回归评测"""
        cases = self._load_golden_cases(dataset_dir)
        return await self._run_evaluation(cases, mode="full")

    async def run_smoke(self, dataset_dir: str, max_cases: int = 20) -> EvalReport:
        """冒烟评测 (随机选取 N 个核心 Case)"""
        import random
        random.seed(42)
        cases = self._load_golden_cases(dataset_dir)
        cases = random.sample(cases, min(max_cases, len(cases)))
        return await self._run_evaluation(cases, mode="smoke")

    def _load_golden_cases(self, dataset_dir: str) -> list[dict]:
        """加载黄金数据集 (JSONL 格式)"""
        dataset_path = Path(dataset_dir)
        cases = []
        if not dataset_path.exists():
            logger.warning(f"数据集目录不存在: {dataset_dir}")
            return cases

        for jsonl_file in sorted(dataset_path.glob("*.jsonl")):
            with open(jsonl_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        cases.append(json.loads(line))

        logger.info(f"加载 {len(cases)} 条黄金测试用例")
        return cases

    async def _run_evaluation(
        self, cases: list[dict], mode: str
    ) -> EvalReport:
        """执行评测主流程"""
        start_time = time.time()
        evaluation_id = datetime.now().strftime("%Y%m%d_%H%M%S")

        logger.info(f"开始 {mode} 评测: {len(cases)} 条用例")

        report = EvalReport(
            evaluation_id=evaluation_id,
            timestamp=datetime.now().isoformat(),
            mode=mode,
            total_cases=len(cases),
            executed_cases=0,
            passed_cases=0,
            failed_cases=0,
            duration_seconds=0,
            metrics={
                "semantic_similarity_avg": 0.0,
                "recall_at_5": 0.0,
                "llm_as_judge_avg": 0.0,
                "format_compliance": 0.0,
                "must_contain_rate": 0.0,
            },
            per_case_results=[],
            badcase_count=0,
            new_badcase_count=0,
        )

        total_similarity = 0.0
        total_recall = 0.0
        total_judge = 0.0
        total_format = 0.0
        total_must_contain = 0.0
        metric_count = len(cases)

        for case in cases:
            try:
                case_result = await self._evaluate_case(case)
                report.per_case_results.append(case_result)
                report.executed_cases += 1

                if case_result["passed"]:
                    report.passed_cases += 1
                else:
                    report.failed_cases += 1
                    report.badcase_count += 1
                    # 判断是否新增 Badcase
                    if self._is_new_badcase(case["id"]):
                        report.new_badcase_count += 1
                    # 存档 Badcase
                    self.badcase_archiver.archive(case, case_result)

                total_similarity += case_result.get("similarity", 0)
                total_recall += case_result.get("recall_at_5", 0)
                total_judge += case_result.get("llm_judge_score", 0)
                total_format += 1 if case_result.get("format_valid", False) else 0
                total_must_contain += case_result.get("must_contain_rate", 0)

            except Exception as e:
                logger.error(f"用例执行异常: {case['id']}, {e}")
                report.executed_cases += 1
                report.failed_cases += 1

        # 汇总指标
        if metric_count > 0:
            report.metrics["semantic_similarity_avg"] = round(total_similarity / metric_count, 3)
            report.metrics["recall_at_5"] = round(total_recall / metric_count, 3)
            report.metrics["llm_as_judge_avg"] = round(total_judge / metric_count, 1)
            report.metrics["format_compliance"] = round(total_format / metric_count, 3)
            report.metrics["must_contain_rate"] = round(total_must_contain / metric_count, 3)

        elapsed = time.time() - start_time
        report.duration_seconds = round(elapsed, 2)

        logger.info(
            f"评测完成: {report.passed_cases}/{report.executed_cases} 通过, "
            f"badcase={report.badcase_count}, 耗时={report.duration_seconds}s"
        )

        return report

    async def _evaluate_case(self, case: dict) -> dict:
        """
        评估单个测试用例

        执行步骤:
          1. 调用 Agent 获取实际输出
          2. 语义相似度 vs expected
          3. Recall@5 (RAG 检索命中率)
          4. LLM-as-Judge 评分
          5. 格式合规检查
          6. 关键词检查 (must_contain / forbidden)
        """
        case_id = case["id"]
        input_data = case["input"]
        expected = case["expected"]
        eval_config = case.get("eval_metrics", {})

        # 1. 获取 Agent 实际输出
        # 注: Phase 3 实现 Agent 后，此处调用真实的 Agent
        actual_output = {}  # await self._agent_orchestrator.run(input_data)

        # 2. 语义相似度
        similarity = compute_semantic_similarity(
            json.dumps(actual_output, ensure_ascii=False),
            json.dumps(expected, ensure_ascii=False),
        )
        min_similarity = eval_config.get("min_similarity", 0.85)

        # 3. Recall@5
        recall = compute_recall_at_k(
            retrieved=actual_output.get("evidence", []),
            expected=expected.get("entities", []),
            k=5,
        )

        # 4. LLM-as-Judge
        llm_score = compute_llm_as_judge_score(
            response=actual_output,
            expected=expected,
            input_data=input_data,
        )

        # 5. 格式合规
        format_valid = compute_format_compliance(
            actual_output, case.get("output_schema", "")
        )

        # 6. 关键词检查
        must_contain_rate = compute_must_contain(
            text=json.dumps(actual_output, ensure_ascii=False),
            keywords=eval_config.get("must_contain", []),
            forbidden=eval_config.get("forbidden", []),
        )

        # 综合判断
        passed = (
            similarity >= min_similarity
            and recall >= 0.95
            and llm_score >= 4.0
            and format_valid
            and must_contain_rate >= 1.0
        )

        return {
            "case_id": case_id,
            "passed": passed,
            "similarity": round(similarity, 3),
            "recall_at_5": round(recall, 3),
            "llm_judge_score": round(llm_score, 1),
            "format_valid": format_valid,
            "must_contain_rate": round(must_contain_rate, 3),
            "actual_output": actual_output,
            "expected": expected,
        }

    def _is_new_badcase(self, case_id: str) -> bool:
        """判断是否新增 Badcase (与基线对比)"""
        return not self.badcase_archiver.was_previous_badcase(case_id)

    def compare_with_baseline(self, current: EvalReport, baseline: EvalReport) -> dict:
        """
        与基线对比

        Returns:
            对比结果，包含指标变化和是否通过门禁
        """
        comparison = {
            "semantic_similarity_delta": round(
                current.metrics["semantic_similarity_avg"]
                - baseline.metrics["semantic_similarity_avg"], 3
            ),
            "recall_delta": round(
                current.metrics["recall_at_5"] - baseline.metrics["recall_at_5"], 3
            ),
            "llm_judge_delta": round(
                current.metrics["llm_as_judge_avg"]
                - baseline.metrics["llm_as_judge_avg"], 1
            ),
            "format_compliance_delta": round(
                current.metrics["format_compliance"]
                - baseline.metrics["format_compliance"], 3
            ),
            "badcase_delta": current.new_badcase_count,
            "gate_passed": (
                current.metrics["recall_at_5"] >= 0.95
                and current.metrics["llm_as_judge_avg"] >= 4.0
                and current.metrics["format_compliance"] >= 1.0
            ),
        }
        return comparison

    def save_report(self, report: EvalReport, output_path: str):
        """保存评测报告为 JSON 文件"""
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        with open(output, "w", encoding="utf-8") as f:
            json.dump(report.model_dump(), f, ensure_ascii=False, indent=2)
        logger.info(f"评测报告已保存: {output_path}")
