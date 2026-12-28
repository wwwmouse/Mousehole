# 模块职责：为 RAG 生成检索 query；多轮指代时合并上一轮用户问题，通用对比问句自动拆分子查询。
# 对外函数：
# - is_followup(current)：判断当前句是否含指代追问词。
# - build_retrieval_query(current, history)：返回用于 embedding/召回的主问题。
# - build_retrieval_queries(current, history)：对比类多主体问题生成领域无关的子查询列表。
from __future__ import annotations

import re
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

_COMPARISON_CUE_RE = re.compile(
    r"(区别|差异|不同|对比|比较|异同|优缺点|优劣|相比|\bvs\.?\b|\bversus\b)",
    re.IGNORECASE,
)
_LEADING_FILLER_RE = re.compile(
    r"^(?:请问|帮我|麻烦|请)?(?:对比一下|比较一下|分析一下|介绍一下|对比|比较|分析|总结|说明|关于)?\s*"
)
_SUBJECT_SPLIT_RE = re.compile(
    r"\s*(?:以及|和|与|跟|同|、|\bvs\.?\b|\bversus\b|\band\b)\s*",
    re.IGNORECASE,
)
_TRAILING_QUESTION_RE = re.compile(
    r"(?:之间)?(?:有(?:什么|哪些|何))?"
    r"(?:主要|核心|最大)?(?:区别|差异|不同|异同|优缺点|优劣|对比|比较)?"
    r"(?:在哪里|在哪|是什么|有哪些|吗|呢)?[\s？?。！!；;：:]*$"
)
_MAX_COMPARISON_SUBJECTS = 4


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


def _clean_subject(raw: str) -> str:
    cleaned = _LEADING_FILLER_RE.sub("", raw.strip())
    cleaned = cleaned.strip(" \t\r\n，,、：:？?。！!\"'“”‘’()（）")
    return cleaned


def _extract_comparison_subqueries(base: str) -> list[str]:
    """对领域无关的对比问句拆分主体子查询，避免单一向量只偏向其中一个对象。"""
    if not _COMPARISON_CUE_RE.search(base):
        return []

    # 优先处理最常见的「A 和 B 的 <对比维度> 有什么区别」句式
    focus_line = base.splitlines()[-1].strip()
    subject_clause = focus_line
    aspect = ""
    if "的" in focus_line:
        left, right = focus_line.split("的", 1)
        if _SUBJECT_SPLIT_RE.search(left):
            subject_clause = left
            aspect = _TRAILING_QUESTION_RE.sub("", right.strip()).strip(
                " \t\r\n，,：:？?。！!"
            )
    if not aspect:
        # 退化句式：「对比 A 和 B」「A vs B 索引性能对比」
        cue_match = _COMPARISON_CUE_RE.search(focus_line)
        if cue_match and not _SUBJECT_SPLIT_RE.search(subject_clause):
            subject_clause = focus_line
        subject_clause = _TRAILING_QUESTION_RE.sub("", subject_clause).strip()

    raw_parts = _SUBJECT_SPLIT_RE.split(subject_clause)
    subjects: list[str] = []
    for part in raw_parts:
        candidate = _clean_subject(part)
        if not candidate or len(candidate) > 32:
            continue
        if candidate not in subjects:
            subjects.append(candidate)
        if len(subjects) >= _MAX_COMPARISON_SUBJECTS:
            break

    if len(subjects) < 2:
        return []

    return [f"{subject} {aspect}".strip() for subject in subjects]


_CONDITIONAL_MULTIHOP_RE = re.compile(
    r"^(?:如果|若|假如|当)\s*(.{4,48}?)\s*[，,]\s*(.{4,48}?)(?:吗|呢|？|\?)*$"
)
_ENUMERATION_CUE_RE = re.compile(r"(分别|各自|依次)")
_ENUM_TAIL_QUANTIFIER_RE = re.compile(
    r"(?:这|那)?[两二三四五六七八九十\d]+(?:个|项|类|种|门|位|家|所|套|份)[\u4e00-\u9fff]{0,4}$"
)
_ENUM_TRAILING_RE = re.compile(
    r"(?:分别|各自|依次)?(?:是|为|有)?(?:什么|多少|哪些|哪几个|如何|吗|呢)?[\s？?。！!；;：:]*$"
)


_ENUM_SOFT_CONJ_RE = re.compile(r"(?:\s*以及\s*|\s+(?:和|与|跟|同|\band\b)\s+)", re.IGNORECASE)


def _split_enum_subjects(subject_clause: str) -> list[str]:
    if "、" in subject_clause:
        parts = subject_clause.split("、")
        expanded: list[str] = []
        for idx, part in enumerate(parts):
            if idx == len(parts) - 1:
                expanded.extend(_ENUM_SOFT_CONJ_RE.split(part))
            else:
                expanded.append(part)
        return expanded
    return _SUBJECT_SPLIT_RE.split(subject_clause)


def _extract_enumeration_subqueries(base: str) -> list[str]:
    """拆分通用并列枚举问句（如「A、B、C 的 <属性> 分别是多少」），防止单 query 挤占某一项。"""
    focus_line = base.splitlines()[-1].strip()
    cue_match = _ENUMERATION_CUE_RE.search(focus_line)
    if not cue_match or not _SUBJECT_SPLIT_RE.search(focus_line[: cue_match.start()]):
        return []

    prefix = focus_line[: cue_match.start()].strip()
    suffix = focus_line[cue_match.end() :].strip()

    # 优先在最后一个分隔符之后的「的」处切分主体与待查属性
    last_sep_end = 0
    for sep_match in _SUBJECT_SPLIT_RE.finditer(prefix):
        last_sep_end = sep_match.end()

    de_pos = prefix.find("的", last_sep_end)
    if de_pos != -1:
        subject_clause = prefix[:de_pos]
        aspect_raw = prefix[de_pos + 1 :]
        aspect = _ENUM_TRAILING_RE.sub("", aspect_raw.strip()).strip(" \t\r\n，,：:？?。！!")
    else:
        subject_clause = prefix
        aspect = _ENUM_TRAILING_RE.sub("", suffix).strip(" \t\r\n，,：:？?。！!")

    raw_parts = _split_enum_subjects(subject_clause)
    subjects: list[str] = []
    for idx, part in enumerate(raw_parts):
        cleaned = _clean_subject(part)
        if idx == len(raw_parts) - 1:
            stripped = _ENUM_TAIL_QUANTIFIER_RE.sub("", cleaned).strip()
            if stripped:
                cleaned = stripped
        if not cleaned or len(cleaned) > 32:
            continue
        if cleaned not in subjects:
            subjects.append(cleaned)
        if len(subjects) >= _MAX_COMPARISON_SUBJECTS:
            break

    if len(subjects) < 2:
        return []

    return [f"{subject} {aspect}".strip() for subject in subjects]


def _extract_conditional_subqueries(base: str) -> list[str]:
    """拆分通用条件复合问句（如「如果 A，那么 B 吗」），均衡多跳召回。"""
    focus_line = base.splitlines()[-1].strip()
    match = _CONDITIONAL_MULTIHOP_RE.match(focus_line)
    if not match:
        return []
    cond = match.group(1).strip(" \t\r\n，,：:；;")
    conseq = match.group(2).strip(" \t\r\n，,：:？?。！!;；")
    if len(cond) < 4 or len(conseq) < 4:
        return []
    return [cond, conseq]


def build_retrieval_queries(current: str, history: list[Any]) -> list[str]:
    """生成检索 query 列表；对比、并列枚举与条件复合问句自动拆分为多条平衡子查询。"""
    base = build_retrieval_query(current, history)
    if not base:
        return []
    subqueries = _extract_comparison_subqueries(base)
    if not subqueries:
        subqueries = _extract_enumeration_subqueries(base)
    if not subqueries:
        subqueries = _extract_conditional_subqueries(base)
    if not subqueries:
        return [base]
    return list(dict.fromkeys([base, *subqueries]))
