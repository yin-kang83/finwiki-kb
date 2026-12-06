# -*- coding: utf-8 -*-
"""schema.sql 必须随包发布。

回归：此前 schema.sql 放在仓库根，代码用 parents[2] 定位它。
源码布局下 parents[2] 恰好是仓库根，能找到；但构建 wheel 后
site-packages/finwiki_kb/graph/store.py 的 parents[2] 指向 site-packages，
schema.sql 根本没被打进包里 —— 装完控制台脚本建库即失败。
"""
from __future__ import annotations

import pathlib

import finwiki_kb
from finwiki_kb.graph import store


def test_schema_file_lives_inside_the_package():
    package_dir = pathlib.Path(finwiki_kb.__file__).resolve().parent
    assert (package_dir / "schema.sql").is_file()


def test_schema_path_resolves_to_an_existing_file():
    assert store.SCHEMA_PATH.is_file()


def test_init_db_creates_expected_tables(tmp_path):
    conn = store.init_db(tmp_path / "test.db")
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    assert {"nodes", "edges", "evidence", "chunks"} <= tables
