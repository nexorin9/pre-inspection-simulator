"""JSON 报告导出器

将 PreInspectionReport 对象序列化为 JSON 文件
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from src.models import PreInspectionReport

logger = logging.getLogger(__name__)


class JSONExporter:
    """JSON 报告导出器"""

    def __init__(self):
        """初始化 JSON 导出器"""
        pass

    def export(self, report: PreInspectionReport, output_path: str | Path, pretty_print: bool = True) -> bool:
        """
        导出报告为 JSON 文件

        Args:
            report: PreInspectionReport 报告对象
            output_path: 输出 JSON 文件路径
            pretty_print: 是否格式化输出（缩进对齐），默认 True
        Returns:
            成功返回 True，失败返回 False
        """
        try:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            # 将报告转换为字典
            report_dict = self._serialize_report(report)

            # 写入 JSON 文件
            with open(output_path, "w", encoding="utf-8") as f:
                if pretty_print:
                    json.dump(report_dict, f, ensure_ascii=False, indent=2, default=self._json_serializer)
                else:
                    json.dump(report_dict, f, ensure_ascii=False, default=self._json_serializer)

            logger.info(f"JSON 报告已导出: {output_path}")
            return True

        except Exception as e:
            logger.error(f"导出 JSON 报告失败: {e}")
            return False

    def _serialize_report(self, report: PreInspectionReport) -> dict:
        """
        将 PreInspectionReport 序列化为字典

        Args:
            report: PreInspectionReport 报告对象
        Returns:
            可序列化的字典
        """
        return {
            "metadata": report.metadata,
            "run_id": report.run_id,
            "findings": [
                self._serialize_finding(f) for f in report.findings
            ],
            "summary": report.summary,
            "departments": report.departments,
            "timestamp": report.timestamp,
        }

    def _serialize_finding(self, finding) -> dict:
        """
        将 Finding 对象序列化为字典

        Args:
            finding: Finding 对象
        Returns:
            可序列化的字典
        """
        return {
            "rule_id": finding.rule_id,
            "severity": finding.severity,
            "message": finding.message,
            "evidence": finding.evidence,
            "department": finding.department,
            "time_range": finding.time_range,
            "matched_items": finding.matched_items,
        }

    def _json_serializer(self, obj: Any) -> Any:
        """
        JSON 序列化回调函数，处理 datetime 等特殊类型

        Args:
            obj: 待序列化的对象
        Returns:
            可序列化的值
        """
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError(f"无法序列化类型 {type(obj).__name__}")

    @staticmethod
    def load_json_report(input_path: str | Path) -> dict:
        """
        从 JSON 文件加载报告字典

        Args:
            input_path: 输入 JSON 文件路径
        Returns:
            报告字典
        Raises:
            FileNotFoundError: 文件不存在
            json.JSONDecodeError: JSON 解析失败
        """
        input_path = Path(input_path)
        if not input_path.exists():
            raise FileNotFoundError(f"文件不存在: {input_path}")

        with open(input_path, "r", encoding="utf-8") as f:
            return json.load(f)