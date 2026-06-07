"""病案首页 XML 适配器

解析标准病案首页 XML，提取诊断/手术/入院出院时间等字段，处理 XML 命名空间，
转换为统一格式供规则引擎使用。
"""

import json
import logging
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class EMRXmlAdapter:
    """病案首页 XML 适配器：加载并解析电子病历首页数据"""

    # 统一字段名
    UNIFIED_FIELDS = [
        "patient_id",
        "admission_date",
        "discharge_date",
        "diagnosis_main",
        "diagnosis_subs",
        "operations",
        "icd_codes",
        "department",
        "doctor_in_charge",
    ]

    def __init__(self):
        self.records: list[dict] = []
        self.data_source = "病案"

    def get_data_source(self) -> str:
        """返回数据源名称"""
        return self.data_source

    def load(self, file_path: str) -> list[dict]:
        """加载病案首页 XML 文件"""
        path = Path(file_path)
        if not path.exists():
            logger.warning(f"病案首页 XML 文件不存在: {file_path}")
            return []

        try:
            return self._parse_xml(path)
        except Exception as e:
            logger.error(f"解析病案首页 XML 文件失败 {file_path}: {e}")
            return []

    def _parse_xml(self, path: Path) -> list[dict]:
        """解析 XML 格式病案首页"""
        records = []
        try:
            # 读取文件内容
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()

            # 尝试解析，处理命名空间
            try:
                root = ET.fromstring(content)
            except ET.ParseError as e:
                logger.error(f"XML 解析错误: {e}")
                return []

            # 检测并提取命名空间
            namespace = self._detect_namespace(root)
            ns_map = {"ns": namespace} if namespace else {}

            # 查找病案记录（支持多种节点名）
            record_nodes = self._find_record_nodes(root, ns_map)

            for node in record_nodes:
                record = self._normalize_record(node, ns_map)
                if record:
                    records.append(record)

        except Exception as e:
            logger.error(f"XML 处理错误: {e}")

        self.records = records
        return records

    def _detect_namespace(self, root: ET.Element) -> str | None:
        """检测 XML 命名空间"""
        # 从 tag 中提取命名空间
        tag = root.tag
        if tag.startswith("{"):
            return tag[1:tag.index("}")]
        return None

    def _find_record_nodes(
        self, root: ET.Element, ns_map: dict[str, str]
    ) -> list[ET.Element]:
        """查找病案记录节点"""
        # 常见病案记录节点名
        candidates = [
            "MedicalRecord", "病案首页", "Record", "PatientRecord",
            "emr:MedicalRecord", "emr:病案首页", "BingAn", "BINGAN",
        ]

        for name in candidates:
            if ns_map:
                nodes = root.findall(f".//ns:{name}", ns_map)
            else:
                nodes = root.findall(f".//{name}")

            if nodes:
                return nodes

        # 如果没有找到特定节点，尝试将根节点作为记录
        if len(root) > 0:
            return [root]
        return []

    def _extract_text(self, element: ET.Element | None, tag: str, ns_map: dict) -> str:
        """从元素中提取子元素文本"""
        if element is None:
            return ""

        if ns_map:
            child = element.find(f"ns:{tag}", ns_map)
        else:
            child = element.find(tag)

        if child is not None and child.text:
            return child.text.strip()
        return ""

    def _extract_list(self, element: ET.Element, tag: str, ns_map: dict) -> list[str]:
        """从元素中提取列表值"""
        items = []
        if element is None:
            return items

        if ns_map:
            children = element.findall(f"ns:{tag}", ns_map)
        else:
            children = element.findall(tag)

        for child in children:
            if child.text and child.text.strip():
                items.append(child.text.strip())
        return items

    def _normalize_record(
        self, node: ET.Element, ns_map: dict[str, str]
    ) -> dict | None:
        """将 XML 节点转换为统一格式"""
        try:
            # 患者ID
            patient_id = self._extract_field_by_candidates(node, ns_map, [
                "PatientID", "patient_id", "患者ID", "patientId",
                "patientid", "病案号", "门诊号", "住院号", "medical_record_no",
            ])

            # 入出院时间
            admission_date = self._extract_field_by_candidates(node, ns_map, [
                "AdmissionDate", "admission_date", "入院日期", "入院时间",
                "in_date", "inDate", "admissionDate",
            ])
            discharge_date = self._extract_field_by_candidates(node, ns_map, [
                "DischargeDate", "discharge_date", "出院日期", "出院时间",
                "out_date", "outDate", "dischargeDate",
            ])

            # 主诊断
            diagnosis_main = self._extract_field_by_candidates(node, ns_map, [
                "MainDiagnosis", "diagnosis_main", "主要诊断", "主诊断",
                "main_diagnosis", "primary_diagnosis", "zd01",
            ])

            # 次要诊断列表
            diagnosis_subs = self._extract_list_by_candidates(node, ns_map, [
                "SecondaryDiagnoses", "diagnosis_subs", "次要诊断", "其他诊断",
                "sub_diagnoses", "diagnosis_sec", "zd02", "zd03",
            ])

            # 手术操作列表
            operations = self._extract_list_by_candidates(node, ns_map, [
                "Operations", "operations", "手术操作", "手术", "操作",
                "procedure", "surgeries", "ss01", "ss02",
            ])

            # ICD 编码字典
            icd_codes = self._extract_icd_codes(node, ns_map)

            # 科室
            department = self._extract_field_by_candidates(node, ns_map, [
                "Department", "department", "科室", "所在科室", "dept",
                "dept_name", "科室名称", "in_dept", "out_dept",
            ])

            # 主治医师
            doctor_in_charge = self._extract_field_by_candidates(node, ns_map, [
                "DoctorInCharge", "doctor_in_charge", "主治医师", "责任医师",
                "attending", "attending_doctor", "in_charge_doctor",
            ])

            # 额外字段：年龄、性别、职业等
            age = self._extract_field_by_candidates(node, ns_map, [
                "Age", "age", "年龄",
            ])
            gender = self._extract_field_by_candidates(node, ns_map, [
                "Gender", "gender", "性别", "sex",
            ])

            # 诊断冲突检测：时间矛盾
            time_conflict = self._detect_time_conflict(admission_date, discharge_date)

            record = {
                "patient_id": patient_id or "",
                "admission_date": admission_date or "",
                "discharge_date": discharge_date or "",
                "diagnosis_main": diagnosis_main or "",
                "diagnosis_subs": diagnosis_subs,
                "operations": operations,
                "icd_codes": icd_codes,
                "department": department or "",
                "doctor_in_charge": doctor_in_charge or "",
                "time_conflict": time_conflict,
            }

            # 添加可选字段
            if age:
                record["age"] = age
            if gender:
                record["gender"] = gender

            return record
        except Exception as e:
            logger.warning(f"病案记录标准化失败: {e}")
            return None

    def _extract_field_by_candidates(
        self, node: ET.Element, ns_map: dict, candidates: list[str]
    ) -> str:
        """尝试从多个候选字段名中提取值"""
        for name in candidates:
            if ns_map:
                element = node.find(f"ns:{name}", ns_map)
            else:
                element = node.find(name)

            if element is not None and element.text and element.text.strip():
                return element.text.strip()
        return ""

    def _extract_list_by_candidates(
        self, node: ET.Element, ns_map: dict, candidates: list[str]
    ) -> list[str]:
        """尝试从多个候选字段名中提取列表值"""
        for name in candidates:
            if ns_map:
                elements = node.findall(f"ns:{name}", ns_map)
            else:
                elements = node.findall(name)

            if elements:
                result = []
                for el in elements:
                    if el.text and el.text.strip():
                        result.append(el.text.strip())
                if result:
                    return result
        return []

    def _extract_icd_codes(
        self, node: ET.Element, ns_map: dict
    ) -> dict[str, str]:
        """提取 ICD 编码字典"""
        icd_codes = {}

        # 常见 ICD 编码字段名
        candidates = [
            ("MainICD", "main"),
            ("main_icd", "main"),
            ("主诊断编码", "main"),
            ("ICD10", "main"),
            ("icd10", "main"),
            ("SecondaryICD1", "sub1"),
            ("SecondaryICD2", "sub2"),
            ("次诊断编码", "sub"),
        ]

        for name, key in candidates:
            if ns_map:
                element = node.find(f"ns:{name}", ns_map)
            else:
                element = node.find(name)

            if element is not None and element.text and element.text.strip():
                icd_codes[key] = element.text.strip()

        return icd_codes

    def _detect_time_conflict(
        self, admission_date: str, discharge_date: str
    ) -> bool:
        """检测入出院时间矛盾"""
        if not admission_date or not discharge_date:
            return False

        try:
            for fmt in ["%Y-%m-%d", "%Y/%m/%d", "%Y-%m-%d %H:%M:%S"]:
                try:
                    admit_dt = datetime.strptime(admission_date[:10], fmt)
                    discharge_dt = datetime.strptime(discharge_date[:10], fmt)
                    return discharge_dt < admit_dt
                except ValueError:
                    continue
        except Exception:
            pass
        return False

    def detect_time_conflicts(self, records: list[dict]) -> list[dict]:
        """检测入出院时间矛盾的记录"""
        conflicts = []
        for record in records:
            if record.get("time_conflict", False):
                conflicts.append({
                    "patient_id": record.get("patient_id"),
                    "admission_date": record.get("admission_date"),
                    "discharge_date": record.get("discharge_date"),
                    "department": record.get("department"),
                    "conflict_type": "入院时间晚于出院时间",
                })
        return conflicts

    def detect_missing_fields(
        self, records: list[dict], required_fields: list[str]
    ) -> list[dict]:
        """检测必填项缺失的记录"""
        missing = []
        for record in records:
            missing_fields = []
            for field in required_fields:
                if not record.get(field):
                    missing_fields.append(field)

            if missing_fields:
                missing.append({
                    "patient_id": record.get("patient_id"),
                    "department": record.get("department"),
                    "missing_fields": missing_fields,
                })
        return missing

    def filter_by_department(self, records: list[dict], dept: str) -> list[dict]:
        """按科室过滤记录"""
        if not dept:
            return records

        dept_lower = dept.lower()
        return [
            r for r in records
            if dept_lower in (r.get("department") or "").lower()
        ]

    def filter_by_time_range(
        self, records: list[dict], start: str, end: str
    ) -> list[dict]:
        """按时间范围过滤记录（基于入院日期）"""
        if not start and not end:
            return records

        try:
            start_dt = datetime.fromisoformat(start[:10]) if start else None
            end_dt = datetime.fromisoformat(end[:10]) if end else None
        except ValueError:
            return records

        filtered = []
        for record in records:
            admission = record.get("admission_date", "")
            if not admission:
                continue
            try:
                for fmt in ["%Y-%m-%d", "%Y/%m/%d"]:
                    try:
                        dt = datetime.strptime(admission[:10], fmt)
                        break
                    except ValueError:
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

    def get_summary_stats(self, records: list[dict]) -> dict:
        """获取统计摘要"""
        if not records:
            return {
                "total": 0,
                "departments": [],
                "diagnosis_main_types": [],
                "time_conflicts": 0,
            }

        departments = set()
        diagnosis_mains = set()
        time_conflicts = 0

        for record in records:
            dept = record.get("department")
            if dept:
                departments.add(dept)

            diag = record.get("diagnosis_main")
            if diag:
                diagnosis_mains.add(diag)

            if record.get("time_conflict"):
                time_conflicts += 1

        return {
            "total": len(records),
            "departments": sorted(list(departments)),
            "diagnosis_main_types": sorted(list(diagnosis_mains)),
            "time_conflicts": time_conflicts,
        }


def load_emr_xml(file_path: str) -> list[dict]:
    """便捷函数：加载病案首页 XML 文件"""
    adapter = EMRXmlAdapter()
    return adapter.load(file_path)