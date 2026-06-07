"""不良事件 JSON 适配器

读取不良事件上报 JSON 文件，解析字段（事件类型/发生时间/上报时间/科室/患者ID/严重程度），
检测超时上报和漏报，支持 detect_delay 和 detect_duplicate 检测。
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class AdverseEventAdapter:
    """不良事件数据适配器：加载并解析不良事件上报数据"""

    # 统一字段名
    UNIFIED_FIELDS = [
        "event_id",
        "event_type",
        "occurrence_time",
        "report_time",
        "department",
        "patient_id",
        "severity",
        "root_cause",
        "status",
    ]

    def __init__(self):
        self.records: list[dict] = []
        self.data_source = "不良事件"

    def get_data_source(self) -> str:
        """返回数据源名称"""
        return self.data_source

    def load(self, file_path: str) -> list[dict]:
        """加载不良事件 JSON 文件"""
        path = Path(file_path)
        if not path.exists():
            logger.warning(f"不良事件文件不存在: {file_path}")
            return []

        try:
            return self._parse_json(path)
        except Exception as e:
            logger.error(f"解析不良事件文件失败 {file_path}: {e}")
            return []

    def _parse_json(self, path: Path) -> list[dict]:
        """解析 JSON 格式不良事件数据"""
        records = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                # 尝试常见包装结构
                items = data.get(
                    "records",
                    data.get("data", data.get("events", data.get("items", [data])))
                )
            else:
                items = [data]

            for item in items:
                record = self._normalize_record(item)
                if record:
                    records.append(record)
        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析错误: {e}")
        except Exception as e:
            logger.error(f"JSON 处理错误: {e}")
        return records

    def _normalize_record(self, raw: dict) -> dict | None:
        """将原始记录转换为统一格式"""
        try:
            event_id = self._extract_field(raw, [
                "event_id", "事件ID", "编号", "id", "eventid",
                "不良事件ID", "上报编号"
            ])
            event_type = self._extract_field(raw, [
                "event_type", "事件类型", "类型", "type", "eventType",
                "不良事件类型", "类别"
            ])
            occurrence_time = self._extract_field(raw, [
                "occurrence_time", "发生时间", "事件发生时间", "occur_time",
                "发生日期", "occurred_at", "occurrenceTime", "time"
            ])
            report_time = self._extract_field(raw, [
                "report_time", "上报时间", "报告时间", "submit_time",
                "上报日期", "reported_at", "reportTime", "submitTime"
            ])
            department = self._extract_field(raw, [
                "department", "科室", "病区", "dept", "dept_name",
                "科室名称", "section", "上报科室", "发生科室"
            ])
            patient_id = self._extract_field(raw, [
                "patient_id", "患者ID", "患者编号", "patientid", "pid",
                "门诊号", "住院号", "medical_record_no"
            ])
            severity = self._extract_field(raw, [
                "severity", "严重程度", "程度", "level", "severity_level",
                "伤害级别", "severityLevel"
            ])
            root_cause = self._extract_field(raw, [
                "root_cause", "根本原因", "原因", "cause", "rootCause",
                "原因分析", "根本原因分析"
            ])
            status = self._extract_field(raw, [
                "status", "状态", "处理状态", "处理结果", "report_status",
                "事件状态"
            ])

            # 解析时间
            occurrence_time = self._parse_datetime(occurrence_time)
            report_time = self._parse_datetime(report_time)

            record = {
                "event_id": event_id or "",
                "event_type": event_type or "",
                "occurrence_time": occurrence_time,
                "report_time": report_time,
                "department": department or "",
                "patient_id": patient_id or "",
                "severity": severity or "",
                "root_cause": root_cause or "",
                "status": status or "",
            }

            # 添加额外字段
            for key, value in raw.items():
                if key not in record and value is not None:
                    record[key] = value

            return record
        except Exception as e:
            logger.warning(f"不良事件记录标准化失败: {e}")
            return None

    def _extract_field(self, raw: dict, candidates: list[str]) -> Any:
        """尝试从多个候选字段名中提取值"""
        for key in candidates:
            if key in raw:
                value = raw[key]
                if value is not None and str(value).strip():
                    return str(value).strip()
        return None

    def _parse_datetime(self, date_str: str | None) -> str:
        """解析日期时间字符串为 ISO 格式"""
        if not date_str:
            return ""
        try:
            if isinstance(date_str, (int, float)):
                # Unix 时间戳
                dt = datetime.fromtimestamp(date_str)
                return dt.isoformat()
            for fmt in [
                "%Y-%m-%d %H:%M:%S",
                "%Y/%m/%d %H:%M:%S",
                "%Y-%m-%d",
                "%Y/%m/%d",
                "%Y%m%d %H:%M:%S",
                "%Y%m%d",
            ]:
                try:
                    dt = datetime.strptime(str(date_str)[:19], fmt)
                    return dt.isoformat()
                except ValueError:
                    continue
            return str(date_str)
        except Exception:
            return str(date_str)

    def detect_delay(self, records: list[dict], max_hours: int = 24) -> list[dict]:
        """检测超时上报事件（默认24小时）"""
        delays = []
        for record in records:
            occurrence_time_str = record.get("occurrence_time", "")
            report_time_str = record.get("report_time", "")
            event_id = record.get("event_id", "")
            event_type = record.get("event_type", "")
            department = record.get("department", "")
            patient_id = record.get("patient_id", "")

            if not occurrence_time_str or not report_time_str:
                continue

            try:
                occur_dt = datetime.fromisoformat(occurrence_time_str[:19])
                report_dt = datetime.fromisoformat(report_time_str[:19])
                diff_hours = (report_dt - occur_dt).total_seconds() / 3600

                if diff_hours > max_hours:
                    delays.append({
                        "type": "DELAY_REPORT",
                        "event_id": event_id,
                        "event_type": event_type,
                        "department": department,
                        "patient_id": patient_id,
                        "occurrence_time": occurrence_time_str,
                        "report_time": report_time_str,
                        "delay_hours": round(diff_hours, 1),
                        "max_allowed_hours": max_hours,
                        "message": f"不良事件超时上报（延迟{diff_hours:.1f}小时，超过{max_hours}小时限制）",
                        "record": record,
                    })
            except ValueError:
                continue

        return delays

    def detect_duplicate(self, records: list[dict]) -> list[dict]:
        """检测重复上报（同一患者同类事件）"""
        duplicates = []
        # 按 (patient_id, event_type) 分组
        seen: dict[tuple, list[dict]] = {}

        for record in records:
            patient_id = record.get("patient_id", "")
            event_type = record.get("event_type", "")

            if not patient_id or not event_type:
                continue

            key = (patient_id, event_type)
            if key not in seen:
                seen[key] = []
            seen[key].append(record)

        # 找出重复项
        for (patient_id, event_type), recs in seen.items():
            if len(recs) > 1:
                # 按发生时间排序
                sorted_recs = sorted(
                    recs,
                    key=lambda r: r.get("occurrence_time", "") or ""
                )
                for i, rec in enumerate(sorted_recs):
                    if i == 0:
                        continue
                    duplicates.append({
                        "type": "DUPLICATE_REPORT",
                        "event_id": rec.get("event_id", ""),
                        "event_type": event_type,
                        "department": rec.get("department", ""),
                        "patient_id": patient_id,
                        "occurrence_time": rec.get("occurrence_time", ""),
                        "report_time": rec.get("report_time", ""),
                        "original_event_id": sorted_recs[0].get("event_id", ""),
                        "message": f"同一患者（{patient_id}）同类事件（{event_type}）重复上报",
                        "record": rec,
                    })

        return duplicates

    def get_event_type_stats(self, records: list[dict]) -> dict:
        """按类型统计不良事件"""
        if not records:
            return {
                "total": 0,
                "event_types": [],
                "departments": [],
                "type_distribution": {},
                "severity_distribution": {},
            }

        event_types_set = set()
        departments_set = set()
        type_distribution: dict[str, int] = {}
        severity_distribution: dict[str, int] = {}

        for record in records:
            event_type = record.get("event_type")
            if event_type:
                event_types_set.add(event_type)
                type_distribution[event_type] = type_distribution.get(event_type, 0) + 1

            dept = record.get("department")
            if dept:
                departments_set.add(dept)

            severity = record.get("severity")
            if severity:
                severity_distribution[severity] = severity_distribution.get(severity, 0) + 1

        return {
            "total": len(records),
            "event_types": sorted(list(event_types_set)),
            "departments": sorted(list(departments_set)),
            "type_distribution": dict(sorted(
                type_distribution.items(), key=lambda x: x[1], reverse=True
            )),
            "severity_distribution": severity_distribution,
        }


def load_adverse_event_data(file_path: str) -> list[dict]:
    """便捷函数：加载不良事件 JSON 文件"""
    adapter = AdverseEventAdapter()
    return adapter.load(file_path)