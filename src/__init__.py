"""迎检前自检模拟引擎 - Pre-Inspection Simulator"""

__version__ = "0.1.0"
__author__ = "XUNHUAN-MED-CC-AUTORESEARCH"

import logging

# 配置日志基础设置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)

from src.cli import pre_inspect

__all__ = ["pre_inspect"]