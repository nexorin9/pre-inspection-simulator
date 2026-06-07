"""HTML 报告生成器

使用 Jinja2 模板渲染预检报告为 HTML 文件
"""

import logging
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, TemplateNotFound

from src.models import PreInspectionReport

logger = logging.getLogger(__name__)


class HTMLReporter:
    """HTML 报告生成器"""

    def __init__(self, template_path: str | Path):
        """
        初始化 HTML 报告生成器

        Args:
            template_path: Jinja2 HTML 模板文件路径
        """
        self.template_path = Path(template_path)
        if not self.template_path.exists():
            raise FileNotFoundError(f"模板文件不存在: {template_path}")

        # 获取模板目录和模板文件名
        template_dir = self.template_path.parent
        template_name = self.template_path.name

        # 创建 Jinja2 环境
        self.env = Environment(
            loader=FileSystemLoader(template_dir),
            autoescape=True,  # 自动转义 HTML 字符
            trim_blocks=True,
            lstrip_blocks=True,
        )

        # 加载模板
        try:
            self.template = self.env.get_template(template_name)
        except TemplateNotFound:
            raise TemplateNotFound(f"无法加载模板: {template_name}")

    def generate(self, report: PreInspectionReport, output_path: str | Path) -> bool:
        """
        生成 HTML 报告

        Args:
            report: PreInspectionReport 报告对象
            output_path: 输出 HTML 文件路径
        Returns:
            成功返回 True，失败返回 False
        """
        try:
            # 准备渲染上下文
            context = self._prepare_context(report)

            # 渲染模板
            html_content = self._render_template(context)

            # 写入文件
            return self._write_output(html_content, output_path)

        except Exception as e:
            logger.error(f"生成 HTML 报告失败: {e}")
            return False

    def _prepare_context(self, report: PreInspectionReport) -> dict:
        """
        准备模板渲染上下文

        Args:
            report: PreInspectionReport 报告对象
        Returns:
            渲染上下文字典
        """
        # 构建上下文，确保与模板变量名匹配
        context = {
            "report": report,
            # 为了方便模板访问，将 summary 的内容也展开
            "total_findings": report.summary.get("total_findings", 0),
            "by_severity": report.summary.get("by_severity", {}),
            "by_category": report.summary.get("by_category", {}),
            "by_department": report.summary.get("by_department", {}),
            "high_risk_departments": report.summary.get("high_risk_departments", []),
            "top_rules": report.summary.get("top_rules", []),
        }
        return context

    def _render_template(self, context: dict) -> str:
        """
        渲染 Jinja2 模板

        Args:
            context: 渲染上下文字典
        Returns:
            渲染后的 HTML 字符串
        """
        try:
            return self.template.render(**context)
        except Exception as e:
            logger.error(f"模板渲染失败: {e}")
            raise

    def _write_output(self, html_content: str, output_path: str | Path) -> bool:
        """
        将 HTML 内容写入文件

        Args:
            html_content: HTML 字符串
            output_path: 输出文件路径
        Returns:
            成功返回 True，失败返回 False
        """
        try:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)

            with open(output_path, "w", encoding="utf-8") as f:
                f.write(html_content)

            logger.info(f"HTML 报告已生成: {output_path}")
            return True

        except Exception as e:
            logger.error(f"写入 HTML 文件失败: {e}")
            return False