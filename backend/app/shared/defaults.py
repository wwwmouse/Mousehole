# 模块职责：Chat 与 Execution 共用的显式模型默认值（温度、最大 token）。
# 这些值必须与前端默认值保持一致，避免“未设置”变成供应商私有默认。

"""Explicit model defaults shared by chat and execution.

Keep these in sync with the frontend composer defaults so "unset" never means
"provider-defined and invisible".
"""
from __future__ import annotations

DEFAULT_TEMPERATURE = 0.7
DEFAULT_MAX_TOKENS = 4096
