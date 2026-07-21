import re

import pandas as pd


def _is_textual(series: pd.Series) -> bool:
    # pandas >= 3.0 defaults read_csv string columns to a dedicated "str"
    # dtype rather than plain `object`, so `dtype == object` alone misses them.
    return pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series)


def _normalize_column_names(columns: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    normalized = []
    for col in columns:
        name = re.sub(r"[^0-9a-zA-Z_]+", "_", str(col).strip().lower()).strip("_")
        if not name:
            name = "column"
        if name[0].isdigit():
            name = f"col_{name}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        normalized.append(name)
    return normalized


def _try_numeric(series: pd.Series) -> pd.Series | None:
    coerced = pd.to_numeric(series, errors="coerce")
    original_na = series.isna().sum()
    new_na = coerced.isna().sum()
    non_null = len(series) - original_na
    if non_null == 0:
        return None
    if new_na - original_na <= 0.05 * non_null:
        return coerced
    return None


def _try_datetime(series: pd.Series) -> pd.Series | None:
    coerced = pd.to_datetime(series, errors="coerce", format="mixed")
    original_na = series.isna().sum()
    new_na = coerced.isna().sum()
    non_null = len(series) - original_na
    if non_null == 0:
        return None
    if new_na - original_na <= 0.05 * non_null:
        return coerced
    return None


def clean_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    report: list[str] = []
    df = df.copy()

    original_columns = list(df.columns)
    new_columns = _normalize_column_names(original_columns)
    if new_columns != original_columns:
        report.append("Standardized column names to lowercase snake_case.")
    df.columns = new_columns

    empty_cols = [c for c in df.columns if df[c].isna().all()]
    if empty_cols:
        df = df.drop(columns=empty_cols)
        report.append(f"Dropped fully-empty columns: {', '.join(empty_cols)}.")

    for col in df.columns:
        if not _is_textual(df[col]):
            continue
        df[col] = df[col].apply(lambda v: v.strip() if isinstance(v, str) else v)
        df[col] = df[col].replace("", pd.NA)
    report.append("Stripped leading/trailing whitespace from text columns.")

    before_rows = len(df)
    df = df.dropna(how="all")
    if len(df) != before_rows:
        report.append(f"Dropped {before_rows - len(df)} fully-empty rows.")

    before_rows = len(df)
    df = df.drop_duplicates()
    if len(df) != before_rows:
        report.append(f"Dropped {before_rows - len(df)} exact duplicate rows.")

    converted_numeric = []
    converted_datetime = []
    for col in df.columns:
        if not _is_textual(df[col]):
            continue
        numeric = _try_numeric(df[col])
        if numeric is not None:
            df[col] = numeric
            converted_numeric.append(col)
            continue
        dt = _try_datetime(df[col])
        if dt is not None:
            df[col] = dt
            converted_datetime.append(col)

    if converted_numeric:
        report.append(f"Converted to numeric: {', '.join(converted_numeric)}.")
    if converted_datetime:
        report.append(f"Converted to datetime: {', '.join(converted_datetime)}.")

    df = df.reset_index(drop=True)
    return df, report
