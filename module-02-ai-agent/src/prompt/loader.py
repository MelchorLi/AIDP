"""
Prompt 模板加载器

从 YAML 文件加载 System/Human Prompt，使用 Jinja2 渲染变量。
支持版本化管理 (每个模板有 version hash)。
"""

from pathlib import Path
from typing import Any, Tuple

import yaml
from jinja2 import Template


class PromptLoader:
    """
    Prompt 模板加载器

    模板目录: module-02-ai-agent/src/prompt/templates/
    文件命名: {scenario}.yaml

    用法:
        loader = PromptLoader()
        system, human = loader.load("competitor_monitor", brands=["星巴克"], region="hangzhou")
    """

    def __init__(self, templates_dir: str = ""):
        if not templates_dir:
            templates_dir = str(Path(__file__).parent / "templates")
        self.templates_dir = Path(templates_dir)
        self._cache: dict[str, dict] = {}

    def load(self, scenario: str, **variables) -> Tuple[str, str]:
        """
        加载并渲染 Prompt 模板

        Args:
            scenario: 场景名 (对应 YAML 文件名不含 .yaml)
            **variables: 模板变量

        Returns:
            (system_prompt, human_prompt) 元组
        """
        template = self._load_yaml(scenario)
        version = template.get("version", "unknown")

        system = self._render(template.get("system", ""), variables)
        human = self._render(template.get("human", ""), variables)

        return system, human

    def get_output_schema(self, scenario: str) -> str:
        """获取模板定义的输出 Schema 名称"""
        template = self._load_yaml(scenario)
        return template.get("output_schema", "")

    def get_version(self, scenario: str) -> str:
        """获取模板版本"""
        template = self._load_yaml(scenario)
        return template.get("version", "0.0.0")

    def _load_yaml(self, scenario: str) -> dict:
        """加载 YAML 模板文件 (带缓存)"""
        if scenario in self._cache:
            return self._cache[scenario]

        filepath = self.templates_dir / f"{scenario}.yaml"
        if not filepath.exists():
            raise FileNotFoundError(f"Prompt 模板不存在: {filepath}")

        with open(filepath, "r", encoding="utf-8") as f:
            template = yaml.safe_load(f)

        self._cache[scenario] = template
        return template

    def _render(self, template_str: str, variables: dict[str, Any]) -> str:
        """Jinja2 渲染模板"""
        if not template_str:
            return ""
        tpl = Template(template_str)
        return tpl.render(**variables)

    def clear_cache(self):
        """清除模板缓存 (用于热更新)"""
        self._cache.clear()
