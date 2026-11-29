"""RAG query rewrite tests."""

from __future__ import annotations

from types import SimpleNamespace

from app.modules.rag.query import (
    build_retrieval_queries,
    build_retrieval_query,
    is_followup,
)


def _message(role: str, content: str):
    return SimpleNamespace(role=role, content=content)


def test_followup_includes_previous_user_question() -> None:
    history = [
        _message("user", "网络工程专业的培养目标是什么？"),
        _message("assistant", "……"),
    ]
    assert is_followup("那它的毕业要求呢？")
    assert build_retrieval_query("那它的毕业要求呢？", history).startswith(
        "网络工程专业的培养目标是什么？"
    )


def test_standalone_question_is_not_rewritten() -> None:
    history = [_message("user", "网络工程专业的培养目标是什么？")]
    assert not is_followup("软件工程的毕业要求 8.3 是什么？")
    assert build_retrieval_query(
        "软件工程的毕业要求 8.3 是什么？", history
    ) == "软件工程的毕业要求 8.3 是什么？"


def test_multiple_majors_generate_multiple_queries() -> None:
    queries = build_retrieval_queries(
        "网络工程和大数据专业的自然科学基础有什么区别？", []
    )
    assert len(queries) >= 2
    assert any("网络工程" in query for query in queries)
    assert any("大数据" in query for query in queries)
