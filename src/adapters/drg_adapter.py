"""DRG 结算数据适配器

读取 DRG 结算 Excel/JSON 文件，解析字段（患者ID/诊断/操作/总费用/DRG分组/结算日期/科室），
检测数据完整性，支持 detect_anomalies 检测挂床/分解住院等明显异常。
"""

import csv
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class DRGDataAdapter:
    """DRG 结算数据适配器：加载并解析 DRG 结算数据"""

    # 统一字段名
    UNIFIED_FIELDS = [
        "patient_id",
        "admission_date",
        "discharge_date",
        "diagnosis_main",
        "diagnosis_subs",
        "operations",
        "total_fee",
        "drg_code",
        "settlement_date",
        "department",
    ]

    def __init__(self):
        self.records: list[dict] = []
        self.data_source = "DRG"

    def get_data_source(self) -> str:
        """返回数据源名称"""
        return self.data_source

    def load(self, file_path: str) -> list[dict]:
        """加载 DRG 结算文件，自动判断格式"""
        path = Path(file_path)
        if not path.exists():
            logger.warning(f"DRG 结算文件不存在: {file_path}")
            return []

        try:
            suffix = path.suffix.lower()
            if suffix == ".xlsx" or suffix == ".xls":
                return self._parse_excel(path)
            elif suffix == ".json":
                return self._parse_json(path)
            elif suffix == ".csv":
                return self._parse_csv(path)
            else:
                # 尝试根据内容判断
                with open(path, "r", encoding="utf-8") as f:
                    first_char = f.read(1)
                    f.seek(0)
                    if first_char == "[" or first_char == "{":
                        return self._parse_json(path)
                    else:
                        return self._parse_csv(path)
        except Exception as e:
            logger.error(f"解析 DRG 结算文件失败 {file_path}: {e}")
            return []

    def _parse_excel(self, path: Path) -> list[dict]:
        """解析 Excel 格式 DRG 结算数据"""
        records = []
        try:
            import openpyxl
            wb = openpyxl.load_workbook(path, data_only=True)
            ws = wb.active

            # 获取表头
            headers = []
            for cell in ws[1]:
                headers.append(cell.value)

            # 解析每行数据
            for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                if not any(cell is not None for cell in row):
                    continue

                raw = dict(zip(headers, row))
                record = self._normalize_record(raw)
                if record:
                    records.append(record)

            wb.close()
        except ImportError:
            logger.error("openpyxl 未安装，无法解析 Excel 文件")
        except Exception as e:
            logger.error(f"Excel 解析错误: {e}")
        return records

    def _parse_csv(self, path: Path) -> list[dict]:
        """解析 CSV 格式 DRG 结算数据"""
        records = []
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                try:
                    reader = csv.DictReader(f)
                    rows = list(reader)
                except csv.Error:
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
        """解析 JSON 格式 DRG 结算数据"""
        records = []
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            if isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                items = data.get("records", data.get("data", data.get("settlements", [data])))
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
            patient_id = self._extract_field(raw, [
                "patient_id", "患者ID", "患者编号", "patientid", "pid",
                "门诊号", "住院号", "medical_record_no", "住院号"
            ])
            admission_date = self._extract_field(raw, [
                "admission_date", "入院日期", "入院时间", "in_date", "admit_date",
                "入院", "admissionDate", "begin_date"
            ])
            discharge_date = self._extract_field(raw, [
                "discharge_date", "出院日期", "出院时间", "out_date", "leave_date",
                "出院", "dischargeDate", "end_date"
            ])
            diagnosis_main = self._extract_field(raw, [
                "diagnosis_main", "主诊断", "主要诊断", "main_diagnosis", "zd_main",
                "诊断", "主诊", "diagnosis_main", "primary_diagnosis"
            ])
            diagnosis_subs_raw = self._extract_field(raw, [
                "diagnosis_subs", "其他诊断", "次要诊断", "sub_diagnoses", "diagnosis_sub",
                "伴随诊断", "zd_sub", "secondary_diagnoses"
            ])
            operations_raw = self._extract_field(raw, [
                "operations", "手术操作", "手术", "operations_list", "procedure",
                "操作", "手术名称", "procedure_name"
            ])
            total_fee = self._extract_field(raw, [
                "total_fee", "总费用", "医疗费用", "total_cost", "fee",
                "费用", "amount", "total_amount"
            ])
            drg_code = self._extract_field(raw, [
                "drg_code", "DRG代码", "DRG", "病组代码", "drg", "病组",
                "DRG_CODE", "code", "grp_code"
            ])
            settlement_date = self._extract_field(raw, [
                "settlement_date", "结算日期", "结算时间", "settle_date", "pay_date",
                "结算", "settlementDate", "payment_date"
            ])
            department = self._extract_field(raw, [
                "department", "科室", "病区", "dept", "dept_name",
                "科室名称", "section", "ward"
            ])

            # 转换总费用为数值
            if total_fee is not None:
                try:
                    total_fee = float(str(total_fee).replace(",", "").replace("¥", "").replace("元", ""))
                except (ValueError, TypeError):
                    total_fee = 0.0

            # 解析日期
            admission_date = self._parse_date(admission_date)
            discharge_date = self._parse_date(discharge_date)
            settlement_date = self._parse_date(settlement_date)

            # 解析其他诊断列表
            diagnosis_subs = self._parse_list_field(diagnosis_subs_raw)

            # 解析手术操作列表
            operations = self._parse_list_field(operations_raw)

            record = {
                "patient_id": patient_id or "",
                "admission_date": admission_date,
                "discharge_date": discharge_date,
                "diagnosis_main": diagnosis_main or "",
                "diagnosis_subs": diagnosis_subs,
                "operations": operations,
                "total_fee": total_fee or 0.0,
                "drg_code": drg_code or "",
                "settlement_date": settlement_date,
                "department": department or "",
            }

            # 添加额外字段
            for key, value in raw.items():
                if key not in record and value is not None:
                    record[key] = value

            return record
        except Exception as e:
            logger.warning(f"DRG 记录标准化失败: {e}")
            return None

    def _extract_field(self, raw: dict, candidates: list[str]) -> Any:
        """尝试从多个候选字段名中提取值"""
        for key in candidates:
            if key in raw:
                value = raw[key]
                if value is not None and str(value).strip():
                    return str(value).strip()
        return None

    def _parse_date(self, date_str: str | None) -> str:
        """解析日期字符串为 ISO 格式"""
        if not date_str:
            return ""
        try:
            for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S",
                        "%Y/%m/%d %H:%M:%S", "%Y%m%d"]:
                try:
                    dt = datetime.strptime(date_str[:10], fmt)
                    return dt.isoformat()
                except ValueError:
                    continue
            return date_str
        except Exception:
            return date_str

    def _parse_list_field(self, value: Any) -> list:
        """解析列表字段（支持 JSON 字符串、逗号分隔等格式）"""
        if not value:
            return []
        if isinstance(value, list):
            return [str(v).strip() for v in value if v]
        if isinstance(value, str):
            # 尝试 JSON 解析
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return [str(v).strip() for v in parsed if v]
            except json.JSONDecodeError:
                pass
            # 逗号分隔
            items = [s.strip() for s in value.split(",") if s.strip()]
            return items
        return [str(value)]

    def detect_anomalies(self, records: list[dict]) -> list[dict]:
        """检测 DRG 结算数据中的明显异常"""
        anomalies = []

        for record in records:
            patient_id = record.get("patient_id", "")
            admission_date = record.get("admission_date", "")
            discharge_date = record.get("discharge_date", "")
            department = record.get("department", "")

            # 检测1：入院日期晚于出院日期
            if admission_date and discharge_date:
                try:
                    admit_dt = datetime.fromisoformat(admission_date[:10])
                    discharge_dt = datetime.fromisoformat(discharge_date[:10])
                    if admit_dt > discharge_dt:
                        anomalies.append({
                            "type": "TIME_CONFLICT",
                            "patient_id": patient_id,
                            "department": department,
                            "message": "入院日期晚于出院日期（时间矛盾）",
                            "record": record,
                        })
                except ValueError:
                    pass

            # 检测2：住院天数异常（挂床检测）
            if admission_date and discharge_date:
                try:
                    admit_dt = datetime.fromisoformat(admission_date[:10])
                    discharge_dt = datetime.fromisoformat(discharge_date[:10])
                    stay_days = (discharge_dt - admit_dt).days
                    if stay_days == 0:
                        # 当日入院当日出院（分解住院嫌疑）
                        anomalies.append({
                            "type": "SAME_DAY_DISCHARGE",
                            "patient_id": patient_id,
                            "department": department,
                            "message": "当日入院当日出院（分解住院嫌疑）",
                            "record": record,
                        })
                    elif stay_days > 30:
                        # 住院超过30天（长期挂床嫌疑）
                        anomalies.append({
                            "type": "LONG_STAY",
                            "patient_id": patient_id,
                            "department": department,
                            "message": f"住院天数异常（{stay_days}天），长期挂床嫌疑",
                            "record": record,
                        })
                except ValueError:
                    pass

            # 检测3：DRG 编码为空
            drg_code = record.get("drg_code", "")
            if not drg_code:
                anomalies.append({
                    "type": "MISSING_DRG_CODE",
                    "patient_id": patient_id,
                    "department": department,
                    "message": "DRG 分组编码为空",
                    "record": record,
                })

            # 检测4：总费用为0或负数
            total_fee = record.get("total_fee", 0)
            if total_fee <= 0:
                anomalies.append({
                    "type": "ZERO_FEE",
                    "patient_id": patient_id,
                    "department": department,
                    "message": "总费用为0或负数",
                    "record": record,
                })

            # 检测5：主诊断为空
            diagnosis_main = record.get("diagnosis_main", "")
            if not diagnosis_main:
                anomalies.append({
                    "type": "MISSING_DIAGNOSIS",
                    "patient_id": patient_id,
                    "department": department,
                    "message": "主诊断为空",
                    "record": record,
                })

        return anomalies

    def get_summary_stats(self, records: list[dict]) -> dict:
        """获取统计摘要"""
        if not records:
            return {
                "total": 0,
                "drg_codes": [],
                "departments": [],
                "total_fee": 0.0,
                "avg_fee": 0.0,
                "drg_distribution": {},
            }

        drg_codes = set()
        departments = set()
        total_fee = 0.0
        drg_distribution = {}

        for record in records:
            drg = record.get("drg_code")
            if drg:
                drg_codes.add(drg)
                drg_distribution[drg] = drg_distribution.get(drg, 0) + 1

            dept = record.get("department")
            if dept:
                departments.add(dept)

            fee = record.get("total_fee", 0)
            if isinstance(fee, (int, float)):
                total_fee += fee

        count = len(records)
        return {
            "total": count,
            "drg_codes": sorted(list(drg_codes)),
            "departments": sorted(list(departments)),
            "total_fee": total_fee,
            "avg_fee": total_fee / count if count > 0 else 0.0,
            "drg_distribution": dict(sorted(drg_distribution.items(), key=lambda x: x[1], reverse=True)),
        }


def load_drg_data(file_path: str) -> list[dict]:
    """便捷函数：加载 DRG 结算文件"""
    adapter = DRGDataAdapter()
    return adapter.load(file_path)