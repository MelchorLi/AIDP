"""
模块1: 数据仓库执行器单元测试
"""

from datetime import date

import pytest

from module_01_data_pipeline.src.processing.dwd_executor import (
    LayerExecutor,
    SQLTransformTask,
    create_default_executor,
)


class TestSQLTransformTask:
    """SQL 转换任务模型"""

    def test_create_task(self):
        task = SQLTransformTask(
            name="dwd_test",
            sql_file="dwd_test.sql",
            depends_on=["ods_task_1"],
            table_name="dwd.test_table",
        )
        assert task.name == "dwd_test"
        assert task.depends_on == ["ods_task_1"]


class TestLayerExecutor:
    """分层执行器"""

    def test_topological_sort_simple(self):
        """测试拓扑排序 —— 简单 DAG"""
        executor = LayerExecutor()
        executor.register_task(SQLTransformTask(name="a", sql_file="a.sql"))
        executor.register_task(SQLTransformTask(name="b", sql_file="b.sql", depends_on=["a"]))
        executor.register_task(SQLTransformTask(name="c", sql_file="c.sql", depends_on=["a"]))

        order = executor._get_execution_order()
        names = [t.name for t in order]
        assert names[0] == "a"  # a 无依赖，最先执行
        assert "b" in names
        assert "c" in names

    def test_topological_sort_complex(self):
        """测试拓扑排序 —— 复杂 DAG"""
        executor = LayerExecutor()
        executor.register_task(SQLTransformTask(name="ods", sql_file="ods.sql"))
        executor.register_task(SQLTransformTask(name="dwd_a", sql_file="dwd_a.sql", depends_on=["ods"]))
        executor.register_task(SQLTransformTask(name="dwd_b", sql_file="dwd_b.sql", depends_on=["ods"]))
        executor.register_task(SQLTransformTask(name="dws", sql_file="dws.sql", depends_on=["dwd_a", "dwd_b"]))
        executor.register_task(SQLTransformTask(name="ads", sql_file="ads.sql", depends_on=["dws"]))

        order = executor._get_execution_order()
        names = [t.name for t in order]
        assert names.index("ods") < names.index("dwd_a")
        assert names.index("ods") < names.index("dwd_b")
        assert names.index("dwd_a") < names.index("dws")
        assert names.index("dwd_b") < names.index("dws")
        assert names.index("dws") < names.index("ads")

    def test_cycle_detection(self):
        """测试循环依赖检测"""
        executor = LayerExecutor()
        executor.register_task(SQLTransformTask(name="a", sql_file="a.sql", depends_on=["b"]))
        executor.register_task(SQLTransformTask(name="b", sql_file="b.sql", depends_on=["a"]))

        with pytest.raises(ValueError, match="循环依赖"):
            executor._get_execution_order()

    def test_run_layer_dry(self):
        """测试 dry_run 模式"""
        executor = LayerExecutor()
        executor.register_task(SQLTransformTask(
            name="dwd_test", sql_file="dwd_store_daily_summary.sql",
            table_name="dwd.store_daily_summary",
        ))

        import asyncio
        results = asyncio.run(
            executor.run_layer("dwd", date.today(), dry_run=True)
        )
        assert len(results) >= 0


class TestDefaultExecutor:
    """预配置执行器"""

    def test_all_tasks_registered(self):
        executor = create_default_executor()
        assert len(executor._tasks) == 11  # 5 DWD + 4 DWS + 2 ADS

    def test_no_cycles(self):
        executor = create_default_executor()
        # 如果存在循环依赖会抛出 ValueError
        order = executor._get_execution_order()
        assert len(order) == 11

    def test_dwd_before_dws(self):
        executor = create_default_executor()
        order = executor._get_execution_order()
        names = [t.name for t in order]
        dwd_indices = [i for i, n in enumerate(names) if n.startswith("dwd_")]
        dws_indices = [i for i, n in enumerate(names) if n.startswith("dws_")]
        ads_indices = [i for i, n in enumerate(names) if n.startswith("ads_")]

        assert max(dwd_indices) < min(dws_indices)
        assert max(dws_indices) < min(ads_indices)
