"""数据适配器模块

提供统一的数据适配器接口，支持 HIS 日志、DRG 结算、病案首页、不良事件等多种数据源。
"""

from .base import (
    DataAdapter,
    AdapterRegistry,
    create_adapter,
    get_all_data_sources,
)
from .his_adapter import HISLogAdapter, load_his_log
from .drg_adapter import DRGDataAdapter, load_drg_data
from .emr_adapter import EMRXmlAdapter, load_emr_xml
from .adverse_adapter import AdverseEventAdapter, load_adverse_event_data

__all__ = [
    # 基类和工厂
    "DataAdapter",
    "AdapterRegistry",
    "create_adapter",
    "get_all_data_sources",
    # HIS 适配器
    "HISLogAdapter",
    "load_his_log",
    # DRG 适配器
    "DRGDataAdapter",
    "load_drg_data",
    # 病案适配器
    "EMRXmlAdapter",
    "load_emr_xml",
    # 不良事件适配器
    "AdverseEventAdapter",
    "load_adverse_event_data",
]