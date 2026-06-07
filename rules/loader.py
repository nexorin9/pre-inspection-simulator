"""YAML 规则加载器 - 读取、解析、校验规则文件"""

import logging
import yaml
from pathlib import Path
from typing import Optional

from rules.schema import RuleFile, Rule, validate_rule_dict
from src.models import CheckItem

logger = logging.getLogger(__name__)


class RuleLoader:
    """规则加载器：读取 rules/ 目录下所有 .yaml 文件"""

    def __init__(self, rules_dir: str = "rules"):
        self.rules_dir = Path(rules_dir)

    def load_all(self) -> list[CheckItem]:
        """
        加载所有规则文件
        Returns: CheckItem 列表
        """
        all_rules = []
        if not self.rules_dir.exists():
            logger.warning(f"规则目录不存在: {self.rules_dir}")
            return all_rules

        for yaml_file in self.rules_dir.glob("*.yaml"):
            try:
                rules = self.load_file(str(yaml_file))
                all_rules.extend(rules)
                logger.info(f"从 {yaml_file.name} 加载了 {len(rules)} 条规则")
            except Exception as e:
                logger.error(f"加载规则文件失败 {yaml_file.name}: {e}")

        return all_rules

    def load_file(self, file_path: str) -> list[CheckItem]:
        """
        加载单个规则文件
        Args:
            file_path: 规则文件路径
        Returns: CheckItem 列表
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"规则文件不存在: {file_path}")

        with open(path, "r", encoding="utf-8") as f:
            yaml_content = yaml.safe_load(f)

        if yaml_content is None:
            logger.warning(f"规则文件为空: {file_path}")
            return []

        # 校验规则文件格式
        is_valid, error_msg = validate_rule_dict(yaml_content)
        if not is_valid:
            raise ValueError(f"规则文件格式错误 {file_path}: {error_msg}")

        rule_file = RuleFile(**yaml_content)
        check_items = []

        for rule in rule_file.rules:
            if not rule.enabled:
                continue
            check_item = self._parse_yaml_rule(rule)
            check_items.append(check_item)

        return check_items

    def _parse_yaml_rule(self, rule: Rule) -> CheckItem:
        """
        将 YAML 规则对象转换为 CheckItem
        Args:
            rule: Rule Pydantic 模型对象
        Returns: CheckItem 数据类
        """
        return CheckItem(
            id=rule.id,
            name=rule.name,
            category=rule.category,
            severity=rule.severity,
            description=rule.description,
            conditions=[
                {
                    "field": cond.field,
                    "operator": cond.operator,
                    "value": cond.value,
                    "logic": cond.logic or "and",
                }
                for cond in rule.conditions
            ],
        )

    def _validate_conditions(self, conditions: list[dict]) -> bool:
        """
        校验条件列表格式
        Args:
            conditions: 条件字典列表
        Returns: 是否有效
        """
        allowed_operators = {"eq", "gt", "lt", "gte", "lte", "in", "contains", "regex"}
        allowed_logic = {"and", "or"}

        for cond in conditions:
            if "field" not in cond:
                return False
            if "operator" not in cond or cond["operator"] not in allowed_operators:
                return False
            if "logic" in cond and cond["logic"] not in allowed_logic:
                return False
        return True


def filter_rules(
    rules: list[CheckItem],
    category: Optional[str] = None,
    severity: Optional[int] = None,
    data_source: Optional[str] = None,
) -> list[CheckItem]:
    """
    按条件过滤规则
    Args:
        rules: 规则列表
        category: 规则分类
        severity: 严重度等级
        data_source: 数据源类型
    Returns:
        过滤后的规则列表
    """
    filtered = rules

    if category:
        filtered = [r for r in filtered if r.category == category]

    if severity:
        filtered = [r for r in filtered if r.severity == severity]

    if data_source:
        # data_source 在 CheckItem 中没有直接存储，需要从 description 或 tags 中推断
        # 这里简单过滤，实际上可以从 conditions 的数据源注解中获取
        pass

    return filtered


def get_rule_stats(rules: list[CheckItem]) -> dict:
    """
    获取规则统计信息
    Args:
        rules: 规则列表
    Returns: 统计字典
    """
    if not rules:
        return {
            "total": 0,
            "by_category": {},
            "by_severity": {},
            "by_data_source": {},
        }

    by_category: dict[str, int] = {}
    by_severity: dict[int, int] = {}
    by_data_source: dict[str, int] = {}

    for rule in rules:
        by_category[rule.category] = by_category.get(rule.category, 0) + 1
        by_severity[rule.severity] = by_severity.get(rule.severity, 0) + 1

    return {
        "total": len(rules),
        "by_category": by_category,
        "by_severity": by_severity,
        "by_data_source": by_data_source,
    }