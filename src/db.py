import re

import duckdb
import pandas as pd
import streamlit as st

_FORBIDDEN_KEYWORDS = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "copy",
    "attach",
    "detach",
    "pragma",
    "call",
    "install",
    "load",
    "export",
    "import",
)


def get_connection() -> duckdb.DuckDBPyConnection:
    if "duckdb_con" not in st.session_state:
        st.session_state.duckdb_con = duckdb.connect(database=":memory:")
    return st.session_state.duckdb_con


def sanitize_table_name(name: str) -> str:
    base = re.sub(r"[^0-9a-zA-Z_]+", "_", name.strip().lower()).strip("_")
    if not base:
        base = "table"
    if base[0].isdigit():
        base = f"t_{base}"
    return base


def register_table(con: duckdb.DuckDBPyConnection, name: str, df: pd.DataFrame) -> str:
    table_name = sanitize_table_name(name)
    con.register("_incoming_df", df)
    con.execute(f'CREATE OR REPLACE TABLE "{table_name}" AS SELECT * FROM _incoming_df')
    con.unregister("_incoming_df")
    return table_name


def list_tables_schema(con: duckdb.DuckDBPyConnection) -> dict[str, list[tuple[str, str]]]:
    tables = con.execute("SHOW TABLES").fetchall()
    schema: dict[str, list[tuple[str, str]]] = {}
    for (table_name,) in tables:
        columns = con.execute(f'DESCRIBE "{table_name}"').fetchall()
        schema[table_name] = [(col[0], col[1]) for col in columns]
    return schema


def drop_table(con: duckdb.DuckDBPyConnection, name: str) -> None:
    con.execute(f'DROP TABLE IF EXISTS "{name}"')


def run_safe_query(con: duckdb.DuckDBPyConnection, sql: str) -> pd.DataFrame:
    stripped = sql.strip().rstrip(";").strip()
    if not stripped:
        raise ValueError("Empty SQL query.")

    first_word = stripped.split(None, 1)[0].lower()
    if first_word not in ("select", "with"):
        raise ValueError("Only SELECT/WITH queries are allowed.")

    lowered = stripped.lower()
    for keyword in _FORBIDDEN_KEYWORDS:
        if re.search(rf"\b{keyword}\b", lowered):
            raise ValueError(f"Query contains forbidden keyword: {keyword}")

    return con.execute(stripped).fetchdf()
