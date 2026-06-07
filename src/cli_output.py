"""CLI 彩色输出模块 - 使用 Rich 库实现彩色终端输出

提供预检结果摘要表（按严重度着色）、进度条、规则命中列表（带图标）、告警面板等功能。
"""

import sys
from typing import TYPE_CHECKING

from rich.console import Console
from rich.panel import Panel
from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn
from rich.table import Table
from rich.tree import Tree

if TYPE_CHECKING:
    from src.models import Finding, PreInspectionReport


# 创建全局 Console 实例
console = Console()


def color_severity(severity: int) -> str:
    """严重度着色函数

    Args:
        severity: 严重度等级 (1=提示, 2=警告, 3=严重)

    Returns:
        Rich 颜色名
    """
    if severity == 3:
        return "red"
    elif severity == 2:
        return "yellow"
    else:
        return "green"


def severity_label(severity: int) -> str:
    """严重度标签

    Args:
        severity: 严重度等级 (1=提示, 2=警告, 3=严重)

    Returns:
        中文标签
    """
    if severity == 3:
        return "严重"
    elif severity == 2:
        return "警告"
    else:
        return "提示"


def print_banner():
    """输出欢迎横幅"""
    banner_text = """
[bold cyan]╔══════════════════════════════════════════════════════════════╗[/bold cyan]
[cyan]║[/cyan]  [bold white]迎检前自检模拟引擎[/bold white]  -  Pre-Inspection Simulator      [cyan]║[/cyan]
[cyan]║[/cyan] 模拟飞行检查视角，扫描医院多源业务数据                  [cyan]║[/cyan]
[bold cyan]╚══════════════════════════════════════════════════════════════╝[/bold cyan]
"""
    console.print(banner_text)


def print_summary(report: "PreInspectionReport"):
    """使用 rich.Table 按严重度着色显示统计摘要

    Args:
        report: PreInspectionReport 报告对象
    """
    summary = report.summary
    by_severity = summary.get("by_severity", {})
    by_category = summary.get("by_category", {})
    by_department = summary.get("by_department", {})

    # 创建摘要表格
    table = Table(title="[bold]检查结果摘要[/bold]", show_header=False, box=None)
    table.add_column("指标", style="cyan", width=20)
    table.add_column("数值", style="white")

    # 总发现数
    total = summary.get("total_findings", 0)
    table.add_row("总发现数", f"[bold]{total}[/bold]")

    # 按严重度分布
    severity_str = (
        f"[green]提示: {by_severity.get(1, 0)}[/green]  "
        f"[yellow]警告: {by_severity.get(2, 0)}[/yellow]  "
        f"[red]严重: {by_severity.get(3, 0)}[/red]"
    )
    table.add_row("按严重度分布", severity_str)

    # 涉及科室数
    dept_count = len(by_department)
    table.add_row("涉及科室数", str(dept_count))

    # 分类数
    cat_count = len(by_category)
    table.add_row("分类数", str(cat_count))

    console.print(table)
    console.print()

    # 高风险科室
    high_risk_depts = summary.get("high_risk_departments", [])
    if high_risk_depts:
        console.print("[bold red]高风险科室:[/bold red]")
        for dept_info in high_risk_depts[:5]:
            dept_name = dept_info.get("department", "未知")
            count = dept_info.get("count", 0)
            severity_sum = dept_info.get("severity_sum", 0)
            console.print(
                f"  [red]●[/red] {dept_name}: {count} 条发现, 风险值={severity_sum}"
            )
        console.print()


def print_findings_table(findings: list["Finding"]):
    """使用 rich.Table 显示规则命中列表

    Args:
        findings: Finding 列表
    """
    if not findings:
        console.print("[green]未发现风险点，检查通过！[/green]")
        return

    table = Table(
        title="[bold]规则命中明细[/bold]",
        show_header=True,
        header_style="bold cyan",
        box=None,
    )
    table.add_column("规则ID", style="cyan", width=15)
    table.add_column("严重度", width=8)
    table.add_column("规则名称/消息", width=50)
    table.add_column("涉及科室", width=15)
    table.add_column("命中数", width=8, justify="right")

    for finding in findings:
        severity = finding.severity
        color = color_severity(severity)
        label = severity_label(severity)

        # 截断消息
        message = finding.message
        if len(message) > 48:
            message = message[:45] + "..."

        matched_count = len(finding.matched_items)
        department = finding.department or "未分类"
        if len(department) > 12:
            department = department[:10] + "..."

        table.add_row(
            f"[{color}]{finding.rule_id}[/{color}]",
            f"[{color}]{label}[/{color}]",
            message,
            department,
            f"[{color}]{matched_count}[/{color}]",
        )

    console.print(table)
    console.print()


def print_alert_panel(high_risk_depts: list[dict]):
    """使用 rich.Panel 高亮告警

    Args:
        high_risk_depts: 高风险科室列表
    """
    if not high_risk_depts:
        return

    content_lines = []
    for i, dept_info in enumerate(high_risk_depts[:5], 1):
        dept_name = dept_info.get("department", "未知")
        count = dept_info.get("count", 0)
        severity_sum = dept_info.get("severity_sum", 0)
        content_lines.append(
            f"[red]{i}. {dept_name}[/red]: {count} 条发现 (风险值: {severity_sum})"
        )

    content = "\n".join(content_lines)

    from rich.table import Table
    table = Table(box=None, show_header=False)
    table.add_column("告警内容", style="red")
    table.add_row(content)
    console.print(table)


def print_progress(operation: str, total: int) -> Progress:
    """创建进度条

    Args:
        operation: 操作描述
        total: 总数

    Returns:
        Progress 实例，使用 with Progress(...) 使用
    """
    return Progress(
        SpinnerColumn(),
        TextColumn("[progress.description]{task.description}"),
        BarColumn(),
        TextColumn("[progress.percentage]{task.percentage:>3.0f}%"),
        console=console,
    )


def print_success(message: str):
    """打印成功消息

    Args:
        message: 成功消息文本
    """
    console.print(f"[green]✓ 成功[/green] {message}")


def print_error(message: str):
    """打印错误消息

    Args:
        message: 错误消息文本
    """
    import sys
    console.print(f"[red]✗ 错误[/red] {message}")


def print_warning(message: str):
    """打印警告消息

    Args:
        message: 警告消息文本
    """
    console.print(f"[yellow]⚠ 警告[/yellow] {message}")


def print_info(message: str):
    """打印普通信息

    Args:
        message: 信息文本
    """
    console.print(f"[cyan]ℹ 信息[/cyan] {message}")


def print_tree(findings: list["Finding"], rule_id: str | None = None):
    """使用 rich.Tree 显示规则层级结构

    Args:
        findings: Finding 列表
        rule_id: 可选，按规则ID过滤
    """
    if rule_id:
        filtered = [f for f in findings if f.rule_id == rule_id]
    else:
        filtered = findings

    if not filtered:
        console.print("[yellow]未找到匹配的规则[/yellow]")
        return

    for finding in filtered:
        severity = finding.severity
        color = color_severity(severity)
        label = severity_label(severity)

        tree = Tree(
            f"[{color}]{finding.rule_id}[/{color}]: {finding.message}",
            guide_style="dim",
        )

        # 添加匹配记录
        matched_items = finding.matched_items[:10]  # 最多显示10条
        for i, item in enumerate(matched_items, 1):
            patient_id = item.get("patient_id") or item.get("患者id") or "N/A"
            dept = item.get("department") or item.get("科室") or "N/A"
            amount = item.get("amount") or item.get("金额") or "N/A"
            op_type = item.get("operation_type") or item.get("操作类型") or "N/A"

            item_text = f"患者ID: {patient_id} | 科室: {dept} | 金额: {amount} | 操作: {op_type}"
            tree.add(f"[dim]{item_text}[/dim]")

        if len(finding.matched_items) > 10:
            tree.add(f"[dim]... 还有 {len(finding.matched_items) - 10} 条记录[/dim]")

        console.print(tree)


def print_header(title: str):
    """打印分页标题

    Args:
        title: 标题文本
    """
    console.print(f"\n[bold cyan]{'=' * 60}[/bold cyan]")
    console.print(f"[bold cyan]{title.center(56)}[/bold cyan]")
    console.print(f"[bold cyan]{'=' * 60}[/bold cyan]\n")