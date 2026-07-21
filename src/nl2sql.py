import json
import os
from dataclasses import dataclass

import anthropic
import pandas as pd
import streamlit as st
from groq import Groq

ANTHROPIC_MODEL = "claude-opus-4-8"
DEFAULT_GROQ_MODEL = "llama-3.3-70b-versatile"

_SQL_JSON_SCHEMA = {
    "type": "object",
    "properties": {"sql": {"type": "string"}},
    "required": ["sql"],
    "additionalProperties": False,
}

_INTERPRETATION_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "chart_type": {
            "type": "string",
            "enum": ["bar", "line", "scatter", "pie", "table"],
        },
        "x": {"type": ["string", "null"]},
        "y": {"type": ["string", "null"]},
        "series": {"type": ["string", "null"]},
        "insight": {"type": "string"},
    },
    "required": ["chart_type", "x", "y", "series", "insight"],
    "additionalProperties": False,
}


@dataclass
class LLMConfig:
    provider: str  # "anthropic" or "groq"
    api_key: str
    model: str


def get_llm_config() -> LLMConfig:
    provider = st.session_state.get("llm_provider", "anthropic")
    if provider == "groq":
        api_key = st.session_state.get("groq_api_key") or os.environ.get("GROQ_API_KEY")
        model = st.session_state.get("groq_model") or os.environ.get(
            "GROQ_MODEL", DEFAULT_GROQ_MODEL
        )
    else:
        provider = "anthropic"
        api_key = st.session_state.get("anthropic_api_key") or os.environ.get(
            "ANTHROPIC_API_KEY"
        )
        model = ANTHROPIC_MODEL

    if not api_key:
        raise RuntimeError(f"No API key configured for provider '{provider}'.")
    return LLMConfig(provider=provider, api_key=api_key, model=model)


def _schema_context(
    schemas: dict[str, list[tuple[str, str]]], samples: dict[str, pd.DataFrame]
) -> str:
    parts = []
    for table_name, columns in schemas.items():
        col_lines = "\n".join(f"  - {name} ({dtype})" for name, dtype in columns)
        sample_df = samples.get(table_name)
        sample_text = ""
        if sample_df is not None and not sample_df.empty:
            sample_text = f"\nSample rows:\n{sample_df.head(3).to_csv(index=False)}"
        parts.append(f"Table: {table_name}\nColumns:\n{col_lines}{sample_text}")
    return "\n\n".join(parts)


def _complete_json_anthropic(config: LLMConfig, system: str, user: str, schema: dict) -> dict:
    client = anthropic.Anthropic(api_key=config.api_key)
    response = client.messages.create(
        model=config.model,
        max_tokens=1024,
        output_config={"format": {"type": "json_schema", "schema": schema}},
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    for block in response.content:
        if block.type == "text":
            return json.loads(block.text)
    raise ValueError("No text content in model response.")


def _complete_json_groq(config: LLMConfig, system: str, user: str, schema: dict) -> dict:
    client = Groq(api_key=config.api_key)
    schema_hint = json.dumps(schema)
    response = client.chat.completions.create(
        model=config.model,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {
                "role": "system",
                "content": (
                    f"{system}\n\nRespond with ONLY a JSON object matching this JSON "
                    f"schema, with no markdown fences and no extra text: {schema_hint}"
                ),
            },
            {"role": "user", "content": user},
        ],
    )
    text = response.choices[0].message.content
    return json.loads(text)


def _complete_json(config: LLMConfig, system: str, user: str, schema: dict) -> dict:
    if config.provider == "groq":
        return _complete_json_groq(config, system, user, schema)
    return _complete_json_anthropic(config, system, user, schema)


def generate_sql(
    config: LLMConfig,
    question: str,
    schemas: dict[str, list[tuple[str, str]]],
    samples: dict[str, pd.DataFrame],
) -> str:
    context = _schema_context(schemas, samples)
    system = (
        "You are a data analyst that writes DuckDB SQL. Given table schemas and a "
        "question in plain English, write a single read-only SELECT (or WITH) "
        "statement that answers the question using DuckDB SQL syntax. Only reference "
        "the tables and columns given. Do not invent columns. Return only the SQL, "
        "no explanation."
    )
    user = f"Tables:\n\n{context}\n\nQuestion: {question}"
    return _complete_json(config, system, user, _SQL_JSON_SCHEMA)["sql"]


def fix_sql(
    config: LLMConfig,
    question: str,
    schemas: dict[str, list[tuple[str, str]]],
    samples: dict[str, pd.DataFrame],
    bad_sql: str,
    error: str,
) -> str:
    context = _schema_context(schemas, samples)
    system = (
        "You are a data analyst that writes DuckDB SQL. A previous SQL query failed "
        "to execute against DuckDB. Given the table schemas, the original question, "
        "the failed SQL, and the error message, write a corrected single read-only "
        "SELECT (or WITH) statement using DuckDB SQL syntax. Return only the SQL."
    )
    user = (
        f"Tables:\n\n{context}\n\nQuestion: {question}\n\n"
        f"Failed SQL:\n{bad_sql}\n\nError:\n{error}"
    )
    return _complete_json(config, system, user, _SQL_JSON_SCHEMA)["sql"]


def interpret_result(config: LLMConfig, question: str, result_df: pd.DataFrame) -> dict:
    preview = result_df.head(20)
    dtypes = ", ".join(f"{col} ({dtype})" for col, dtype in result_df.dtypes.items())
    system = (
        "You are a data analyst. Given a question and a query result, choose the best "
        "chart type (bar, line, scatter, pie, or table) and which columns to use for "
        "x/y/series, then write a short (2-4 sentence) insight that answers the "
        "question using the actual numbers in the result. If the result isn't suited "
        "to a chart (e.g. a single value, or no clear axes), use chart_type 'table' "
        "and set x/y/series to null. Only reference column names that exist in the "
        "result."
    )
    user = (
        f"Question: {question}\n\nResult columns and types: {dtypes}\n\n"
        f"Result preview (CSV):\n{preview.to_csv(index=False)}"
    )
    try:
        return _complete_json(config, system, user, _INTERPRETATION_JSON_SCHEMA)
    except (ValueError, json.JSONDecodeError):
        return {
            "chart_type": "table",
            "x": None,
            "y": None,
            "series": None,
            "insight": "Here are the results of your query.",
        }
