# 模块职责：为 RAG 生成检索 query；多轮指代时合并上一轮用户问题。
# 对外函数：
# - build_retrieval_query(current, history)：返回用于 embedding/召回的问题。
from __future__ import annotations

from typing import Any

_FOLLOWUP_MARKERS = (
    "那",
    "那么",
    "这",
    "这个",
    "这些",
    "它",
    "他",
    "该",
    "上述",
    "前面",
    "还有",
    "其中",
    "呢",
    "呢？",
    "呢?",
)

_MAJORS = (
    "计算机科学与技术（卓越计划）",
    "计算机科学与技术",
    "软件工程",
    "网络工程",
    "数据科学与大数据技术",
    "大数据",
)


def _content(item: Any) -> str:
    if isinstance(item, str):
        return item
    return str(getattr(item, "content", "") or "")


def _role(item: Any) -> str:
    if isinstance(item, str):
        return ""
    return str(getattr(item, "role", "") or "")


def is_followup(current: str) -> bool:
    text = current.strip()
    if not text:
        return False
    return any(marker in text for marker in _FOLLOWUP_MARKERS)


def build_retrieval_query(current: str, history: list[Any]) -> str:
    """当前句是追问时，把上一轮用户问题拼进检索 query。

    Chat 历史仍只使用原始用户消息；这里只影响 RAG 检索，不改变对话内容。
    """
    text = current.strip()
    if not text:
        return text
    previous_user = ""
    for item in reversed(history):
        if _role(item) == "user":
            previous_user = _content(item).strip()
            if previous_user:
                break
    if not previous_user or previous_user == text:
        return text
    if not is_followup(text):
        return text
    return f"{previous_user}\n{text}"


def build_retrieval_queries(current: str, history: list[Any]) -> list[str]:
    """多专业问题生成分专业 query，避免一个 query 只偏向一个专业。"""
    base = build_retrieval_query(current, history)
    if not base:
        return []
    majors = [name for name in _MAJORS if name in base]
    # “大数据”是简称；只在没有全称时保留，避免重复。
    if "数据科学与大数据技术" in majors and "大数据" in majors:
        majors.remove("大数据")
    if len(majors) < 2:
        return [base]
    queries = [base]
    for major in majors:
        queries.append(f"{major} 培养方案 课程 学分 学期")
    # 去重但保持顺序。
    return list(dict.fromkeys(queries))
