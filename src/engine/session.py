"""预检引擎 - 上下文和会话管理

管理当前检查上下文（加载的规则、数据、运行状态），
支持多数据源并行加载和按科室/时间范围切分。
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

from src.adapters import create_adapter
from src.models import CheckItem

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


@dataclass
class DataSourceInfo:
    """数据源信息"""
    source_name: str
    file_path: str
    record_count: int = 0
    time_range: tuple[str, str] = ("", "")  # (start, end)
    departments: list[str] = field(default_factory=list)
    loaded: bool = False


class InspectionSession:
    """预检会话管理：管理当前检查上下文"""

    def __init__(
        self,
        rules_dir: str = "rules",
        data_files: Optional[dict[str, str]] = None,
    ):
        """
        初始化预检会话

        Args:
            rules_dir: 规则文件目录路径
            data_files: 数据文件字典 {source_type: file_path}
                       source_type: HIS, DRG, 病案, 不良事件
        """
        self.rules_dir = Path(rules_dir)
        self.data_files = data_files or {}
        self._rules: list[CheckItem] = []
        self._data: dict[str, list[dict]] = {}
        self._data_sources: dict[str, DataSourceInfo] = {}
        self._filtered_data: dict[str, list[dict]] = {}
        self._filters: dict = {}

        # 初始化数据源信息
        for source_type, file_path in self.data_files.items():
            self._data_sources[source_type] = DataSourceInfo(
                source_name=source_type,
                file_path=file_path,
            )

    def load_data(self, quiet: bool = False) -> None:
        """加载所有数据文件

        Args:
            quiet: 是否禁用进度条（与 CLI --quiet 同步）
        """
        if quiet:
            # 静默模式：直接加载不显示进度
            for source_type, file_path in self.data_files.items():
                try:
                    adapter = create_adapter(file_path, source_type)
                    records = adapter.load(file_path)
                    self._data[source_type] = records
                    self._filtered_data[source_type] = records

                    if source_type in self._data_sources:
                        info = self._data_sources[source_type]
                        info.record_count = len(records)
                        info.loaded = True

                        time_range = self._extract_time_range(records, source_type)
                        if time_range:
                            info.time_range = time_range

                        departments = self._extract_departments(records, source_type)
                        info.departments = departments

                    logger.info(f"已加载 {source_type} 数据: {len(records)} 条记录")

                except Exception as e:
                    logger.error(f"加载数据文件失败 {source_type} ({file_path}): {e}")
                    self._data[source_type] = []
                    self._filtered_data[source_type] = []
            return

        # 显示进度条
        try:
            progress = _get_progress_tracker()
            with progress:
                task = progress.add_task("[cyan]加载数据源...", total=len(self.data_files))

                for source_type, file_path in self.data_files.items():
                    progress.update(task, description=f"[cyan]加载 {source_type}...")
                    try:
                        adapter = create_adapter(file_path, source_type)
                        records = adapter.load(file_path)
                        self._data[source_type] = records
                        self._filtered_data[source_type] = records

                        if source_type in self._data_sources:
                            info = self._data_sources[source_type]
                            info.record_count = len(records)
                            info.loaded = True

                            time_range = self._extract_time_range(records, source_type)
                            if time_range:
                                info.time_range = time_range

                            departments = self._extract_departments(records, source_type)
                            info.departments = departments

                        logger.info(f"已加载 {source_type} 数据: {len(records)} 条记录")

                    except Exception as e:
                        logger.error(f"加载数据文件失败 {source_type} ({file_path}): {e}")
                        self._data[source_type] = []
                        self._filtered_data[source_type] = []

                    progress.advance(task)
        except Exception as e:
            # 进度条失败时回退到静默模式
            logger.error(f"数据加载进度条异常，回退到静默模式: {e}")
            self.load_data(quiet=True)

    def load_rules(self) -> list[CheckItem]:
        """加载所有规则文件"""
        from rules.loader import RuleLoader

        loader = RuleLoader(str(self.rules_dir))
        self._rules = loader.load_all()
        logger.info(f"已加载 {len(self._rules)} 条规则")
        return self._rules

    def get_data_source_names(self) -> list[str]:
        """获取已加载的数据源名称列表"""
        return list(self._data.keys())

    def get_all_data(self) -> dict[str, list[dict]]:
        """返回所有数据源的完整数据字典"""
        return self._filtered_data.copy()

    def get_data_by_source(self, source_name: str) -> list[dict]:
        """
        获取指定数据源的数据

        Args:
            source_name: 数据源名称（HIS, DRG, 病案, 不良事件）
        Returns:
            该数据源的记录列表
        """
        return self._filtered_data.get(source_name, [])

    def add_data_file(self, source_type: str, file_path: str) -> None:
        """
        添加额外的数据文件

        Args:
            source_type: 数据源类型
            file_path: 文件路径
        """
        self.data_files[source_type] = file_path
        self._data_sources[source_type] = DataSourceInfo(
            source_name=source_type,
            file_path=file_path,
        )

        # 加载新数据
        try:
            adapter = create_adapter(file_path, source_type)
            records = adapter.load(file_path)
            self._data[source_type] = records
            self._filtered_data[source_type] = records

            # 更新数据源信息
            info = self._data_sources[source_type]
            info.record_count = len(records)
            info.loaded = True

            time_range = self._extract_time_range(records, source_type)
            if time_range:
                info.time_range = time_range

            departments = self._extract_departments(records, source_type)
            info.departments = departments

            logger.info(f"已添加数据文件 {source_type}: {len(records)} 条记录")

        except Exception as e:
            logger.error(f"添加数据文件失败 {source_type} ({file_path}): {e}")

    def filter_by_department(self, dept: str) -> None:
        """
        按科室过滤数据

        Args:
            dept: 科室名称
        """
        self._filters["department"] = dept
        self._apply_filters()

    def filter_by_time_range(self, start: str, end: str) -> None:
        """
        按时间范围过滤数据

        Args:
            start: 开始时间（ISO 格式字符串）
            end: 结束时间（ISO 格式字符串）
        """
        self._filters["time_range"] = (start, end)
        self._apply_filters()

    def clear_filters(self) -> None:
        """清除所有过滤条件，恢复原始数据"""
        self._filters = {}
        self._filtered_data = self._data.copy()

    def get_all_departments(self) -> list[str]:
        """获取所有数据中的科室列表"""
        departments = set()
        for source_name, records in self._data.items():
            for record in records:
                dept = self._get_field_value(record, source_name, "department")
                if dept:
                    departments.add(dept)
        return sorted(list(departments))

    def get_rules(self) -> list[CheckItem]:
        """获取已加载的规则列表"""
        return self._rules

    @property
    def summary(self) -> dict:
        """
        会话摘要属性：返回已加载数据量/时间范围等统计信息

        Returns:
            包含数据源统计信息的字典
        """
        total_records = sum(len(records) for records in self._data.values())
        data_source_stats = {}

        for source_name, info in self._data_sources.items():
            data_source_stats[source_name] = {
                "record_count": info.record_count,
                "time_range": info.time_range,
                "departments": info.departments,
                "loaded": info.loaded,
            }

        return {
            "total_records": total_records,
            "total_rules": len(self._rules),
            "data_sources": data_source_stats,
            "filters": self._filters,
            "loaded_sources": [s for s, info in self._data_sources.items() if info.loaded],
        }

    def _apply_filters(self) -> None:
        """应用当前过滤条件到数据"""
        self._filtered_data = {}

        for source_name, records in self._data.items():
            filtered = records

            # 应用科室过滤
            if "department" in self._filters:
                dept = self._filters["department"]
                filtered = [
                    r for r in filtered
                    if self._get_field_value(r, source_name, "department") == dept
                ]

            # 应用时间范围过滤
            if "time_range" in self._filters:
                start, end = self._filters["time_range"]
                filtered = self._filter_by_time(filtered, source_name, start, end)

            self._filtered_data[source_name] = filtered

    def _extract_time_range(self, records: list[dict], source_name: str) -> tuple[str, str]:
        """提取数据的时间范围"""
        times = []
        time_field = self._get_time_field(source_name)

        for record in records:
            time_val = self._get_field_value(record, source_name, time_field)
            if time_val:
                try:
                    if isinstance(time_val, str):
                        dt = datetime.fromisoformat(time_val.replace("Z", "+00:00"))
                        times.append(dt)
                    elif isinstance(time_val, datetime):
                        times.append(time_val)
                except (ValueError, TypeError):
                    continue

        if times:
            min_time = min(times).isoformat()
            max_time = max(times).isoformat()
            return (min_time, max_time)

        return ("", "")

    def _extract_departments(self, records: list[dict], source_name: str) -> list[str]:
        """提取数据中的科室列表"""
        departments = set()
        for record in records:
            dept = self._get_field_value(record, source_name, "department")
            if dept:
                departments.add(dept)
        return sorted(list(departments))

    def _filter_by_time(
        self, records: list[dict], source_name: str, start: str, end: str
    ) -> list[dict]:
        """按时间范围过滤记录"""
        time_field = self._get_time_field(source_name)
        filtered = []

        try:
            start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
            end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
        except (ValueError, TypeError):
            logger.warning(f"无效的时间范围格式: {start} ~ {end}")
            return records

        for record in records:
            time_val = self._get_field_value(record, source_name, time_field)
            if time_val:
                try:
                    if isinstance(time_val, str):
                        dt = datetime.fromisoformat(time_val.replace("Z", "+00:00"))
                    elif isinstance(time_val, datetime):
                        dt = time_val
                    else:
                        continue

                    if start_dt <= dt <= end_dt:
                        filtered.append(record)

                except (ValueError, TypeError):
                    continue

        return filtered

    def _get_field_value(self, record: dict, source_name: str, field_name: str) -> any:
        """从记录中获取字段值（兼容不同数据源的字段名）"""
        # 尝试直接获取
        if field_name in record:
            return record[field_name]

        # 尝试常见字段变体
        variants = [
            field_name,
            field_name.lower(),
            field_name.upper(),
            field_name.replace("_", ""),
            field_name.replace("_", "-"),
        ]

        for variant in variants:
            if variant in record:
                return record[variant]

        return None

    def _get_time_field(self, source_name: str) -> str:
        """获取不同数据源的时间字段名"""
        time_fields = {
            "HIS": "timestamp",
            "DRG": "settlement_date",
            "病案": "admission_date",
            "不良事件": "occurrence_time",
        }
        return time_fields.get(source_name, "timestamp")