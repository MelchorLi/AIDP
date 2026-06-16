#!/usr/bin/env python
"""
AI 回归评测执行器

支持两种模式:
  --mode smoke : 从黄金数据集中随机选取 N 个核心 Case，5 分钟内完成
  --mode full  : 运行完整 Golden Dataset，生成详细评测报告

使用方法:
  python scripts/run_regression.py --mode smoke --max-cases 20
  python scripts/run_regression.py --mode full --output eval_reports/report.json
"""

import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path


def parse_args():
    parser = argparse.ArgumentParser(description="AI 回归评测执行器")
    parser.add_argument(
        "--mode",
        choices=["smoke", "full"],
        default="full",
        help="评测模式: smoke(冒烟) / full(全量)",
    )
    parser.add_argument(
        "--max-cases",
        type=int,
        default=20,
        help="冒烟模式下的最大 Case 数 (默认 20)",
    )
    parser.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="冒烟模式超时时间(秒) (默认 300)",
    )
    parser.add_argument(
        "--output",
        type=str,
        default="eval_reports/regression_report.json",
        help="评测报告输出路径",
    )
    parser.add_argument(
        "--dataset-dir",
        type=str,
        default="module-02-ai-agent/tests/golden_dataset",
        help="黄金数据集目录",
    )
    return parser.parse_args()


def load_golden_cases(dataset_dir: str) -> list[dict]:
    """加载黄金数据集 (JSONL 格式)"""
    cases = []
    dataset_path = Path(dataset_dir)
    if not dataset_path.exists():
        print(f"[WARN] 黄金数据集目录不存在: {dataset_dir}")
        return cases

    for jsonl_file in dataset_path.glob("*.jsonl"):
        with open(jsonl_file, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    cases.append(json.loads(line))
    return cases


def run_evaluation(cases: list[dict], mode: str, max_cases: int, timeout: int) -> dict:
    """
    执行评测并返回报告。

    注意: 本脚本为框架代码，实际的 AI 评测逻辑在
    module-02-ai-agent/src/eval/runner.py 中实现。
    Phase 3 实现 AI Agent 后，此脚本将调用 module-02 的评测引擎。
    """
    start_time = time.time()

    # 占位: 实际评测逻辑将在 Phase 3 实现
    report = {
        "evaluation_id": datetime.now().strftime("%Y%m%d_%H%M%S"),
        "mode": mode,
        "timestamp": datetime.now().isoformat(),
        "total_cases": len(cases),
        "executed_cases": 0,
        "duration_seconds": 0,
        "metrics": {
            "recall_at_5": 0.0,
            "llm_score": 0.0,
            "format_compliance": 0.0,
            "badcase_delta": 0,
            "badcase_count": 0,
            "new_badcase_count": 0,
        },
        "per_case_results": [],
        "status": "placeholder",  # 将在 Phase 3 替换为实际评测
    }

    elapsed = time.time() - start_time
    report["duration_seconds"] = round(elapsed, 2)
    return report


def main():
    args = parse_args()

    print(f"[评测] 加载黄金数据集: {args.dataset_dir}")
    cases = load_golden_cases(args.dataset_dir)

    if not cases:
        print("[WARN] 未找到测试用例，生成空报告")
    else:
        print(f"[评测] 加载 {len(cases)} 条测试用例")

    # 冒烟模式: 限制 Case 数量
    if args.mode == "smoke":
        import random
        random.seed(42)
        cases = random.sample(cases, min(args.max_cases, len(cases)))
        print(f"[评测] 冒烟模式: 随机选取 {len(cases)} 条用例")

    print(f"[评测] 开始 {args.mode} 评测...")
    report = run_evaluation(cases, args.mode, args.max_cases, args.timeout)

    # 保存报告
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    print(f"[评测] 报告已保存: {output_path}")
    print(f"[评测] 耗时: {report['duration_seconds']:.1f}s")

    return 0


if __name__ == "__main__":
    sys.exit(main())
