# ============================================================
# ChummaQuery — core/recovery.py
# Search, preview, and restore archived rows back to DB
# ============================================================

from sqlalchemy import create_engine, text, inspect
from core.archive import get_archive, list_archives, delete_archive


# ── Search archives ───────────────────────────────────────────
def search_archives(query: str = None, table: str = None) -> dict:
    """
    Search through archived records.
    - query: free text search across row values
    - table: filter by table name
    """
    archives = list_archives(table=table)

    if not query:
        return {
            "success": True,
            "archives": archives,
            "total": len(archives)
        }

    # Search within archive content
    query_lower = query.lower()
    matching = []

    for meta in archives:
        archive_data = get_archive(meta["archive_id"])
        if not archive_data["success"]:
            continue

        rows = archive_data.get("rows", [])
        matched_rows = []

        for row in rows:
            row_str = " ".join(str(v) for v in row.values() if v is not None).lower()
            if query_lower in row_str:
                matched_rows.append(row)

        if matched_rows:
            matching.append({
                **meta,
                "matched_rows": matched_rows,
                "matched_count": len(matched_rows)
            })

    return {
        "success": True,
        "archives": matching,
        "total": len(matching),
        "query": query
    }


# ── Preview restore ───────────────────────────────────────────
def preview_restore(archive_id: str) -> dict:
    """
    Show what will be restored before actually doing it.
    """
    archive_data = get_archive(archive_id)
    if not archive_data["success"]:
        return archive_data

    rows = archive_data.get("rows", [])
    columns = archive_data.get("columns", [])
    table = archive_data.get("table", "unknown")

    # Pick display columns
    display_cols = _pick_display_cols(columns)
    previews = []
    for row in rows[:10]:
        parts = [str(row.get(c, "")) for c in display_cols if row.get(c) is not None]
        previews.append(" · ".join(parts))

    return {
        "success": True,
        "archive_id": archive_id,
        "table": table,
        "row_count": len(rows),
        "columns": columns,
        "preview_rows": previews,
        "archived_at": archive_data.get("archived_at"),
        "expires_at": archive_data.get("expires_at"),
        "original_sql": archive_data.get("original_sql"),
        "message": (
            f"Ready to restore **{len(rows)} record{'s' if len(rows) != 1 else ''}** "
            f"back into `{table}`.\n\n"
            + "\n".join(f"{i+1}. {p}" for i, p in enumerate(previews))
            + (f"\n...and {len(rows) - 10} more" if len(rows) > 10 else "")
            + "\n\nType **RESTORE** to confirm."
        )
    }


# ── Execute restore ───────────────────────────────────────────
def restore_archive(archive_id: str, connection_string: str) -> dict:
    """
    Re-INSERT archived rows back into the database.
    Skips rows that already exist (by primary key if detectable).
    """
    archive_data = get_archive(archive_id)
    if not archive_data["success"]:
        return archive_data

    rows = archive_data.get("rows", [])
    table = archive_data.get("table", "unknown")
    columns = archive_data.get("columns", [])

    if not rows:
        return {"success": False, "error": "No rows to restore."}

    try:
        engine = create_engine(connection_string)

        # Get existing columns in table (schema may have changed!)
        with engine.connect() as conn:
            inspector = inspect(engine)
            live_columns = [c["name"] for c in inspector.get_columns(table)]

        # Only restore columns that still exist in table
        valid_cols = [c for c in columns if c in live_columns]

        if not valid_cols:
            return {
                "success": False,
                "error": f"Table `{table}` columns don't match archived columns. Schema may have changed."
            }

        restored = 0
        skipped = 0
        errors = []

        with engine.connect() as conn:
            for row in rows:
                # Build INSERT with only valid columns
                row_vals = {c: row.get(c) for c in valid_cols}
                col_list = ", ".join(row_vals.keys())
                placeholders = ", ".join(f":{k}" for k in row_vals.keys())

                insert_sql = f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"

                try:
                    conn.execute(text(insert_sql), row_vals)
                    restored += 1
                except Exception as row_err:
                    err_msg = str(row_err)
                    # Skip duplicate key errors silently
                    if "duplicate" in err_msg.lower() or "unique" in err_msg.lower():
                        skipped += 1
                    else:
                        errors.append(err_msg[:100])

            conn.commit()

        # Summary message
        parts = []
        if restored:
            parts.append(f"✅ {restored} record{'s' if restored != 1 else ''} restored to `{table}`")
        if skipped:
            parts.append(f"⏭️ {skipped} skipped (already exist)")
        if errors:
            parts.append(f"⚠️ {len(errors)} failed")

        message = "\n".join(parts) if parts else "Nothing to restore."

        return {
            "success": True,
            "restored": restored,
            "skipped": skipped,
            "errors": errors[:5],
            "table": table,
            "archive_id": archive_id,
            "message": message
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Restore specific rows only ────────────────────────────────
def restore_selected_rows(
    archive_id: str,
    connection_string: str,
    row_indices: list
) -> dict:
    """
    Restore only specific rows from an archive (by index).
    User can pick which rows to restore.
    """
    archive_data = get_archive(archive_id)
    if not archive_data["success"]:
        return archive_data

    all_rows = archive_data.get("rows", [])
    selected = [all_rows[i] for i in row_indices if i < len(all_rows)]

    if not selected:
        return {"success": False, "error": "No valid rows selected."}

    # Temporarily override rows and call restore
    archive_data["rows"] = selected

    # Re-use restore logic inline
    table = archive_data.get("table")
    columns = archive_data.get("columns", [])

    try:
        engine = create_engine(connection_string)
        inspector = inspect(engine)
        live_columns = [c["name"] for c in inspector.get_columns(table)]
        valid_cols = [c for c in columns if c in live_columns]

        restored = 0
        with engine.connect() as conn:
            for row in selected:
                row_vals = {c: row.get(c) for c in valid_cols}
                col_list = ", ".join(row_vals.keys())
                placeholders = ", ".join(f":{k}" for k in row_vals.keys())
                conn.execute(text(f"INSERT INTO {table} ({col_list}) VALUES ({placeholders})"), row_vals)
                restored += 1
            conn.commit()

        return {
            "success": True,
            "restored": restored,
            "message": f"✅ {restored} selected record{'s' if restored != 1 else ''} restored to `{table}`."
        }

    except Exception as e:
        return {"success": False, "error": str(e)}


# ── Helpers ───────────────────────────────────────────────────
def _pick_display_cols(columns: list) -> list:
    priority = ['name', 'full_name', 'username', 'email', 'phone', 'title', 'status', 'id']
    result = []
    cols_lower = {c.lower(): c for c in columns}
    for p in priority:
        if p in cols_lower:
            result.append(cols_lower[p])
        if len(result) >= 3:
            break
    return result or columns[:3]