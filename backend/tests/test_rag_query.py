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


def test_comparison_queries_work_across_arbitrary_domains() -> None:
    tech = build_retrieval_queries("React 和 Vue 的状态管理机制有什么差异？", [])
    assert len(tech) == 3
    assert any("React" in q and "状态管理机制" in q for q in tech[1:])
    assert any("Vue" in q and "状态管理机制" in q for q in tech[1:])

    vs_case = build_retrieval_queries("PostgreSQL vs MySQL 索引性能对比", [])
    assert len(vs_case) >= 3
    assert any("PostgreSQL" in q for q in vs_case[1:])
    assert any("MySQL" in q for q in vs_case[1:])

    multi = build_retrieval_queries("方案A、方案B 和 方案C 的年度成本对比", [])
    assert len(multi) == 4
    assert any("方案A" in q and "年度成本" in q for q in multi[1:])
    assert any("方案B" in q and "年度成本" in q for q in multi[1:])
    assert any("方案C" in q and "年度成本" in q for q in multi[1:])


def test_enumeration_queries_split_balanced_subqueries() -> None:
    enum_with_quantifier = build_retrieval_queries(
        "方案A、方案B、方案C三个方案的立项编号分别是多少？", []
    )
    assert len(enum_with_quantifier) == 4
    assert enum_with_quantifier[1:] == [
        "方案A 立项编号",
        "方案B 立项编号",
        "方案C 立项编号",
    ]

    enum_without_de = build_retrieval_queries(
        "Redis、Memcached 和 Etcd 分别适合什么场景？", []
    )
    assert len(enum_without_de) == 4
    assert any("Redis" in q and "适合" in q for q in enum_without_de[1:])
    assert any("Memcached" in q and "适合" in q for q in enum_without_de[1:])
    assert any("Etcd" in q and "适合" in q for q in enum_without_de[1:])

    # Plain sentence with enumeration punctuation but no distributive cue must stay single.
    single = build_retrieval_queries("请说明政治、思想、道德三个方面的基本要求", [])
    assert len(single) == 1


def test_query_module_has_no_hardcoded_domain_majors() -> None:
    import inspect

    from app.modules.rag import query as query_mod

    source = inspect.getsource(query_mod)
    assert "软件工程" not in source
    assert "培养方案" not in source
    assert "计算机科学与技术" not in source
