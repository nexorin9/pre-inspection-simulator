"""核心数据模型定义"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class CheckItem:
    """规则项：一条可执行的检查规则"""
    id: str
    name: str
    category: str
    severity: int  # 1-3: 1=提示, 2=警告, 3=严重
    description: str
    conditions: list[dict] = field(default_factory=list)


@dataclass
class Finding:
    """检查结果：规则命中后产生的发现"""
    rule_id: str
    severity: int
    message: str
    evidence: dict = field(default_factory=dict)
    department: str = ""
    time_range: str = ""
    matched_items: list[dict] = field(default_factory=list)


@dataclass
class ReportSummary:
    """报告摘要：聚合统计信息"""
    total_findings: int = 0
    by_severity: dict = field(default_factory=dict)  # {severity: count}
    by_category: dict = field(default_factory=dict)  # {category: count}
    by_department: dict = field(default_factory=dict)  # {department: count}

    def to_dict(self) -> dict:
        return {
            "total_findings": self.total_findings,
            "by_severity": self.by_severity,
            "by_category": self.by_category,
            "by_department": self.by_department,
        }


@dataclass
class PreInspectionReport:
    """完整预检报告：包含元数据、发现列表和摘要"""
    metadata: dict
    run_id: str
    findings: list[Finding] = field(default_factory=list)
    summary: dict = field(default_factory=dict)
    departments: list[str] = field(default_factory=list)
    timestamp: str = ""

    def to_dict(self) -> dict:
        return {
            "metadata": self.metadata,
            "run_id": self.run_id,
            "findings": [
                {
                    "rule_id": f.rule_id,
                    "severity": f.severity,
                    "message": f.message,
                    "evidence": f.evidence,
                    "department": f.department,
                    "time_range": f.time_range,
                    "matched_items": f.matched_items,
                }
                for f in self.findings
            ],
            "summary": self.summary,
            "departments": self.departments,
            "timestamp": self.timestamp,
        }
