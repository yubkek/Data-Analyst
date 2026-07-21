import os

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from src import charting, db, nl2sql
from src.data_cleaning import clean_dataframe

load_dotenv()

st.set_page_config(page_title="AI Data Analyst", layout="wide")

if "history" not in st.session_state:
    st.session_state.history = []
if "processed_files" not in st.session_state:
    st.session_state.processed_files = {}
if "cleaning_reports" not in st.session_state:
    st.session_state.cleaning_reports = {}

con = db.get_connection()

with st.sidebar:
    st.header("Model")

    provider_label = st.radio(
        "LLM provider", ["Anthropic (Claude)", "Groq"], horizontal=True
    )
    provider = "groq" if provider_label == "Groq" else "anthropic"
    st.session_state.llm_provider = provider

    if provider == "anthropic":
        if not os.environ.get("ANTHROPIC_API_KEY") and not st.session_state.get(
            "anthropic_api_key"
        ):
            key_input = st.text_input("Anthropic API key", type="password")
            if key_input:
                st.session_state.anthropic_api_key = key_input
        else:
            st.caption("Anthropic API key configured.")
    else:
        if not os.environ.get("GROQ_API_KEY") and not st.session_state.get("groq_api_key"):
            key_input = st.text_input("Groq API key", type="password")
            if key_input:
                st.session_state.groq_api_key = key_input
        else:
            st.caption("Groq API key configured.")
        st.session_state.groq_model = st.text_input(
            "Groq model", value=st.session_state.get("groq_model") or nl2sql.DEFAULT_GROQ_MODEL
        )

    st.header("Data")

    uploaded_files = st.file_uploader("Upload CSV files", type=["csv"], accept_multiple_files=True)

    if uploaded_files:
        for uploaded_file in uploaded_files:
            signature = f"{uploaded_file.name}:{uploaded_file.size}"
            if signature in st.session_state.processed_files:
                continue
            raw_df = pd.read_csv(uploaded_file)
            cleaned_df, report = clean_dataframe(raw_df)
            table_name = db.register_table(con, uploaded_file.name.rsplit(".", 1)[0], cleaned_df)
            st.session_state.processed_files[signature] = table_name
            st.session_state.cleaning_reports[table_name] = report

    schemas = db.list_tables_schema(con)
    if schemas:
        st.subheader("Loaded tables")
        for table_name, columns in schemas.items():
            row_count = con.execute(f'SELECT COUNT(*) FROM "{table_name}"').fetchone()[0]
            st.write(f"**{table_name}** — {row_count} rows, {len(columns)} cols")

        if st.button("Clear all data"):
            for table_name in list(schemas.keys()):
                db.drop_table(con, table_name)
            st.session_state.processed_files = {}
            st.session_state.cleaning_reports = {}
            st.session_state.history = []
            st.rerun()

st.title("AI Data Analyst")
st.caption("Upload CSVs, ask questions in plain English, get SQL + charts + insights.")

schemas = db.list_tables_schema(con)

if not schemas:
    st.info("Upload one or more CSV files from the sidebar to get started.")
else:
    with st.expander("Loaded tables — preview & schema", expanded=False):
        for table_name, columns in schemas.items():
            st.markdown(f"**{table_name}**")
            col_desc = ", ".join(f"{name} ({dtype})" for name, dtype in columns)
            st.caption(col_desc)
            preview = con.execute(f'SELECT * FROM "{table_name}" LIMIT 10').fetchdf()
            st.dataframe(preview, use_container_width=True)
            report = st.session_state.cleaning_reports.get(table_name, [])
            if report:
                st.caption("Cleaning applied: " + " ".join(report))

    st.divider()
    st.subheader("Ask a question")

    with st.form("question_form", clear_on_submit=True):
        question = st.text_input(
            "e.g. Which products had the highest profit growth?",
            label_visibility="collapsed",
            placeholder="Ask a question about your data...",
        )
        submitted = st.form_submit_button("Ask")

    if submitted and question.strip():
        try:
            llm_config = nl2sql.get_llm_config()
        except RuntimeError:
            st.error("Set an API key for the selected provider in the sidebar first.")
        else:
            with st.spinner("Thinking..."):
                entry = {"question": question, "error": None}
                try:
                    schemas = db.list_tables_schema(con)
                    samples = {
                        name: con.execute(f'SELECT * FROM "{name}" LIMIT 3').fetchdf()
                        for name in schemas
                    }
                    sql = nl2sql.generate_sql(llm_config, question, schemas, samples)
                    try:
                        result_df = db.run_safe_query(con, sql)
                    except Exception as first_error:
                        sql = nl2sql.fix_sql(
                            llm_config, question, schemas, samples, sql, str(first_error)
                        )
                        result_df = db.run_safe_query(con, sql)

                    spec = nl2sql.interpret_result(llm_config, question, result_df)
                    fig = charting.build_chart(result_df, spec)

                    entry.update(
                        {
                            "sql": sql,
                            "result_df": result_df,
                            "insight": spec.get("insight", ""),
                            "fig": fig,
                        }
                    )
                except Exception as e:
                    entry["error"] = str(e)
                    entry["sql"] = locals().get("sql", "")

                st.session_state.history.insert(0, entry)

    for entry in st.session_state.history:
        st.markdown(f"#### {entry['question']}")
        if entry.get("error"):
            st.error(f"Couldn't answer that: {entry['error']}")
            if entry.get("sql"):
                with st.expander("Attempted SQL"):
                    st.code(entry["sql"], language="sql")
        else:
            if entry.get("fig") is not None:
                st.plotly_chart(entry["fig"], use_container_width=True)
            if entry.get("insight"):
                st.info(entry["insight"])
            with st.expander("SQL used"):
                st.code(entry["sql"], language="sql")
            with st.expander("Raw result"):
                st.dataframe(entry["result_df"], use_container_width=True)
        st.divider()
