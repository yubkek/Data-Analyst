# AI Data Analyst

Upload CSVs, ask questions in plain English (e.g. "Which products had the highest
profit growth?"), and get back generated SQL, a chart, and a written insight.

## Stack

- **Streamlit** — UI
- **DuckDB** — in-process SQL engine (no server, no account, free)
- **pandas** — CSV cleaning
- **Anthropic Claude API** or **Groq** — natural language → SQL, and result → chart + insight (pick either in the sidebar)
- **Plotly** — charts

This runs entirely locally with no cloud account required beyond an Anthropic API key.

## Setup

```bash
pip install -r requirements.txt
```

Pick a provider in the sidebar (Anthropic or Groq) and set the matching API key
one of three ways:

1. Copy `.env.example` to `.env` and fill in `ANTHROPIC_API_KEY` and/or `GROQ_API_KEY`
2. Export it as an environment variable
3. Paste it into the sidebar field when the app is running

Groq is free-tier friendly and fast; Anthropic (Claude) tends to write more
reliable SQL on complex questions. The Groq model name is also editable in the
sidebar (defaults to `llama-3.3-70b-versatile`) in case Groq retires that model.

## Run

```bash
streamlit run app.py
```

Upload one or more CSVs from the sidebar, then ask a question. Each answer shows
the generated SQL (expandable), a chart, a short insight, and the raw result table.

## How it works

1. CSV upload → cleaned with pandas (column name normalization, whitespace
   stripping, type coercion, dedup) → loaded into a DuckDB table
2. Question + table schema(s) → sent to Claude, which returns a read-only SQL
   query (DuckDB dialect)
3. Query runs against DuckDB; on failure, Claude gets one chance to fix the SQL
   using the error message
4. The result + question go back to Claude, which picks a chart type and axes
   and writes a short insight grounded in the actual numbers
5. Plotly renders the chart; Streamlit renders everything in a running history

## Guardrails

- Only `SELECT` / `WITH` statements are ever executed; anything else (INSERT,
  DROP, ALTER, PRAGMA, etc.) is rejected before it reaches DuckDB
- The API key is never logged or written to disk

## Swapping in Snowflake later

If you later want the original Snowflake/Snowpark/Cortex architecture (e.g. once
you're past the free trial and want managed storage), the swap points are
contained to two modules:

- `src/db.py` — replace the DuckDB connection/query functions with a Snowpark
  session and `session.sql(...)` calls; CSV upload would go to a Snowflake stage
  instead of an in-memory table
- `src/nl2sql.py` — replace the Anthropic calls with `SNOWFLAKE.CORTEX.COMPLETE()`
  or Cortex Analyst against a semantic model

`app.py`, `src/data_cleaning.py`, and `src/charting.py` wouldn't need to change.
