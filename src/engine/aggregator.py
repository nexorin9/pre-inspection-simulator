"""预检引擎 - 结果聚合器

对原始 Finding 列表进行聚合分析，生成报告摘要
（按科室/严重度/分类统计、高频规则排序、风险热点科室识别）。
"""

import logging
import uuid
from collections import defaultdict
from datetime import datetime

from src.models import Finding, PreInspectionReport, ReportSummary

logger = logging.getLogger(__name__)


class FindingAggregator:
    """检查结果聚合器"""

    def __init__(self, findings: list[Finding]):
        """
        初始化聚合器

        Args:
            findings: Finding 列表
        """
        self.findings = findings
        self._summary: ReportSummary | None = None

    def aggregate(self) -> ReportSummary:
        """
        执行聚合分析，生成报告摘要

        Returns:
            ReportSummary 对象
        """
        if self._summary is None:
            self._summary = ReportSummary(
                total_findings=len(self.findings),
                by_severity=self.by_severity(),
                by_category=self.by_category(),
                by_department=self.by_department(),
            )
        return self._summary

    def by_severity(self) -> dict[int, int]:
        """
        按严重度统计发现数量

        Returns:
            {severity: count} 字典，severity 为 1/2/3
        """
        result: dict[int, int] = {1: 0, 2: 0, 3: 0}
        for finding in self.findings:
            severity = finding.severity
            if severity in result:
                result[severity] += 1
            else:
                result[severity] = 1
        return result

    def by_category(self) -> dict[str, int]:
        """
        按规则分类统计发现数量

        Returns:
            {category: count} 字典
        """
        result: dict[str, int] = defaultdict(int)
        for finding in self.findings:
            # 从 evidence 中获取 category（如果存在）
            category = finding.evidence.get("category", "未分类")
            result[category] += 1
        return dict(result)

    def by_department(self) -> dict[str, int]:
        """
        按科室统计发现数量

        Returns:
            {department: count} 字典
        """
        result: dict[str, int] = defaultdict(int)
        for finding in self.findings:
            if finding.department:
                # 可能有多科室，用逗号分隔
                depts = [d.strip() for d in finding.department.split(",")]
                for dept in depts:
                    if dept:
                        result[dept] += 1
        return dict(result)

    def top_rules(self, n: int = 10) -> list[dict]:
        """
        返回发现数量最多的规则

        Args:
            n: 返回前 n 条规则
        Returns:
            [{rule_id, count, severity, category}] 列表
        """
        rule_counts: dict[str, dict] = defaultdict(lambda: {"count": 0, "severity": 0, "category": "未分类"})

        for finding in self.findings:
            rule_id = finding.rule_id
            rule_counts[rule_id]["count"] += 1
            # 保留最高严重度
            if finding.severity > rule_counts[rule_id]["severity"]:
                rule_counts[rule_id]["severity"] = finding.severity
            # 获取 category（如果 evidence 中有）
            if "category" in finding.evidence:
                rule_counts[rule_id]["category"] = finding.evidence["category"]

        # 排序并返回前 n 条
        sorted_rules = sorted(
            rule_counts.items(),
            key=lambda x: (x[1]["count"], x[1]["severity"]),
            reverse=True,
        )
        return [
            {
                "rule_id": rule_id,
                "count": info["count"],
                "severity": info["severity"],
                "category": info["category"],
            }
            for rule_id, info in sorted_rules[:n]
        ]

    def high_risk_departments(self, threshold: int = 5) -> list[dict]:
        """
        返回风险超过阈值的科室

        Args:
            threshold: 风险阈值（发现数量）
        Returns:
            [{department, count, severity_sum}] 列表，按风险程度降序
        """
        dept_stats: dict[str, dict] = defaultdict(lambda: {"count": 0, "severity_sum": 0})

        for finding in self.findings:
            if finding.department:
                depts = [d.strip() for d in finding.department.split(",")]
                for dept in depts:
                    if dept:
                        dept_stats[dept]["count"] += 1
                        dept_stats[dept]["severity_sum"] += finding.severity

        #过滤超过阈值的科室并排序
        high_risk = [
            {"department": dept, "count": info["count"], "severity_sum": info["severity_sum"]}
            for dept, info in dept_stats.items()
            if info["count"] >= threshold
        ]
        return sorted(high_risk, key=lambda x: (x["severity_sum"], x["count"]), reverse=True)

    def to_report(self, session) -> PreInspectionReport:
        """
        构建完整的预检报告对象

        Args:
            session: InspectionSession 实例，用于获取元数据
        Returns:
            PreInspectionReport 对象
        """
        summary = self.aggregate()
        summary_dict = summary.to_dict()

        #补充 top_rules 和 high_risk_departments 到 summary
        summary_dict["top_rules"] = self.top_rules(10)
        summary_dict["high_risk_departments"] = self.high_risk_departments(3)

        # 获取涉及的科室列表
        all_departments = set()
        for finding in self.findings:
            if finding.department:
                depts = [d.strip() for d in finding.department.split(",")]
                all_departments.update(depts)

        # 从 session 获取元数据
        session_summary = session.summary if hasattr(session, "summary") else {}
        metadata = {
            "data_sources": session_summary.get("data_sources", {}),
            "total_records": session_summary.get("total_records", 0),
            "total_rules": session_summary.get("total_rules", 0),
            "loaded_sources": session_summary.get("loaded_sources", []),
        }

        # 生成运行 ID
        run_id = f"PRE-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:8].upper()}"

        return PreInspectionReport(
            metadata=metadata,
            run_id=run_id,
            findings=self.findings,
            summary=summary_dict,
            departments=sorted(list(all_departments)),
            timestamp=datetime.now().isoformat(),
        )