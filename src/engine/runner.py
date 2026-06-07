"""预检引擎 - 规则匹配执行器

遍历所有规则，对每条规则在对应数据源中执行条件匹配，
收集命中结果，支持 and/or 逻辑组合。
"""

import logging
import re
from typing import Any

from src.models import CheckItem, Finding

logger = logging.getLogger(__name__)


def _get_progress_tracker():
    """获取进度追踪器（延迟导入避免循环依赖）"""
    from src.cli_output import console
    from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn

    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
    )


class ConditionEvaluator:
    """条件求值器：评估单条条件是否匹配"""

    OPERATORS = {"eq", "gt", "lt", "gte", "lte", "in", "contains", "regex"}

    def evaluate(self, condition: dict, record: dict) -> bool:
        """
        评估单条条件是否匹配记录

        Args:
            condition: 条件字典 {field, operator, value, logic}
            record: 数据记录字典
        Returns:
            True if condition matches
        """
        field = condition.get("field", "")
        operator = condition.get("operator", "eq")
        target_value = condition.get("value")

        # 获取字段值
        field_value = self._get_field_value(record, field)
        if field_value is None:
            return False

        # 执行操作符比较
        try:
            return self._compare(field_value, operator, target_value)
        except (ValueError, TypeError) as e:
            logger.warning(f"条件比较失败 field={field} op={operator}: {e}")
            return False

    def _get_field_value(self, record: dict, field: str) -> Any:
        """
        从记录中获取字段值，支持嵌套字段（如 patient.diagnosis）

        Args:
            record:记录字典
            field: 字段名，支持嵌套用 "." 分隔
        Returns:
            字段值，字段不存在返回 None
        """
        parts = field.split(".")
        value = record

        for part in parts:
            if isinstance(value, dict):
                value = value.get(part)
            else:
                return None

            if value is None:
                return None

        return value

    def _compare(self, field_value: Any, operator: str, target_value: Any) -> bool:
        """
        执行操作符比较

        Args:
            field_value: 字段实际值
            operator: 操作符
            target_value: 目标比较值
        Returns:
            比较结果
        """
        if operator == "eq":
            return str(field_value) == str(target_value)
        elif operator in ("gt", "lt", "gte", "lte"):
            # 处理日期/时间字符串比较
            try:
                # 尝试将两个值都转换为日期时间进行比较
                field_dt = self._parse_datetime(field_value)
                target_dt = self._parse_datetime(target_value)
                if field_dt is not None and target_dt is not None:
                    if operator == "gt":
                        return field_dt > target_dt
                    elif operator == "lt":
                        return field_dt < target_dt
                    elif operator == "gte":
                        return field_dt >= target_dt
                    elif operator == "lte":
                        return field_dt <= target_dt
            except (ValueError, TypeError):
                pass
            # 回退到数值比较
            try:
                field_num = float(field_value)
                target_num = float(target_value)
                if operator == "gt":
                    return field_num > target_num
                elif operator == "lt":
                    return field_num < target_num
                elif operator == "gte":
                    return field_num >= target_num
                elif operator == "lte":
                    return field_num <= target_num
            except (ValueError, TypeError):
                return False
        elif operator == "in":
            if isinstance(target_value, list):
                return field_value in target_value
            return field_value in [target_value]
        elif operator == "contains":
            return str(target_value) in str(field_value)
        elif operator == "regex":
            try:
                return bool(re.search(str(target_value), str(field_value)))
            except re.error:
                logger.warning(f"无效的正则表达式: {target_value}")
                return False
        else:
            logger.warning(f"未知操作符: {operator}")
            return False

    def _parse_datetime(self, value: Any) -> Any:
        """尝试解析日期时间字符串"""
        if value is None:
            return None
        if isinstance(value, (int, float)):
            from datetime import datetime
            return datetime.fromtimestamp(value)
        if not isinstance(value, str):
            return value

        # 尝试多种日期格式
        from datetime import datetime
        formats = [
            "%Y-%m-%dT%H:%M:%S",
            "%Y-%m-%d %H:%M:%S",
            "%Y-%m-%d",
            "%Y/%m/%d %H:%M:%S",
            "%Y/%m/%d",
        ]
        for fmt in formats:
            try:
                return datetime.strptime(value[:19], fmt)
            except ValueError:
                continue
        return value


class RuleRunner:
    """规则执行器：执行单条或多条规则"""

    def __init__(self):
        self.evaluator = ConditionEvaluator()

    def run_rule(self, rule: CheckItem, data_source_records: list[dict]) -> list[Finding]:
        """
        执行单条规则

        Args:
            rule: 检查规则
            data_source_records: 对应数据源的记录列表
        Returns:
            Finding 列表
        """
        findings = []
        matched_items = []

        for record in data_source_records:
            if self._evaluate_conditions(rule.conditions, record, rule.conditions[0].get("logic", "and") if rule.conditions else "and"):
                matched_items.append(record)

        if matched_items:
            finding = self._build_finding(rule, matched_items)
            findings.append(finding)

        return findings

    def _evaluate_conditions(
        self,
        conditions: list[dict],
        record: dict,
        default_logic: str = "and",
    ) -> bool:
        """
        评估多条条件的组合逻辑

        Args:
            conditions: 条件列表
            record: 数据记录
            default_logic: 默认逻辑（and/or）
        Returns:
            组合条件求值结果
        """
        if not conditions:
            return False

        results = []
        for i, cond in enumerate(conditions):
            result = self.evaluator.evaluate(cond, record)
            results.append(result)

        # 按逻辑组合
        logic = default_logic.lower()
        if logic == "or":
            return any(results)
        else:
            return all(results)

    def run_all_rules(
        self,
        session,
        rules: list[CheckItem],
        quiet: bool = False,
    ) -> list[Finding]:
        """
        执行所有规则

        Args:
            session: InspectionSession 实例
            rules: 规则列表
            quiet: 是否禁用进度条（与 CLI --quiet 同步）
        Returns:
            所有 Finding 列表
        """
        all_findings = []
        data_sources = session.get_all_data()

        if quiet:
            # 静默模式：直接执行不显示进度
            for rule in rules:
                data_source_name = self._infer_data_source(rule)

                if data_source_name not in data_sources:
                    logger.debug(f"数据源 {data_source_name} 未加载，跳过规则 {rule.id}")
                    continue

                records = data_sources[data_source_name]
                if not records:
                    logger.debug(f"数据源 {data_source_name} 无数据，跳过规则 {rule.id}")
                    continue

                findings = self.run_rule(rule, records)
                all_findings.extend(findings)

            logger.info(f"规则执行完成: {len(rules)} 条规则, {len(all_findings)} 个发现")
            return all_findings

        # 显示进度条
        try:
            progress = _get_progress_tracker()
            with progress:
                task = progress.add_task("[cyan]执行规则扫描...", total=len(rules))

                for rule in rules:
                    progress.update(task, description=f"[cyan]扫描 {rule.id}...")

                    data_source_name = self._infer_data_source(rule)

                    if data_source_name not in data_sources:
                        logger.debug(f"数据源 {data_source_name} 未加载，跳过规则 {rule.id}")
                        progress.advance(task)
                        continue

                    records = data_sources[data_source_name]
                    if not records:
                        logger.debug(f"数据源 {data_source_name} 无数据，跳过规则 {rule.id}")
                        progress.advance(task)
                        continue

                    findings = self.run_rule(rule, records)
                    all_findings.extend(findings)

                    progress.advance(task)

            logger.info(f"规则执行完成: {len(rules)} 条规则, {len(all_findings)} 个发现")

        except Exception as e:
            # 进度条失败时回退到静默模式
            logger.error(f"规则执行进度条异常，回退到静默模式: {e}")
            return self.run_all_rules(session, rules, quiet=True)

        return all_findings

    def run_by_category(
        self,
        session,
        rules: list[CheckItem],
        category: str,
    ) -> list[Finding]:
        """
        按分类执行规则

        Args:
            session: InspectionSession 实例
            rules: 规则列表
            category: 规则分类
        Returns:
            该分类的 Finding 列表
        """
        filtered_rules = [r for r in rules if r.category == category]
        return self.run_all_rules(session, filtered_rules)

    def _infer_data_source(self, rule: CheckItem) -> str:
        """
        从规则描述或分类中推断数据源类型

        Args:
            rule: 检查规则
        Returns:
            数据源名称
        """
        # 检查描述中是否包含数据源关键词
        text = f"{rule.name} {rule.description} {rule.category}".lower()

        if "his" in text or "日志" in text or "操作" in text:
            return "HIS"
        elif "drg" in text or "结算" in text or "分组" in text:
            return "DRG"
        elif "病案" in text or "首页" in text or "诊断" in text:
            return "病案"
        elif "不良事件" in text or "上报" in text:
            return "不良事件"

        # 默认返回 HIS（最常见数据源）
        return "HIS"

    def _build_finding(
        self,
        rule: CheckItem,
        matched_items: list[dict],
    ) -> Finding:
        """
        构建检查结果对象

        Args:
            rule: 命中的规则
            matched_items: 匹配的记录列表
        Returns:
            Finding 对象
        """
        # 提取科室信息
        departments = set()
        for item in matched_items:
            dept = item.get("department") or item.get("科室")
            if dept:
                departments.add(dept)

        # 提取时间范围
        time_range = ""
        timestamps = []
        for item in matched_items:
            ts = (
                item.get("timestamp")
                or item.get("时间")
                or item.get("settlement_date")
                or item.get("occurrence_time")
            )
            if ts:
                timestamps.append(str(ts))

        if timestamps:
            time_range = f"{min(timestamps)} ~ {max(timestamps)}"

        # 构建证据摘要
        evidence = {
            "matched_count": len(matched_items),
            "sample_records": matched_items[:5],  # 最多5条样例
        }

        # 添加关键字段到证据
        if matched_items:
            first = matched_items[0]
            for key in ["patient_id", "患者id", "金额", "amount", "operation_type", "操作类型"]:
                if key in first:
                    evidence["sample_key"] = key
                    evidence["sample_value"] = first[key]
                    break

        return Finding(
            rule_id=rule.id,
            severity=rule.severity,
            message=f"{rule.name}: 发现 {len(matched_items)} 条违规记录 | {rule.description}",
            evidence=evidence,
            department=", ".join(sorted(departments)) if departments else "",
            time_range=time_range,
            matched_items=matched_items,
        )