"""数据适配器基类和工厂函数

提供统一的适配器接口和自动适配器选择机制。
"""

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from .his_adapter import HISLogAdapter
    from .drg_adapter import DRGDataAdapter
    from .emr_adapter import EMRXmlAdapter
    from .adverse_adapter import AdverseEventAdapter


class DataAdapter(ABC):
    """数据适配器抽象基类"""

    @abstractmethod
    def load(self, file_path: str) -> list[dict]:
        """加载数据文件，返回统一格式的记录列表"""
        pass

    @abstractmethod
    def get_data_source(self) -> str:
        """返回数据源名称（HIS/DRG/病案/不良事件）"""
        pass


class AdapterRegistry:
    """适配器注册表，支持注册自定义适配器"""

    _adapters: dict[str, type] = {}
    _extensions: dict[str, str] = {
        ".csv": "HIS",
        ".xlsx": "DRG",
        ".xls": "DRG",
        ".xml": "病案",
        ".json": "不良事件",
    }

    @classmethod
    def register(cls, data_source: str, adapter_class: type, extensions: list[str] | None = None):
        """注册适配器

        Args:
            data_source: 数据源名称
            adapter_class: 适配器类
            extensions: 关联的文件扩展名列表
        """
        cls._adapters[data_source] = adapter_class
        if extensions:
            for ext in extensions:
                cls._extensions[ext.lower()] = data_source

    @classmethod
    def get_adapter_class(cls, data_source: str) -> type | None:
        """根据数据源名称获取适配器类"""
        return cls._adapters.get(data_source)

    @classmethod
    def get_extensions(cls) -> dict[str, str]:
        """获取所有已注册的文件扩展名映射"""
        return cls._extensions.copy()


def create_adapter(file_path: str, data_source: str | None = None) -> DataAdapter:
    """工厂函数：根据文件路径或数据源名称创建适配器

    Args:
        file_path: 数据文件路径
        data_source: 可选的数据源名称，若不提供则根据文件扩展名推断

    Returns:
        适配器实例

    Raises:
        ValueError: 无法确定适配器类型时
    """
    from .his_adapter import HISLogAdapter
    from .drg_adapter import DRGDataAdapter
    from .emr_adapter import EMRXmlAdapter
    from .adverse_adapter import AdverseEventAdapter

    # 注册默认适配器（如果尚未注册）
    if "HIS" not in AdapterRegistry._adapters:
        AdapterRegistry.register("HIS", HISLogAdapter, [".csv"])
    if "DRG" not in AdapterRegistry._adapters:
        AdapterRegistry.register("DRG", DRGDataAdapter, [".xlsx", ".xls"])
    if "病案" not in AdapterRegistry._adapters:
        AdapterRegistry.register("病案", EMRXmlAdapter, [".xml"])
    if "不良事件" not in AdapterRegistry._adapters:
        AdapterRegistry.register("不良事件", AdverseEventAdapter, [".json"])

    # 如果指定了数据源，直接使用
    if data_source:
        adapter_class = AdapterRegistry.get_adapter_class(data_source)
        if adapter_class:
            return adapter_class()
        raise ValueError(f"未知的数据源: {data_source}")

    # 根据文件扩展名推断
    path = Path(file_path)
    ext = path.suffix.lower()

    # 尝试从扩展名获取数据源
    inferred_source = AdapterRegistry._extensions.get(ext)
    if inferred_source:
        adapter_class = AdapterRegistry.get_adapter_class(inferred_source)
        if adapter_class:
            logger.debug(f"根据扩展名 {ext} 推断数据源为 {inferred_source}")
            return adapter_class()

    # 尝试通过读取文件内容自动检测
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            content = f.read(1024).strip()
            f.seek(0)

        if content.startswith("[") or content.startswith("{"):
            # JSON 格式，默认为不良事件
            logger.debug("检测到 JSON 格式，使用不良事件适配器")
            return AdverseEventAdapter()
    except (UnicodeDecodeError, IsADirectoryError, PermissionError):
        pass

    # 尝试 Excel
    if ext in [".xlsx", ".xls"]:
        return DRGDataAdapter()

    raise ValueError(
        f"无法确定文件 {file_path} 的适配器类型。"
        f"请通过 data_source 参数指定或使用支持的文件扩展名: "
        f"{list(AdapterRegistry._extensions.keys())}"
    )


def get_all_data_sources() -> list[str]:
    """获取所有已注册的数据源名称"""
    return list(AdapterRegistry._adapters.keys())