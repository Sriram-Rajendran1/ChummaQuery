# ============================================================
# ChummaQuery — core/write_agent.py
# Safe Write Agent
# Detects DELETE/UPDATE/DROP intent → previews affected rows
# → waits for confirmation → executes → archives
# ============================================================

import re
from typing import Optional
from sqlalchemy import create_engine, text, inspect

# ── Write intent keywords ─────────────────────────────────────
DELETE_PATTERNS = [
    r'\bdelete\b', r'\bremove\b', r'\bdrop\b', r'\btruncate\b',
    r'\bclean up\b', r'\bcleanup\b', r'\berase\b', r'\bwipe\b',
    r'\bclear all\b', r'\bpurge\b',
    # Tamil/Thanglish
    r'\bdelete pannு\b', r'\bdelete pannu\b', r'\bdelete panni\b',
    r'\bthegai\b', r'\bthega\b', r'\bநீக்கு\b', r'\bநீக்க\b',
    # Hindi
    r'\bहटाओ\b', r'\bडिलीट\b', r'\bमिटाओ\b',
]

UPDATE_PATTERNS = [
    r'\bupdate\b', r'\bchange\b', r'\bmodify\b', r'\bedit\b',
    r'\bset\b.*\bwhere\b', r'\brename\b', r'\bfix\b.*\brecord\b',
    # Tamil
    r'\bupdate pannு\b', r'\bmaaththu\b', r'\bமாற்று\b',
    # Hindi
    r'\bबदलो\b', r'\bअपडेट\b',
]

INSERT_PATTERNS = [
    r'\binsert\b', r'\badd\b.*\brecord\b', r'\bcreate\b.*\brow\b',
    r'\bsave\b.*\bdata\b',
]

LARGE_OPERATION_THRESHOLD = 100  # rows

# ── Intent detection ──────────────────────────────────────────
def detect_write_intent(question: str) -> Optional[str]:
    """
    Returns 'delete', 'update', 'insert', or None.
    Called before running any query.
    """
    q = question.lower()

    for pattern in DELETE_PATTERNS:
        if re.search(pattern, q):
            return "delete"

    for pattern in UPDATE_PATTERNS:
        if re.search(pattern, q):
            return "update"

    for pattern in INSERT_PATTERNS:
        if re.search(pattern, q):
            return "insert"

    return None


# ── SQL generation for preview ────────────────────────────────
def build_preview_sql(write_sql: str) -> Optional[str]:
    """
    Convert a DELETE/UPDATE SQL to a SELECT preview query.
    So we can show what rows will be affected BEFORE running it.

    DELETE FROM users WHERE status = 'test'
    → SELECT * FROM users WHERE status = 'test'

    UPDATE orders SET status = 'cancelled' WHERE user_id = 5
    → SELECT * FROM orders WHERE user_id = 5
    """
    sql = write_sql.strip().rstrip(';')

    # Handle DELETE
    delete_match = re.match(
        r'DELETE\s+FROM\s+(\w+)(.*)',
        sql, re.IGNORECASE
    )
    if delete_match:
        table = delete_match.group(1)
        rest = delete_match.group(2).strip()  # WHERE clause or empty
        if rest:
            return f"SELECT * FROM {table} {rest} LIMIT 200"
        else:
            return f"SELECT * FROM {table} LIMIT 200"

    # Handle TRUNCATE
    truncate_match = re.match(r'TRUNCATE\s+(?:TABLE\s+)?(\w+)', sql, re.IGNORECASE)
    if truncate_match:
        table = truncate_match.group(1)
        return f"SELECT * FROM {table} LIMIT 200"

    # Handle UPDATE
    update_match = re.match(
        r'UPDATE\s+(\w+)\s+SET\s+.+?(WHERE\s+.+)?$',
        sql, re.IGNORECASE | re.DOTALL
    )
    if update_match:
        table = update_match.group(1)
        where_clause = update_match.group(2) or ''
        return f"SELECT * FROM {table} {where_clause} LIMIT 200"

    return None


# ── Fetch preview rows ────────────────────────────────────────
def fetch_affected_rows(connection_string: str, preview_sql: str) -> dict:
    """
    Run the preview SELECT and return affected row details.
    """
    try:
        engine = create_engine(connection_string)
        with engine.connect() as conn:
            result = conn.execute(text(preview_sql))
            rows = result.fetchall()
            columns = list(result.keys())

        # Convert to list of dicts
        row_dicts = [dict(zip(columns, row)) for row in rows]

        return {
            "success": True,
            "count": len(row_dicts),
            "columns": columns,
            "rows": row_dicts,
            "has_more": len(row_dicts) == 200
        }

    except Exception as e:
        return {
            "success": False,
            "count": 0,
            "columns": [],
            "rows": [],
            "error": str(e)
        }


# ── Format preview for response ───────────────────────────────
def format_preview_message(
    intent: str,
    preview_data: dict,
    write_sql: str,
    question: str
) -> dict:
    """
    Build the confirmation payload to send to frontend.
    Frontend shows this as the confirm dialog.
    """
    count = preview_data["count"]
    rows = preview_data["rows"]
    columns = preview_data["columns"]
    has_more = preview_data.get("has_more", False)

    # Pick best display columns (prefer name/email/id combos)
    display_cols = _pick_display_columns(columns)

    # Format row previews
    row_previews = []
    for i, row in enumerate(rows[:10]):  # show max 10 in preview
        parts = []
        for col in display_cols:
            val = row.get(col)
            if val is not None:
                parts.append(str(val))
        row_previews.append(" · ".join(parts) if parts else f"Row {i+1}")

    # Build message
    if count == 0:
        message = f"No records match this {intent} operation. Nothing will be changed."
        requires_confirm = False
        confirm_keyword = None

    elif count > LARGE_OPERATION_THRESHOLD:
        message = (
            f"⚠️ This will {intent} **{count}{'+'if has_more else ''} records**. "
            f"This is a large operation — all rows will be archived for 90 days.\n\n"
            f"**Sample of affected records:**\n" +
            "\n".join(f"{i+1}. {r}" for i, r in enumerate(row_previews)) +
            (f"\n...and {count - 10} more" if count > 10 else "")
        )
        requires_confirm = True
        confirm_keyword = "DELETE ALL" if intent == "delete" else "CONFIRM ALL"

    else:
        message = (
            f"This will {intent} **{count} record{'s' if count != 1 else ''}**:\n\n" +
            "\n".join(f"{i+1}. {r}" for i, r in enumerate(row_previews)) +
            (f"\n...and {count - 10} more" if count > 10 else "") +
            f"\n\nAll will be archived for 90 days (recoverable). Type **YES** to confirm."
        )
        requires_confirm = True
        confirm_keyword = "YES"

    return {
        "type": "write_preview",
        "intent": intent,
        "count": count,
        "message": message,
        "requires_confirm": requires_confirm,
        "confirm_keyword": confirm_keyword,
        "pending_sql": write_sql,
        "preview_rows": row_previews,
        "all_rows": rows,          # full rows for archiving later
        "table": _extract_table(write_sql),
        "columns": columns
    }


# ── Execute confirmed write ───────────────────────────────────
def execute_confirmed_write(
    connection_string: str,
    write_sql: str,
    preview_rows: list,
    table: str,
    columns: list,
    intent: str
) -> dict:
    """
    Actually run the DELETE/UPDATE after user confirms.
    Archives rows first, then executes.
    """
    from core.archive import archive_rows

    try:
        # Step 1: Archive BEFORE deleting (safety first!)
        if intent == "delete" and preview_rows:
            archive_result = archive_rows(
                table=table,
                rows=preview_rows,
                columns=columns,
                original_sql=write_sql,
                reason="user_delete"
            )
            archive_id = archive_result.get("archive_id")
        else:
            archive_id = None

        # Step 2: Execute the actual SQL
        engine = create_engine(connection_string)
        with engine.connect() as conn:
            result = conn.execute(text(write_sql))
            conn.commit()
            rows_affected = result.rowcount

        return {
            "success": True,
            "rows_affected": rows_affected,
            "archive_id": archive_id,
            "message": (
                f"Done! {rows_affected} record{'s' if rows_affected != 1 else ''} "
                f"{'deleted' if intent == 'delete' else 'updated'}. "
                + (f"Archived with ID `{archive_id}` — recoverable for 90 days." if archive_id else "")
            )
        }

    except Exception as e:
        return {
            "success": False,
            "rows_affected": 0,
            "error": str(e)
        }


# ── LLM: Generate write SQL from natural language ─────────────
def generate_write_sql(question: str, schema_info: dict, llm) -> dict:
    """
    Use LLM to convert natural language write intent to SQL.
    Returns SQL + parsed intent.
    """
    from langchain_core.messages import HumanMessage, SystemMessage

    table_info = schema_info.get("table_info", "")

    prompt = f"""Given this database schema:
{table_info}

The user wants to: {question}

Generate the SQL for this operation.
Return ONLY valid SQL — no explanation, no markdown, no backticks.
Use standard SQL syntax.
Be precise with the WHERE clause — don't delete more than intended."""

    try:
        response = llm.invoke([
            SystemMessage(content="You are a SQL expert. Return only valid SQL. No markdown, no backticks, no explanation."),
            HumanMessage(content=prompt)
        ])
        sql = response.content.strip()
        sql = re.sub(r'```sql\n?', '', sql).replace('```', '').strip()
        sql = sql.rstrip(';')

        return {"success": True, "sql": sql}

    except Exception as e:
        return {"success": False, "error": str(e), "sql": None}


# ── Helpers ───────────────────────────────────────────────────
def _pick_display_columns(columns: list) -> list:
    """Pick best columns to show in preview (name, email, id etc.)"""
    priority = [
        'name', 'full_name', 'username', 'email', 'phone',
        'title', 'description', 'status', 'id'
    ]
    result = []
    cols_lower = {c.lower(): c for c in columns}

    for p in priority:
        if p in cols_lower:
            result.append(cols_lower[p])
        if len(result) >= 3:
            break

    # Fallback: just take first 3 columns
    if not result:
        result = columns[:3]

    return result


def _extract_table(sql: str) -> str:
    """Extract table name from DELETE/UPDATE/TRUNCATE SQL."""
    sql = sql.strip()

    match = re.search(r'(?:DELETE\s+FROM|UPDATE|TRUNCATE\s+(?:TABLE\s+)?)\s+(\w+)', sql, re.IGNORECASE)
    if match:
        return match.group(1)
    return "unknown"