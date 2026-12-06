"""从入库文本里抽取引用(CITES)与依赖(DEPENDS_ON)并写进图。

规则式抽取（与 claims 抽取同一风格，不做语义理解）：
- 引用线索：参见 / 详见 / 引自 / 引用 / 依据 / 根据
- 依赖线索：依赖 / 取决于 / 基于 / 前提是
被引用的标题会解析成图里的节点；解析不到时建一个 id 稳定的 Reference 节点，
这样依赖 DAG 和引用关系都是库里真实存在的数据，而不是查询时回显入参。
"""
from __future__ import annotations

import hashlib
import re
import sqlite3

from ..graph import store

_TITLE = r"[《<]([^》<>]{1,60})[》>]"
CITE_RE = re.compile(r"(?:参见|详见|引自|引用|依据|根据)\s*" + _TITLE)
DEP_RE = re.compile(r"(?:依赖|取决于|基于|前提是)\s*" + _TITLE)


def _id(prefix: str, *parts: str) -> str:
    h = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:10]
    return f"{prefix}-{h}"


def resolve_target(conn: sqlite3.Connection, title: str) -> str:
    """把被引用的标题解析成节点 id：优先命中已有章节/文档，否则建 Reference 节点。"""
    row = conn.execute(
        """SELECT id FROM nodes
           WHERE type IN ('Section','Doc','Norm') AND label = ?
           ORDER BY id LIMIT 1""",
        (title,),
    ).fetchone()
    if row:
        return row["id"]
    ref_id = _id("REF", title)
    store.add_node(conn, ref_id, "Reference", title)
    return ref_id


def extract_refs(conn: sqlite3.Connection, node_id: str, text: str) -> dict:
    """从一段文本里抽出引用与依赖，写成 CITES / DEPENDS_ON 边。"""
    cites = 0
    deps = 0
    for m in CITE_RE.finditer(text):
        store.add_edge(conn, node_id, resolve_target(conn, m.group(1)), "CITES")
        cites += 1
    for m in DEP_RE.finditer(text):
        store.add_edge(conn, node_id, resolve_target(conn, m.group(1)), "DEPENDS_ON")
        deps += 1
    return {"cites": cites, "deps": deps}
