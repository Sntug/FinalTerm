import sys
from pathlib import Path

import pandas as pd
import streamlit as st

from .release import active_release

ROOT = Path(__file__).resolve().parents[2]
QUERIES = ROOT / "queries"

_DEFAULT_TABLES = dict(active_release(ROOT)["tables"])
TABLES = dict(_DEFAULT_TABLES)


def table_rel(name, root=ROOT):
    if name not in TABLES:
        raise KeyError(f"Unknown table '{name}'. Known: {', '.join(sorted(TABLES))}")
    if TABLES[name] != _DEFAULT_TABLES.get(name):
        return TABLES[name]
    return active_release(root)["tables"][name]


def table_path(name):
    return ROOT / table_rel(name, ROOT)


def query_path(name):
    if not isinstance(name, str) or not name.replace("_", "").isalnum():
        raise ValueError(f"Invalid query name '{name}': use letters, digits and underscores only")
    return QUERIES / f"{name}.cypher"


@st.cache_data(show_spinner=False)
def _read_csv(path, mtime):
    return pd.read_csv(path)


def load_table(name):
    path = table_path(name)
    if not path.exists():
        raise FileNotFoundError(f"Table '{name}' is not available yet: {path.relative_to(ROOT)} does not exist")
    return _read_csv(str(path), path.stat().st_mtime)


@st.cache_resource
def _driver():
    sys.path.insert(0, str(ROOT / "src/graph"))
    from load_neo4j import credentials
    from neo4j import GraphDatabase

    uri, user, password = credentials()
    driver = GraphDatabase.driver(uri, auth=(user, password), connection_timeout=3,
                                  connection_acquisition_timeout=5, max_transaction_retry_time=5)
    try:
        driver.verify_connectivity()
    except Exception as exc:
        driver.close()
        raise ConnectionError(f"Neo4j is not reachable at {uri} ({exc}). Start the database and retry.") from exc
    return driver


def run_cypher(name, **params):
    text = query_path(name).read_text(encoding="utf-8")
    with _driver().session(database="neo4j") as session:
        return session.execute_read(lambda tx: [dict(r) for r in tx.run(text, **params)])
