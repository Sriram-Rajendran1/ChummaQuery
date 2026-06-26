# ============================================================
# ChummaQuery — core/query_history.py
# Persistent + Encrypted storage
# API keys + DB connections are encrypted in session.json
# ============================================================

import json
import os
import streamlit as st
from datetime import datetime
from core.security import encrypt, decrypt

MAX_HISTORY = 50
SESSION_FILE = "session.json"


def _load_from_file() -> dict:
    if os.path.exists(SESSION_FILE):
        try:
            with open(SESSION_FILE, "r") as f:
                return json.load(f)
        except:
            return {}
    return {}


def _save_to_file(data: dict):
    try:
        with open(SESSION_FILE, "w") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        st.warning(f"Could not save session: {e}")


def init_history():
    """Load everything from file on startup/refresh."""
    data = _load_from_file()

    if "query_history" not in st.session_state:
        st.session_state.query_history = data.get("query_history", [])

    if "saved_connections" not in st.session_state:
        st.session_state.saved_connections = data.get("saved_connections", [])

    if "api_key" not in st.session_state:
        # Decrypt API key from file
        encrypted_key = data.get("api_key", "")
        st.session_state.api_key = decrypt(encrypted_key) if encrypted_key else ""

    if "provider" not in st.session_state:
        st.session_state.provider = data.get("provider", "OpenAI")

    if "connection_string" not in st.session_state:
        # Decrypt connection string from file
        encrypted_conn = data.get("connection_string", "")
        st.session_state.connection_string = decrypt(encrypted_conn) if encrypted_conn else ""

    if "connected" not in st.session_state:
        st.session_state.connected = False


def save_api_key(api_key: str, provider: str):
    """Save encrypted API key."""
    data = _load_from_file()
    data["api_key"] = encrypt(api_key)   # ← encrypted!
    data["provider"] = provider
    _save_to_file(data)
    st.session_state.api_key = api_key
    st.session_state.provider = provider


def save_db_connection(connection_string: str, name: str = "default"):
    """Save encrypted DB connection."""
    data = _load_from_file()
    data["connection_string"] = encrypt(connection_string)  # ← encrypted!

    # Save to named list (also encrypted)
    saved = data.get("saved_connections", [])
    saved = [c for c in saved if c.get("name") != name]
    saved.insert(0, {
        "name": name,
        "connection_string": encrypt(connection_string),  # ← encrypted!
        "saved_at": datetime.now().strftime("%d-%b %H:%M")
    })
    data["saved_connections"] = saved
    _save_to_file(data)
    st.session_state.saved_connections = saved


def get_saved_connections() -> list:
    """Get saved connections with decrypted strings."""
    init_history()
    saved = st.session_state.get("saved_connections", [])
    # Decrypt connection strings for use
    decrypted = []
    for c in saved:
        decrypted.append({
            "name": c["name"],
            "connection_string": decrypt(c["connection_string"]),
            "saved_at": c.get("saved_at", "")
        })
    return decrypted


def delete_connection(name: str):
    init_history()
    st.session_state.saved_connections = [
        c for c in st.session_state.saved_connections
        if c["name"] != name
    ]
    data = _load_from_file()
    data["saved_connections"] = st.session_state.saved_connections
    _save_to_file(data)


def clear_credentials():
    """Clear all saved credentials."""
    data = _load_from_file()
    data.pop("api_key", None)
    data.pop("connection_string", None)
    data.pop("provider", None)
    _save_to_file(data)
    st.session_state.api_key = ""
    st.session_state.connection_string = ""
    st.session_state.connected = False


def add_to_history(question: str, answer: str, sql: str):
    init_history()
    entry = {
        "time": datetime.now().strftime("%d-%b %H:%M:%S"),
        "question": question,
        "answer": answer,
        "sql": sql
    }
    st.session_state.query_history.insert(0, entry)
    if len(st.session_state.query_history) > MAX_HISTORY:
        st.session_state.query_history = st.session_state.query_history[:MAX_HISTORY]
    data = _load_from_file()
    data["query_history"] = st.session_state.query_history
    _save_to_file(data)


def get_history() -> list:
    init_history()
    return st.session_state.query_history


def clear_history():
    st.session_state.query_history = []
    data = _load_from_file()
    data["query_history"] = []
    _save_to_file(data)