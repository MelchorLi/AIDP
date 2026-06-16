"""
Badcase 归档器

自动记录评测失败的 Case，支持:
  - 归档: 将失败 Case 写入 badcase_archive/
  - 查询: 判断是否已有历史 Badcase
  - 分析: 每周批量分析，生成 Prompt 优化建议
"""

import json
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

from common.logger import logger


class BadcaseArchiver:
    """
    Badcase 归档器

    归档结构:
        badcase_archive/
        ├── 2026-01/
        │   ├── case_001_20260115.json
        │   └── case_005_20260120.json
        ├── index.jsonl  (快速索引)
        └── weekly_report_20260120.md (周报)
    """

    def __init__(self, archive_dir: str = "badcase_archive"):
        self.archive_dir = Path(archive_dir)
        self.archive_dir.mkdir(parents=True, exist_ok=True)
        self._index_path = self.archive_dir / "index.jsonl"

    def archive(self, case: dict, eval_result: dict) -> str:
        """
        归档一个 Badcase

        Args:
            case: 原始测试用例
            eval_result: 评测结果

        Returns:
            归档文件路径
        """
        month_dir = self.archive_dir / datetime.now().strftime("%Y-%m")
        month_dir.mkdir(exist_ok=True)

        filename = f"{case['id']}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        filepath = month_dir / filename

        record = {
            "case_id": case["id"],
            "timestamp": datetime.now().isoformat(),
            "input": case.get("input", {}),
            "expected": case.get("expected", {}),
            "actual": eval_result.get("actual_output", {}),
            "metrics": {
                "similarity": eval_result.get("similarity", 0),
                "recall_at_5": eval_result.get("recall_at_5", 0),
                "llm_judge_score": eval_result.get("llm_judge_score", 0),
                "format_valid": eval_result.get("format_valid", False),
                "must_contain_rate": eval_result.get("must_contain_rate", 0),
            },
        }

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(record, f, ensure_ascii=False, indent=2)

        # 更新索引
        with open(self._index_path, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "case_id": case["id"],
                "timestamp": record["timestamp"],
                "filepath": str(filepath),
                "failed_metric": self._get_failed_metric(eval_result),
            }, ensure_ascii=False) + "\n")

        logger.info(f"Badcase 已归档: {case['id']} → {filepath}")
        return str(filepath)

    def was_previous_badcase(self, case_id: str) -> bool:
        """检查是否历史已存在的 Badcase"""
        if not self._index_path.exists():
            return False

        with open(self._index_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line.strip())
                    if record.get("case_id") == case_id:
                        return True
                except json.JSONDecodeError:
                    continue
        return False

    def get_badcase_count(
        self,
        since: Optional[datetime] = None,
    ) -> int:
        """获取 Badcase 数量"""
        if not self._index_path.exists():
            return 0

        if since is None:
            since = datetime.now() - timedelta(days=7)

        count = 0
        with open(self._index_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line.strip())
                    ts = datetime.fromisoformat(record.get("timestamp", ""))
                    if ts >= since:
                        count += 1
                except (json.JSONDecodeError, ValueError):
                    continue
        return count

    def generate_weekly_report(self) -> str:
        """
        生成周报 —— 分析 Badcase 模式，生成 Prompt 优化建议

        Returns:
            Markdown 格式的周报
        """
        since = datetime.now() - timedelta(days=7)
        cases = self._load_cases_since(since)

        if not cases:
            return "# Badcase 周报\n\n本周无新增 Badcase。"

        # 按失败维度分类
        by_dimension = {}
        for case in cases:
            dim = case.get("failed_metric", "unknown")
            by_dimension.setdefault(dim, []).append(case)

        report = [
            f"# Badcase 周报 ({datetime.now().strftime('%Y-%m-%d')})",
            "",
            f"## 概述",
            f"- 本周新增 Badcase: {len(cases)} 条",
            f"- 失败维度分布:",
        ]

        for dim, dim_cases in sorted(by_dimension.items(), key=lambda x: -len(x[1])):
            report.append(f"  - {dim}: {len(dim_cases)} 条")

        report.extend([
            "",
            "## Prompt 优化建议",
            "",
            "以下为基于 Badcase 分析的优化建议 (需人工审核):",
            "",
        ])

        if "similarity" in by_dimension:
            report.append("- **语义相似度低**: 考虑在 Prompt 中增加输出格式约束")
        if "recall_at_5" in by_dimension:
            report.append("- **召回率低**: 检查 RAG 检索策略，考虑调整 embedding 模型或增加关键词检索")
        if "format_compliance" in by_dimension:
            report.append("- **格式不合规**: 强化 Prompt 中的 JSON Schema 约束")
        if "must_contain" in by_dimension:
            report.append("- **关键词缺失**: Prompt 中增加 must_contain 检查")

        report.append("")
        report.append("## Badcase 详情")
        for case in cases[:10]:  # 最多 10 条
            report.append(f"- [{case['case_id']}] {case.get('failed_metric', 'unknown')}")

        return "\n".join(report)

    def _load_cases_since(self, since: datetime) -> list[dict]:
        """加载指定时间后的 Badcase"""
        cases = []
        if not self._index_path.exists():
            return cases

        with open(self._index_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    record = json.loads(line.strip())
                    ts = datetime.fromisoformat(record.get("timestamp", ""))
                    if ts >= since:
                        cases.append(record)
                except (json.JSONDecodeError, ValueError):
                    continue
        return cases

    def _get_failed_metric(self, eval_result: dict) -> str:
        """判断主要失败维度"""
        if not eval_result.get("format_valid", True):
            return "format_compliance"
        if eval_result.get("similarity", 1.0) < 0.85:
            return "similarity"
        if eval_result.get("recall_at_5", 1.0) < 0.95:
            return "recall_at_5"
        if eval_result.get("llm_judge_score", 5.0) < 4.0:
            return "llm_as_judge"
        if eval_result.get("must_contain_rate", 1.0) < 1.0:
            return "must_contain"
        return "unknown"
