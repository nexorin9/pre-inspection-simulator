# Pre-Inspection Simulator Engine

## Project Title

pre-inspection-simulator (Pre-Inspection Self-Check Simulation Engine)

## Background & Problem

Unannounced inspections (飞检) are an important means of hospital supervision, but IT departments often scramble to prepare only after receiving inspection notices, missing the window to proactively discover and rectify risk points. This project reverse-engineers the "inspection perspective" of unannounced inspections into executable detection rules, scans hospital multi-source business data, and simulates the inspection team's perspective to output self-check reports.

## Core Features

- **Multi-Source Data Adapter Layer**: Supports four data sources: HIS logs, DRG settlements, medical record front-page XML, and adverse event JSON
- **YAML Rule Engine**: Inspection rules described via YAML, supporting flexible extension
- **Pre-Inspection Simulation Engine**: Session session management + RuleRunner rule execution + FindingAggregator result aggregation
- **HTML Self-Check Report**: Jinja2 template rendering, supporting sorting, filtering, and heatmaps
- **CLI Interactive Query**: Click + Rich colored output, supporting `run`, `list-rules`, `export`, `show-finding` subcommands

## Technical Architecture

```
pre-inspection-simulator/
├── src/
│   ├── adapters/      # Data adapters (HIS/DRG/EMR/Adverse)
│   ├── engine/        # Pre-inspection engine (Session/Runner/Aggregator)
│   ├── reports/       # Report generators (HTML/JSON)
│   ├── models.py      # Data models
│   ├── cli.py         # Click CLI entry point
│   └── cli_output.py  # Rich colored output
├── rules/             # YAML rule library (*.yaml)
├── templates/         # Jinja2 templates
├── data/              # Sample data
├── README.md
├── requirements.txt
└── pyproject.toml
```

## Installation

```bash
pip install -e .
```

## Usage Examples

```bash
# List all rules
pre-inspect list-rules --rules-dir rules/

# Run pre-inspection
pre-inspect run --data-dir data/ --output report.html --format html

# View rule hit details
pre-inspect show-finding DRG_001 --input report.json
```

## Sample Data

The project provides a set of simulated sample data in the `data/` directory:

| File | Description | Records | Covered Scenarios |
|------|-------------|--------|-------------------|
| `sample_his_log.csv` | HIS log CSV | ~162 records | Large refunds, non-business hours sensitive operations, data tampering, permission override, chain operations |
| `sample_drg.xlsx` | DRG settlement Excel | 146 records | Decomposed hospitalization, ghost bed hospitalization, inflated service counts, DRG-diagnosis mismatch, cost overrun |
| `sample_emr.xml` | Medical record front-page XML | 100 records | Diagnostic conflicts (pregnancy + hysterectomy), admission/discharge time contradictions, missing surgery, abnormal hospitalization days, excessive diagnoses |
| `sample_adverse_events.json` | Adverse event JSON | 80 records | Late reporting (>24h/48h), missed patient death reports, duplicate reports, incorrect severity level |

You can run the demo directly using the sample data:

```bash
# Run pre-inspection with sample data
pre-inspect run --data-dir data/ --output data/sample_report.html --format html

# View generated sample report
pre-inspect show-finding DRG_001 --input data/sample_report.json
```

## Output Description

- **HTML Report**: Total risk score, department distribution, severity distribution, detail table, rectification suggestions
- **JSON Report**: Complete report object, facilitating programmatic post-processing

## Command Reference

### pre-inspect run
```bash
pre-inspect run --data-dir data/ --output report.html --format html
```
| Parameter | Description | Default |
|-----------|-------------|---------|
| `--data-dir` | Data directory path | Required |
| `--output` | Output report path | Required |
| `--format` | Output format (html/json/all) | html |
| `--rules-dir` | Rules directory | rules/ |
| `--department` | Filter by department | All |
| `--category` | Filter by rule category | All |
| `--severity` | Filter by severity (1-3) | All |

### pre-inspect list-rules
```bash
pre-inspect list-rules --rules-dir rules/
```
| Parameter | Description |
|-----------|-------------|
| `--category` | Filter by category |
| `--severity` | Filter by severity |
| `--data-source` | Filter by data source (HIS/DRG/EMR/Adverse) |

### pre-inspect show-finding
```bash
pre-inspect show-finding DRG_001 --input report.json
```
| Parameter | Description |
|-----------|-------------|
| `rule_id` | Rule ID (e.g., DRG_001) | Required |
| `--input` | JSON report path | Required |
| `--department` | Filter by department | All |
| `--time-range` | Filter by time range | All |

### pre-inspect export
```bash
pre-inspect export --input report.json --output report.html
```

## Rule Writing Guide

Rule files are located in the `rules/` directory and use YAML format. Example:

```yaml
version: "1.0"
metadata:
  author: "IT Department"
  description: "DRG Settlement Violation Detection Rules"
rules:
  - id: "DRG_001"
    name: "Decomposed Hospitalization Detection"
    category: "DRG Settlement"
    description: "Same patient readmitted within 7 days for same diagnosis"
    severity: 3
    data_source: "DRG"
    tags: ["Key Monitoring", "Mandatory Unannounced Inspection"]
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

**Operator Description**: eq (equals), gt (greater than), lt (less than), gte (greater than or equal), lte (less than or equal), in (contains), contains (string contains), regex (regex match)

**Severity Levels**: 1=Info (green), 2=Warning (yellow), 3=Critical (red)

## FAQ

**Q: Not enough rules?**
Check if `.yaml` files in the `rules/` directory have correct syntax. Refer to the rule writing guide above.

**Q: Data fails to load?**
Confirm that data file formats match their extensions (CSV→HIS, XLSX→DRG, XML→EMR, JSON→Adverse Events).

**Q: No findings?**
This means the data did not trigger any rules, which does not mean there are no problems - you may need to check if rule conditions are configured to match data fields.

**Q: How to add custom rules?**
Create a new `.yaml` file in the `rules/` directory and define it according to the rule writing guide format.

## Tech Stack

Python + Click + Rich + PyYAML + Jinja2 + openpyxl

---

## Support the Author

If you find this project helpful, feel free to buy me a coffee! ☕

![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| Chain | Address |
|-------|---------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
