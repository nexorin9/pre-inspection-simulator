# 迎检前自检模拟引擎

## 项目标题

pre-inspection-simulator（迎检前自检模拟引擎）

## 背景与问题

飞行检查（飞检）是医院监管的重要手段，但信息科往往在收到检查通知后才仓促准备，错失主动发现和整改风险点的窗口。本项目将飞行检查的「检查视角」逆向工程化为可执行检测规则，扫描医院多源业务数据，模拟检查组视角输出自查报告。

## 核心功能

- **多源数据适配层**：支持 HIS 日志、DRG 结算、病案首页 XML、不良事件 JSON 四种数据源
- **YAML 规则引擎**：基于 YAML 描述的检查规则，支持灵活扩展
- **预检模拟引擎**：Session 会话管理 + RuleRunner规则执行 + FindingAggregator 结果聚合
- **HTML 自查报告**：Jinja2 模板渲染，支持排序、筛选、热力图
- **CLI 交互查询**：Click + Rich 彩色输出，支持 `run`、`list-rules`、`export`、`show-finding` 子命令

## 技术架构

```
pre-inspection-simulator/
├── src/
│   ├── adapters/      # 数据适配器（HIS/DRG/EMR/Adverse）
│   ├── engine/        # 预检引擎（Session/Runner/Aggregator）
│   ├── reports/       # 报告生成器（HTML/JSON）
│   ├── models.py      # 数据模型
│   ├── cli.py         # Click CLI 入口
│   └── cli_output.py  # Rich 彩色输出
├── rules/             # YAML 规则库（*.yaml）
├── templates/         # Jinja2 模板
├── data/              # 示例数据
├── README.md
├── requirements.txt
└── pyproject.toml
```

## 安装说明

```bash
pip install -e .
```

## 使用示例

```bash
# 列出所有规则
pre-inspect list-rules --rules-dir rules/

# 执行预检
pre-inspect run --data-dir data/ --output report.html --format html

# 查看规则命中详情
pre-inspect show-finding DRG_001 --input report.json
```

## 示例数据

项目提供了一套模拟示例数据，位于 `data/` 目录：

| 文件 | 说明 | 记录数 | 覆盖场景 |
|------|------|--------|----------|
| `sample_his_log.csv` | HIS 日志 CSV | ~162条 | 大额退费、非工作时间敏感操作、数据篡改、权限越界、连环操作 |
| `sample_drg.xlsx` | DRG 结算 Excel | 146条 | 分解住院、挂床住院、虚增服务次数、DRG与诊断不匹配、费用超限 |
| `sample_emr.xml` | 病案首页 XML | 100条 | 诊断冲突（妊娠+子宫切除）、入出院时间矛盾、手术遗漏、住院天数异常、诊断数量过多 |
| `sample_adverse_events.json` | 不良事件 JSON | 80条 | 超时上报（>24h/48h）、患者死亡漏报、重复上报、等级错报 |

使用示例数据可直接运行演示：

```bash
# 使用示例数据运行预检
pre-inspect run --data-dir data/ --output data/sample_report.html --format html

# 查看生成的示例报告
pre-inspect show-finding DRG_001 --input data/sample_report.json
```

## 输出说明

- **HTML 报告**：风险总分、科室分布、严重度分布、明细表、整改建议
- **JSON 报告**：完整报告对象，便于程序二次处理

## 命令参考

### pre-inspect run
```bash
pre-inspect run --data-dir data/ --output report.html --format html
```
| 参数 | 说明 | 默认值 |
|------|------|--------|
| `--data-dir` | 数据目录路径 | 必填 |
| `--output` | 输出报告路径 | 必填 |
| `--format` | 输出格式(html/json/all) | html |
| `--rules-dir` | 规则目录 | rules/ |
| `--department` | 按科室过滤 | 全部 |
| `--category` | 按规则分类过滤 | 全部 |
| `--severity` | 按严重度过滤(1-3) | 全部 |

### pre-inspect list-rules
```bash
pre-inspect list-rules --rules-dir rules/
```
| 参数 | 说明 |
|------|------|
| `--category` | 按分类过滤 |
| `--severity` | 按严重度过滤 |
| `--data-source` | 按数据源过滤(HIS/DRG/病案/不良事件) |

### pre-inspect show-finding
```bash
pre-inspect show-finding DRG_001 --input report.json
```
| 参数 | 说明 |
|------|------|
| `rule_id` | 规则ID(如 DRG_001) | 必填 |
| `--input` | JSON报告路径 | 必填 |
| `--department` | 按科室过滤 | 全部 |
| `--time-range` | 时间范围过滤 | 全部 |

### pre-inspect export
```bash
pre-inspect export --input report.json --output report.html
```

## 规则编写指南

规则文件位于 `rules/` 目录，使用 YAML 格式。示例：

```yaml
version: "1.0"
metadata:
  author: "信息科"
  description: "DRG结算违规检测规则集"
rules:
  - id: "DRG_001"
    name: "分解住院检测"
    category: "DRG结算"
    description: "同一患者同诊断7天内再次入院"
    severity: 3
    data_source: "DRG"
    tags: ["重点监控", "飞检必查"]
    conditions:
      - field: "patient_id"
        operator: "eq"
        value: "{{patient_id}}"
      - field: "diagnosis_main"
        operator: "eq"
        value: "{{diagnosis_main}}"
      - field: "readmission_days"
        operator: "lte"
        value: 7
```

**操作符说明**：eq(等于)、gt(大于)、lt(小于)、gte(大于等于)、lte(小于等于)、in(包含)、contains(字符串包含)、regex(正则匹配)

**severity等级**：1=提示(绿色)、2=警告(黄色)、3=严重(红色)

## 常见问题

**Q: 规则数量不足？**
检查 `rules/` 目录下 `.yaml` 文件是否语法正确，参考上方的规则编写指南。

**Q: 数据无法加载？**
确认数据文件格式与扩展名匹配（CSV→HIS、XLSX→DRG、XML→EMR、JSON→不良事件）。

**Q: 无发现结果？**
这表示数据未触发任何规则，不代表没有问题——可能需要检查规则 conditions 配置是否匹配数据字段。

**Q: 如何添加自定义规则？**
在 `rules/` 目录下创建新的 `.yaml` 文件，按规则编写指南格式定义即可。

## 技术栈

Python + Click + Rich + PyYAML + Jinja2 + openpyxl

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |