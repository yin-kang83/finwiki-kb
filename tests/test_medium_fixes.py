from pathlib import Path

from finwiki_kb.graph import queries, store
from finwiki_kb.ingest import markdown

MD_V1 = """# 租赁准则

## 初始计量

租赁负债应当按照现值进行初始计量。本节依据《租赁准则》执行。

## 后续计量

租赁负债应当按照实际利率法进行后续计量。本节依赖《初始计量》的结论，并参见《租赁准则》。
"""

MD_V2 = MD_V1.replace("## 初始计量", "## 初始计量（修订）")


def _md(tmp_path: Path, body: str) -> Path:
    p = tmp_path / "lease.md"
    p.write_text(body, encoding="utf-8")
    return p


def test_search_metacharacters_do_not_raise(tmp_path):
    conn = store.init_db(tmp_path / "test.db")
    markdown.ingest_markdown(conn, _md(tmp_path, MD_V1))
    for q in ['"', "*", "租赁*", "租赁 NEAR 负债", "租赁 AND 负债", "NOT 租赁",
              "租赁:负债", "租赁(负债)", "租赁'负债", ""]:
        rows = queries.search_chunks(conn, q)
        assert isinstance(rows, list)


def test_search_plain_query_still_matches(tmp_path):
    conn = store.init_db(tmp_path / "test.db")
    markdown.ingest_markdown(conn, _md(tmp_path, MD_V1))
    assert queries.search_chunks(conn, "租赁负债")


def test_deps_does_not_echo_input(tmp_path):
    conn = store.init_db(tmp_path / "test.db")
    markdown.ingest_markdown(conn, _md(tmp_path, MD_V1))
    assert queries.dependency_dag(conn, "不存在的公式") == []


def test_deps_returns_real_dependency(tmp_path):
    conn = store.init_db(tmp_path / "test.db")
    markdown.ingest_markdown(conn, _md(tmp_path, MD_V1))
    deps = queries.dependency_dag(conn, "后续计量")
    assert len(deps) == 1
    assert deps[0]["id"] != "后续计量"


def test_citations_are_written_and_read_back(tmp_path):
    conn = store.init_db(tmp_path / "test.db")
    markdown.ingest_markdown(conn, _md(tmp_path, MD_V1))
    cites = queries.citations_of(conn, "租赁准则")
    assert len(cites) == 2
    assert {r["label"] for r in cites} == {"初始计量", "后续计量"}


def test_retitle_keeps_section_id_and_leaves_no_orphan(tmp_path):
    conn = store.init_db(tmp_path / "test.db")
    p = _md(tmp_path, MD_V1)
    markdown.ingest_markdown(conn, p)
    before = {r["id"] for r in conn.execute("SELECT id FROM nodes WHERE type='Section'")}

    p.write_text(MD_V2, encoding="utf-8")
    markdown.ingest_markdown(conn, p)
    after = {r["id"] for r in conn.execute("SELECT id FROM nodes WHERE type='Section'")}

    assert before == after, "改标题不应产生新的章节节点"
    labels = {r["label"] for r in conn.execute("SELECT label FROM nodes WHERE type='Section'")}
    assert "初始计量" not in labels
    chunk_ids = {r["id"] for r in conn.execute("SELECT id FROM chunks")}
    node_ids = {r["id"] for r in conn.execute("SELECT id FROM nodes")}
    for row in conn.execute("SELECT node_id FROM chunks"):
        assert row["node_id"] in node_ids
    for row in conn.execute("SELECT chunk_id FROM chunks_fts"):
        assert row["chunk_id"] in chunk_ids
