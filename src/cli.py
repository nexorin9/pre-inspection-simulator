"""迎检前自检模拟引擎 - CLI 接口

提供 pre-inspect 命令组，包含 run、list-rules、export 等子命令。
"""

import logging
import sys
from pathlib import Path

import click

from src import __version__
from src.adapters import create_adapter
from src.engine.aggregator import FindingAggregator
from src.engine.runner import RuleRunner
from src.engine.session import InspectionSession
from src.models import CheckItem
from src.reports.html_reporter import HTMLReporter
from src.reports.json_exporter import JSONExporter
from rules.loader import RuleLoader

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@click.group()
@click.version_option(version=__version__, prog_name="pre-inspect")
def pre_inspect():
    """迎检前自检模拟引擎 - 模拟飞行检查视角，扫描医院多源业务数据"""
    pass


@pre_inspect.command()
@click.option(
    "--rules-dir",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default="rules",
    help="规则文件目录路径",
)
@click.option(
    "--data",
    "data_files",
    multiple=True,
    help="数据文件路径，格式：source_type:file_path（如 HIS:data/his.csv）",
)
@click.option(
    "--data-dir",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    help="数据文件目录（自动识别目录内所有支持的文件）",
)
@click.option(
    "--output",
    type=click.Path(dir_okay=False),
    default="pre_inspection_report.html",
    help="输出报告文件路径",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["html", "json", "all"], case_sensitive=False),
    default="html",
    help="输出格式：html/json/all",
)
@click.option(
    "--dept",
    "department",
    help="按科室过滤（只显示指定科室的发现）",
)
@click.option(
    "--category",
    help="按规则分类过滤",
)
@click.option(
    "--severity",
    type=int,
    help="按严重度过滤（1=提示, 2=警告, 3=严重）",
)
@click.option(
    "--verbose",
    is_flag=True,
    help="开启 DEBUG 级别日志",
)
@click.option(
    "--quiet",
    is_flag=True,
    help="关闭所有日志输出",
)
def run(
    rules_dir: str,
    data_files: tuple,
    data_dir: str | None,
    output: str,
    output_format: str,
    department: str | None,
    category: str | None,
    severity: int | None,
    verbose: bool,
    quiet: bool,
):
    """执行预检扫描"""
    # 配置日志级别
    if quiet:
        logging.getLogger().setLevel(logging.CRITICAL + 1)
    elif verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    # 解析数据文件
    data_files_dict: dict[str, str] = {}

    if data_dir:
        # 自动识别目录内所有支持的文件
        data_dir_path = Path(data_dir)
        for file_path in data_dir_path.iterdir():
            if file_path.is_file():
                try:
                    adapter = create_adapter(str(file_path))
                    source_type = adapter.get_data_source()
                    data_files_dict[source_type] = str(file_path)
                    logger.info(f"自动识别数据文件: {file_path.name} -> {source_type}")
                except ValueError:
                    pass

    for data_file in data_files:
        if ":" in data_file:
            source_type, file_path = data_file.split(":", 1)
            data_files_dict[source_type] = file_path
        else:
            # 无法解析，跳过
            logger.warning(f"无法解析数据文件参数: {data_file}，格式应为 source_type:file_path")
            continue

    if not data_files_dict:
        click.echo("错误: 未提供数据文件，请使用 --data source_type:file_path 或 --data-dir目录", err=True)
        return

    # 创建会话
    session = InspectionSession(rules_dir=rules_dir, data_files=data_files_dict)

    # 加载数据（带进度条，除非 quiet 模式）
    if not quiet:
        click.echo("[cyan]正在加载数据...[/cyan]")
    session.load_data(quiet=quiet)

    # 加载规则
    if not quiet:
        click.echo("[cyan]正在加载规则...[/cyan]")
    rules = session.load_rules()

    if not rules:
        click.echo("错误: 未找到规则文件", err=True)
        return

    # 按科室过滤
    if department:
        if not quiet:
            click.echo(f"[cyan]正在按科室过滤: {department}[/cyan]")
        session.filter_by_department(department)

    #过滤规则
    filtered_rules = rules
    if category:
        filtered_rules = [r for r in filtered_rules if r.category == category]
    if severity:
        filtered_rules = [r for r in filtered_rules if r.severity == severity]

    if not quiet:
        click.echo(f"[cyan]正在执行 {len(filtered_rules)} 条规则...[/cyan]")

    # 执行规则（带进度条，除非 quiet 模式）
    from src.engine.runner import RuleRunner
    runner = RuleRunner()
    findings = runner.run_all_rules(session, filtered_rules, quiet=quiet)

    if not findings:
        click.echo("\n未发现风险点，检查通过！")
        #仍然生成报告（空报告）
        findings = []

    #聚合结果
    aggregator = FindingAggregator(findings)
    summary = aggregator.aggregate()

    # 输出摘要
    click.echo("\n========== 检查结果摘要 ==========")
    click.echo(f"总发现数: {summary.total_findings}")
    click.echo(f"按严重度: 提示={summary.by_severity.get(1, 0)}, 警告={summary.by_severity.get(2, 0)}, 严重={summary.by_severity.get(3, 0)}")
    click.echo(f"涉及科室: {', '.join(sorted(summary.by_department.keys())) if summary.by_department else '无'}")
    click.echo("===================================\n")

    # 生成报告
    report = aggregator.to_report(session)

    if output_format in ["html", "all"]:
        html_output = output if output.endswith(".html") else f"{output}.html"
        template_path = Path("templates") / "report.html"
        if template_path.exists():
            reporter = HTMLReporter(str(template_path))
            if reporter.generate(report, html_output):
                click.echo(f"HTML 报告已生成: {html_output}")
            else:
                click.echo(f"生成 HTML 报告失败", err=True)
        else:
            click.echo(f"警告: 模板文件不存在 ({template_path})，跳过 HTML 报告", err=True)

    if output_format in ["json", "all"]:
        json_output = output if output.endswith(".json") else f"{output}.json"
        exporter = JSONExporter()
        if exporter.export(report, json_output):
            click.echo(f"JSON 报告已生成: {json_output}")
        else:
            click.echo(f"生成 JSON 报告失败", err=True)


@pre_inspect.command("list-rules")
@click.option(
    "--rules-dir",
    type=click.Path(exists=True, file_okay=False, dir_okay=True),
    default="rules",
    help="规则文件目录路径",
)
@click.option(
    "--category",
    help="按规则分类过滤",
)
@click.option(
    "--severity",
    type=int,
    help="按严重度过滤（1=提示, 2=警告, 3=严重）",
)
@click.option(
    "--data-source",
    help="按数据源过滤（HIS/DRG/病案/不良事件）",
)
def list_rules(
    rules_dir: str,
    category: str | None,
    severity: int | None,
    data_source: str | None,
):
    """列出所有已加载的规则"""
    from src.cli_output import console, color_severity, severity_label

    loader = RuleLoader(rules_dir)
    rules = loader.load_all()

    if not rules:
        click.echo("未找到规则文件")
        return

    # 过滤规则
    filtered_rules = rules
    if category:
        filtered_rules = [r for r in filtered_rules if r.category == category]
    if severity:
        filtered_rules = [r for r in filtered_rules if r.severity == severity]

    # 按数据源过滤（从 category 推断）
    if data_source:
        source_keywords = {
            "HIS": ["HIS", "his", "日志"],
            "DRG": ["DRG", "drg", "结算"],
            "病案": ["病案", "EMR", "emr", "首页"],
            "不良事件": ["不良事件", "Adverse", "adverse"],
        }
        keywords = source_keywords.get(data_source, [data_source])
        filtered_rules = [
            r for r in filtered_rules
            if any(kw in r.category or kw in r.name or kw in r.description for kw in keywords)
        ]

    if not filtered_rules:
        click.echo("没有符合条件的规则")
        return

    # 使用 Rich Table 输出
    from rich.table import Table

    table = Table(
        title=f"[bold]规则列表[/bold] (共 {len(filtered_rules)} 条)",
        show_header=True,
        header_style="bold cyan",
        box=None,
    )
    table.add_column("规则ID", style="cyan", width=12)
    table.add_column("规则名称", width=30)
    table.add_column("分类", width=15)
    table.add_column("严重度", width=8)
    table.add_column("数据源", width=10)
    table.add_column("条件数", width=6, justify="right")

    # 推断数据源
    def infer_data_source(rule):
        text = f"{rule.name} {rule.category} {rule.description}"
        if any(k in text for k in ["HIS", "his", "日志"]):
            return "HIS"
        elif any(k in text for k in ["DRG", "drg", "结算"]):
            return "DRG"
        elif any(k in text for k in ["病案", "EMR", "emr", "首页"]):
            return "病案"
        elif any(k in text for k in ["不良事件", "Adverse", "adverse"]):
            return "不良事件"
        return "通用"

    for rule in filtered_rules:
        color = color_severity(rule.severity)
        label = severity_label(rule.severity)
        ds = infer_data_source(rule)

        table.add_row(
            f"[{color}]{rule.id}[/{color}]",
            rule.name[:28],
            rule.category[:13],
            f"[{color}]{label}[/{color}]",
            ds,
            str(len(rule.conditions)),
        )

    console.print(table)

    # 统计信息
    categories: set = set()
    severities: dict[int, int] = {1: 0, 2: 0, 3: 0}
    data_sources: dict[str, int] = {}
    for rule in filtered_rules:
        categories.add(rule.category)
        severities[rule.severity] += 1
        ds = infer_data_source(rule)
        data_sources[ds] = data_sources.get(ds, 0) + 1

    from rich.table import Table as StatsTable
    stats_table = StatsTable(box=None, show_header=False)
    stats_table.add_column("指标", style="cyan", width=15)
    stats_table.add_column("数值", style="white")

    stats_table.add_row("规则总数", str(len(filtered_rules)))
    stats_table.add_row("分类数", str(len(categories)))
    stats_table.add_row(
        "严重度分布",
        f"[green]提示={severities[1]}[/green]  "
        f"[yellow]警告={severities[2]}[/yellow]  "
        f"[red]严重={severities[3]}[/red]",
    )
    ds_str = "  ".join(f"{k}={v}" for k, v in sorted(data_sources.items()))
    stats_table.add_row("数据源分布", ds_str)

    console.print()
    console.print(stats_table)


@pre_inspect.command("list-departments")
@click.option(
    "--input",
    "input_path",
    type=click.Path(exists=True, dir_okay=False),
    required=True,
    help="输入报告文件路径（JSON 格式）",
)
def list_departments(input_path: str):
    """列出报告中涉及的所有科室及其风险统计"""
    from src.cli_output import console, color_severity

    # 加载 JSON 报告
    try:
        report_dict = JSONExporter.load_json_report(input_path)
    except FileNotFoundError:
        click.echo(f"错误: 文件不存在 {input_path}", err=True)
        return
    except Exception as e:
        click.echo(f"错误: 无法解析报告文件 {e}", err=True)
        return

    findings = report_dict.get("findings", [])
    summary = report_dict.get("summary", {})

    if not findings:
        click.echo("报告中没有发现")
        return

    # 按科室聚合
    from collections import defaultdict
    dept_stats: dict[str, dict] = defaultdict(lambda: {"count": 0, "severity_sum": 0, "severities": defaultdict(int)})

    for finding in findings:
        dept = finding.get("department", "未知")
        if not dept:
            dept = "未分类"
        # 可能有多科室，用逗号分隔
        depts = [d.strip() for d in dept.split(",")]
        severity = finding.get("severity", 1)
        for d in depts:
            if d:
                dept_stats[d]["count"] += 1
                dept_stats[d]["severity_sum"] += severity
                dept_stats[d]["severities"][severity] += 1

    # 按风险值排序
    sorted_depts = sorted(
        dept_stats.items(),
        key=lambda x: (x[1]["severity_sum"], x[1]["count"]),
        reverse=True,
    )

    # 使用 Rich Table 输出
    from rich.table import Table

    table = Table(
        title="[bold]科室风险统计[/bold]",
        show_header=True,
        header_style="bold cyan",
        box=None,
    )
    table.add_column("科室", style="cyan", width=20)
    table.add_column("发现数", width=10, justify="right")
    table.add_column("风险值", width=10, justify="right")
    table.add_column("严重", width=8, justify="right")
    table.add_column("警告", width=8, justify="right")
    table.add_column("提示", width=8, justify="right")
    table.add_column("风险等级", width=12)

    for dept_name, stats in sorted_depts:
        severity_sum = stats["severity_sum"]
        count = stats["count"]
        # 计算风险等级：高风险(红色)/中风险(黄色)/低风险(绿色)
        if severity_sum >= count * 2:
            risk_level = "[red]高风险[/red]"
            risk_color = "red"
        elif severity_sum >= count:
            risk_level = "[yellow]中风险[/yellow]"
            risk_color = "yellow"
        else:
            risk_level = "[green]低风险[/green]"
            risk_color = "green"

        table.add_row(
            dept_name,
            str(count),
            str(severity_sum),
            str(stats["severities"].get(3, 0)),
            str(stats["severities"].get(2, 0)),
            str(stats["severities"].get(1, 0)),
            risk_level,
        )

    console.print(table)

    # 统计摘要
    from rich.table import Table as StatsTable
    total_depts = len(dept_stats)
    total_findings = sum(s["count"] for s in dept_stats.values())
    if total_depts > 0:
        threshold = total_findings // total_depts * 2
        high_risk_count = sum(1 for _, s in sorted_depts if s["severity_sum"] >= threshold)
    else:
        high_risk_count = 0

    stats_table = StatsTable(box=None, show_header=False)
    stats_table.add_column("指标", style="cyan", width=15)
    stats_table.add_column("数值", style="white")

    stats_table.add_row("涉及科室数", str(total_depts))
    stats_table.add_row("总发现数", str(total_findings))
    stats_table.add_row("高风险科室", str(high_risk_count))

    console.print()
    console.print(stats_table)


@pre_inspect.command("show-finding")
@click.argument("rule_id", type=str)
@click.option(
    "--input",
    "input_path",
    type=click.Path(exists=True, dir_okay=False),
    required=True,
    help="输入报告文件路径（JSON 格式）",
)
@click.option(
    "--department",
    help="按科室过滤",
)
@click.option(
    "--time-range",
    help="按时间范围过滤（格式：start:end）",
)
def show_finding(
    rule_id: str,
    input_path: str,
    department: str | None,
    time_range: str | None,
):
    """显示指定规则的完整命中详情（匹配的每条证据记录）"""
    from src.cli_output import console, color_severity, severity_label, print_tree

    # 加载 JSON 报告
    try:
        report_dict = JSONExporter.load_json_report(input_path)
    except FileNotFoundError:
        click.echo(f"错误: 文件不存在 {input_path}", err=True)
        return
    except Exception as e:
        click.echo(f"错误: 无法解析报告文件 {e}", err=True)
        return

    findings = report_dict.get("findings", [])

    # 按规则ID过滤
    rule_findings = [f for f in findings if f.get("rule_id") == rule_id]

    if not rule_findings:
        click.echo(f"未找到规则 {rule_id} 的命中记录")
        return

    # 按科室过滤
    if department:
        rule_findings = [
            f for f in rule_findings
            if department.lower() in (f.get("department") or "").lower()
        ]

    if not rule_findings:
        click.echo(f"在科室 {department} 下未找到规则 {rule_id} 的命中记录")
        return

    # 按时间范围过滤
    if time_range and ":" in time_range:
        start_time, end_time = time_range.split(":", 1)
        filtered_findings = []
        for f in rule_findings:
            f_time_range = f.get("time_range", "")
            if f_time_range:
                # 简单判断：如果时间范围包含在指定范围内
                if start_time <= f_time_range <= end_time:
                    filtered_findings.append(f)
            else:
                filtered_findings.append(f)
        rule_findings = filtered_findings

    # 构建 Finding 对象列表用于 print_tree
    from src.models import Finding

    finding_objects = [
        Finding(
            rule_id=f["rule_id"],
            severity=f["severity"],
            message=f["message"],
            evidence=f.get("evidence", {}),
            department=f.get("department", ""),
            time_range=f.get("time_range", ""),
            matched_items=f.get("matched_items", []),
        )
        for f in rule_findings
    ]

    # 显示规则标题
    first_finding = finding_objects[0]
    severity = first_finding.severity
    color = color_severity(severity)
    label = severity_label(severity)

    click.echo("")
    console.print(
        f"[bold cyan]规则详情:[/bold cyan] [{color}]{first_finding.rule_id}[/{color}] - {first_finding.message}"
    )
    console.print(f"[{color}]{label}[/{color}] | 科室: {first_finding.department or '未分类'} | "
                  f"命中数: {len(first_finding.matched_items)}")
    click.echo("")

    # 使用 Rich Tree 显示匹配详情
    print_tree(finding_objects, rule_id=rule_id)


@pre_inspect.command()
@click.option(
    "--input",
    "input_path",
    type=click.Path(exists=True, dir_okay=False),
    required=True,
    help="输入报告文件路径（JSON 格式）",
)
@click.option(
    "--output",
    type=click.Path(dir_okay=False),
    help="输出文件路径",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["html", "csv"], case_sensitive=False),
    help="输出格式",
)
def export(
    input_path: str,
    output: str | None,
    output_format: str | None,
):
    """导出报告为其他格式"""
    if not output_format:
        click.echo("错误: 请指定 --format 参数（html/csv）", err=True)
        return

    # 加载 JSON 报告
    try:
        report_dict = JSONExporter.load_json_report(input_path)
    except FileNotFoundError:
        click.echo(f"错误: 文件不存在 {input_path}", err=True)
        return
    except Exception as e:
        click.echo(f"错误: 无法解析报告文件 {e}", err=True)
        return

    if output_format == "html":
        if not output:
            output = input_path.replace(".json", ".html")

        template_path = Path("templates") / "report.html"
        if not template_path.exists():
            click.echo(f"错误: 模板文件不存在 {template_path}", err=True)
            return

        # 构建简化的报告对象用于渲染
        from src.models import PreInspectionReport, Finding

        findings = [
            Finding(
                rule_id=f["rule_id"],
                severity=f["severity"],
                message=f["message"],
                evidence=f.get("evidence", {}),
                department=f.get("department", ""),
                time_range=f.get("time_range", ""),
                matched_items=f.get("matched_items", []),
            )
            for f in report_dict.get("findings", [])
        ]

        report = PreInspectionReport(
            metadata=report_dict.get("metadata", {}),
            run_id=report_dict.get("run_id", ""),
            findings=findings,
            summary=report_dict.get("summary", {}),
            departments=report_dict.get("departments", []),
            timestamp=report_dict.get("timestamp", ""),
        )

        reporter = HTMLReporter(str(template_path))
        if reporter.generate(report, output):
            click.echo(f"HTML 报告已导出: {output}")
        else:
            click.echo("导出 HTML 报告失败", err=True)

    elif output_format == "csv":
        if not output:
            output = input_path.replace(".json", "_findings.csv")

        import csv

        findings = report_dict.get("findings", [])
        if not findings:
            click.echo("报告中没有发现")
            return

        with open(output, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=["rule_id", "severity", "message", "department", "time_range"])
            writer.writeheader()
            for finding in findings:
                writer.writerow({
                    "rule_id": finding.get("rule_id", ""),
                    "severity": finding.get("severity", ""),
                    "message": finding.get("message", ""),
                    "department": finding.get("department", ""),
                    "time_range": finding.get("time_range", ""),
                })

        click.echo(f"CSV 报告已导出: {output}")


if __name__ == "__main__":
    pre_inspect()