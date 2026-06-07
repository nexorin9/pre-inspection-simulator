"""YAML 规则 Schema 定义 - Pydantic 模型"""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class Condition(BaseModel):
    """单条规则条件"""
    field: str = Field(..., description="字段名，支持嵌套字段如 patient.diagnosis")
    operator: str = Field(..., description="操作符: eq/gt/lt/gte/lte/in/contains/regex")
    value: str | int | float | bool | list = Field(..., description="比较值")
    logic: Optional[str] = Field(default="and", description="逻辑组合: and/or")

    @field_validator("operator")
    @classmethod
    def validate_operator(cls, v: str) -> str:
        allowed = {"eq", "gt", "lt", "gte", "lte", "in", "contains", "regex"}
        if v not in allowed:
            raise ValueError(f"操作符必须为 {allowed}之一")
        return v

    @field_validator("logic")
    @classmethod
    def validate_logic(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in {"and", "or"}:
            raise ValueError("logic 必须为 and 或 or")
        return v


class Rule(BaseModel):
    """单条检查规则"""
    id: str = Field(..., description="规则唯一标识，如 DRG_001")
    name: str = Field(..., description="规则名称")
    category: str = Field(..., description="规则分类，如 DRG结算/病案首页/不良事件")
    description: str = Field(..., description="规则详细描述")
    severity: int = Field(..., ge=1, le=3, description="严重度: 1提示/2警告/3严重")
    data_source: str = Field(..., description="数据源类型: HIS/DRG/病案/不良事件")
    conditions: list[Condition] = Field(..., description="条件列表")
    tags: list[str] = Field(default_factory=list, description="标签列表")
    enabled: bool = Field(default=True, description="是否启用")

    @field_validator("data_source")
    @classmethod
    def validate_data_source(cls, v: str) -> str:
        allowed = {"HIS", "DRG", "病案", "不良事件"}
        if v not in allowed:
            raise ValueError(f"data_source 必须为 {allowed} 之一")
        return v


class RuleFile(BaseModel):
    """规则文件模型"""
    version: str = Field(default="1.0", description="规则文件版本")
    metadata: dict[str, str] = Field(default_factory=dict, description="元数据")
    rules: list[Rule] = Field(..., description="规则列表")


def validate_rule_dict(data: dict) -> tuple[bool, str]:
    """
    校验规则字典是否合法
    Returns: (is_valid, error_message)
    """
    try:
        RuleFile(**data)
        return True, ""
    except Exception as e:
        return False, str(e)


def load_schema():
    """返回 Pydantic 模型类供外部使用"""
    return {
        "RuleFile": RuleFile,
        "Rule": Rule,
        "Condition": Condition,
    }