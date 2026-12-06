"""Read/query helpers for the MVP graph."""
from __future__ import annotations

import sqlite3


def fts_literal(query: str) -> str:
    """把用户输入转成 FTS5 的字面量查询串。

    FTS5 的 MATCH 语法里 " * ( ) : ^ - NEAR AND OR NOT 等都有特殊含义，
    直接把用户输入丢进去，一个普通符号就会让整条查询抛 sqlite3 异常。
    这里按空白切词，每个词用双引号包成短语（短语内的 " 用 "" 转义），
    元字符因此全部按字面量处理。空查询返回空串，调用方直接返回空结果。
    """
    tokens = query.split()
    if not tokens:
        return ""
    return " ".join('"' + token.replace('"', '""') + '"' for token in tokens)


def search_chunks(conn: sqlite3.Connection, query: str, limit: int = 5) -> list[sqlite3.Row]:
    match = fts_literal(query)
    if not match:
        return []
    try:
        return list(
            conn.execute(
                """SELECT chunk_id, text, bm25(chunks_fts) AS rank
                   FROM chunks_fts
                   WHERE chunks_fts MATCH ?
                   ORDER BY rank
                   LIMIT ?""",
                (match, limit),
            )
        )
    except sqlite3.OperationalError:
        # 查询串构不成合法 FTS 查询（例如整串都是不可索引的字符）时返回空结果，
        # 不把 sqlite3 异常抛给调用方。
        return []


def evidence_chain(conn: sqlite3.Connection, claim_id: str) -> list[sqlite3.Row]:
    return list(
        conn.execute(
            """SELECT e.id, e.role, e.kind, e.ref, e.span, e.valid
               FROM evidence e
               JOIN edges ed ON ed.dst = e.id AND ed.type = 'SUPPORTS'
               WHERE ed.src = ?
               ORDER BY e.id""",
            (claim_id,),
        )
    )


def resolve_node_id(conn: sqlite3.Connection, ref: str) -> str | None:
    """把入参解析成库里真实存在的节点 id。

    先按节点 id 精确匹配，再按 label 唯一匹配；解析不到（不存在或不唯一）
    时返回 None。调用方据此返回空结果，不再把入参原样回显。
    """
    ref = (ref or "").strip()
    if not ref:
        return None
    row = conn.execute("SELECT id FROM nodes WHERE id = ?", (ref,)).fetchone()
    if row:
        return row["id"]
    rows = conn.execute("SELECT id FROM nodes WHERE label = ? LIMIT 2", (ref,)).fetchall()
    if len(rows) == 1:
        return rows[0]["id"]
    return None


def dependency_dag(conn: sqlite3.Connection, formula_id: str) -> list[sqlite3.Row]:
    """返回 formula 的依赖闭包（不含 formula 自身）。

    只返回库里真实存在的 DEPENDS_ON 边指向的节点；formula 解析不到时返回空列表。
    """
    root = resolve_node_id(conn, formula_id)
    if root is None:
        return []
    return list(
        conn.execute(
            """WITH RECURSIVE deps(id) AS (
                 SELECT ed.dst FROM edges ed
                 WHERE ed.src = ? AND ed.type = 'DEPENDS_ON'
                 UNION
                 SELECT ed.dst FROM edges ed JOIN deps d ON ed.src = d.id
                 WHERE ed.type = 'DEPENDS_ON'
               )
               SELECT id FROM deps""",
            (root,),
        )
    )


def citations_of(conn: sqlite3.Connection, norm_id: str) -> list[sqlite3.Row]:
    """返回引用了 norm 的节点（引用方节点 id + 标签）。"""
    root = resolve_node_id(conn, norm_id)
    if root is None:
        return []
    return list(
        conn.execute(
            """SELECT ed.src, n.label
               FROM edges ed JOIN nodes n ON n.id = ed.src
               WHERE ed.dst = ? AND ed.type = 'CITES'""",
            (root,),
        )
    )
