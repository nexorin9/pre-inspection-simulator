"""HIS 日志数据适配器

读取 HIS 日志 CSV/JSON 文件，解析字段（操作类型/操作员/科室/时间/患者ID/金额），
转换为统一格式供规则引擎使用。
"""

import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class HISLogAdapter:
    """HIS 日志适配器：加载并解析 HIS 日志数据"""

    # 统一字段名
    UNIFIED_FIELDS = [
        "timestamp",
        "operator",
        "department",
        "operation_type",
        "patient_id",
        "amount",
        "details",
    ]

    def __init__(self):
        self.records: list[dict] = []
        self.data_source = "HIS"

    def get_data_source(self) -> str:
        """返回数据源名称"""
        return self.data_source

    def load(self, file_path: str) -> list[dict]:
        """加载 HIS 日志文件，自动判断格式"""
        path = Path(file_path)
        if not path.exists():
            logger.warning(f"HIS 日志文件不存在: {file_path}")
            return []

        try:
            if path.suffix.lower() == ".csv":
                return self._parse_csv(path)
            elif path.suffix.lower() == ".json":
                return self._parse_json(path)
            else:
                # 尝试自动检测
                with open(path, "r", encoding="utf-8") as f:
                    first_char = f.read(1)
                    f.seek(0)
                    if first_char == "[" or first_char == "{":
                        return self._parse_json(path)
                    else:
                        return self._parse_csv(path)
        except Exception as e:
            logger.error(f"解析 HIS 日志文件失败 {file_path}: {e}")
            return []

    def _parse_csv(self, path: Path) -> list[dict]:
        """解析 CSV 格式 HIS 日志"""
        records = []
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                # 尝试逗号分隔
                try:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                except csv.Error:
                    # 尝试其他分隔符
                    f.seek(0)
                    reader = csv.DictReader(f, delimiter=";")
                    rows = list(reader)

                for row in rows:
                    record = self._normalize_record(row)
                    if record:
                        records.append(record)
        except Exception as e:
            logger.error(f"CSV 解析错误: {e}")
        return records

    def _parse_json(self, path: Path) -> list[dict]:
        """解析 JSON 格式 HIS 日志"""
        records = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                # 尝试常见包装结构
                items = data.get("records", data.get("data", data.get("logs", [data])))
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
            # 字段名映射（常见变体）
            timestamp = self._extract_field(raw, [
                "timestamp", "操作时间", "时间", "datetime", "time",
                "操作日期", "date_time", "created_at"
            ])
            operator = self._extract_field(raw, [
                "operator", "操作员", "操作人", "operator_name", "user",
                "操作员姓名", "staff"
            ])
            department = self._extract_field(raw, [
                "department", "科室", "操作科室", "dept", "dept_name",
                "科室名称", "section"
            ])
            operation_type = self._extract_field(raw, [
                "operation_type", "操作类型", "操作", "type", "action",
                "操作名称", "operation"
            ])
            patient_id = self._extract_field(raw, [
                "patient_id", "患者ID", "患者编号", "patientid", "pid",
                "门诊号", "住院号", "medical_record_no"
            ])
            amount = self._extract_field(raw, [
                "amount", "金额", "总金额", "fee", "total_fee", "charge",
                "费用", "操作金额"
            ])
            details = self._extract_field(raw, [
                "details", "详情", "描述", "description", "remark",
                "备注", "操作详情"
            ])

            # 转换金额为数值
            if amount is not None:
                try:
                    amount = float(str(amount).replace(",", "").replace("¥", ""))
                except (ValueError, TypeError):
                    amount = 0.0

            # 解析时间戳，提取小时用于规则匹配
            hour = None
            if timestamp:
                try:
                    if isinstance(timestamp, str):
                        for fmt in ["%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S",
                                    "%Y-%m-%d", "%Y/%m/%d", "%H:%M:%S"]:
                            try:
                                dt = datetime.strptime(timestamp, fmt)
                                hour = dt.hour
                                timestamp = dt.isoformat()
                                break
                            except ValueError:
                                continue
                    elif isinstance(timestamp, (int, float)):
                        # Unix 时间戳
                        dt = datetime.fromtimestamp(timestamp)
                        hour = dt.hour
                        timestamp = dt.isoformat()
                except Exception:
                    hour = None
                    if timestamp and isinstance(timestamp, str):
                        timestamp = timestamp

            record = {
                "timestamp": timestamp or "",
                "operator": operator or "",
                "department": department or "",
                "operation_type": operation_type or "",
                "patient_id": patient_id or "",
                "amount": amount or 0.0,
                "details": details or "",
                "hour": hour,
            }

            # 添加额外字段（保留原始数据中的其他字段）
            for key, value in raw.items():
                if key not in record and value is not None:
                    record[key] = value

            return record
        except Exception as e:
            logger.warning(f"记录标准化失败: {e}")
            return None

    def _extract_field(self, raw: dict, candidates: list[str]) -> Any:
        """尝试从多个候选字段名中提取值"""
        for key in candidates:
            if key in raw:
                value = raw[key]
                if value is not None and str(value).strip():
                    return str(value).strip()
        return None

    def filter_by_time_range(
        self, records: list[dict], start: str, end: str
    ) -> list[dict]:
        """按时间范围过滤记录"""
        if not start and not end:
            return records

        try:
            start_dt = datetime.fromisoformat(start) if start else None
            end_dt = datetime.fromisoformat(end) if end else None
        except ValueError:
            return records

        filtered = []
        for record in records:
            ts = record.get("timestamp", "")
            if not ts:
                continue
            try:
                # 尝试解析 timestamp
                if isinstance(ts, str):
                    for fmt in ["%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"]:
                        try:
                            dt = datetime.strptime(ts[:19], fmt)
                            break
                        except ValueError:
                            continue
                    else:
                        continue
                else:
                    continue

                if start_dt and dt < start_dt:
                    continue
                if end_dt and dt > end_dt:
                    continue
                filtered.append(record)
            except Exception:
                continue

        return filtered

    def filter_by_department(self, records: list[dict], dept: str) -> list[dict]:
        """按科室过滤记录"""
        if not dept:
            return records

        dept_lower = dept.lower()
        return [
            r for r in records
            if dept_lower in (r.get("department") or "").lower()
        ]

    def get_summary_stats(self, records: list[dict]) -> dict:
        """获取统计摘要"""
        if not records:
            return {
                "total": 0,
                "departments": [],
                "operation_types": [],
                "total_amount": 0.0,
            }

        departments = set()
        operation_types = set()
        total_amount = 0.0

        for record in records:
            dept = record.get("department")
            if dept:
                departments.add(dept)
            op_type = record.get("operation_type")
            if op_type:
                operation_types.add(op_type)
            amount = record.get("amount", 0)
            if isinstance(amount, (int, float)):
                total_amount += amount

        return {
            "total": len(records),
            "departments": sorted(list(departments)),
            "operation_types": sorted(list(operation_types)),
            "total_amount": total_amount,
        }


def load_his_log(file_path: str) -> list[dict]:
    """便捷函数：加载 HIS 日志文件"""
    adapter = HISLogAdapter()
    return adapter.load(file_path)
