# ============================================================
# ChummaQuery — core/archive.py
# Archive deleted/updated rows BEFORE executing write ops
# Encrypted JSON storage · 90 day expiry · Recoverable
# ============================================================

import os
import json
import uuid
import time
from datetime import datetime, timedelta
from core.security import encrypt, decrypt

ARCHIVE_DIR = "archives"
ARCHIVE_EXPIRY_DAYS = 90


def _ensure_dir():
    os.makedirs(ARCHIVE_DIR, exist_ok=True)


def _archive_path(archive_id: str) -> str:
    return os.path.join(ARCHIVE_DIR, f"{archive_id}.json")


# ── Archive rows before delete ────────────────────────────────
def archive_rows(
    table: str,
    rows: list,
    columns: list,
    original_sql: str,
    reason: str = "user_delete"
) -> dict:
    """
    Encrypt and store rows that are about to be deleted.
    Returns archive_id for recovery.
    """
    _ensure_dir()

    archive_id = f"CQ-{uuid.uuid4().hex[:8].upper()}"
    now = datetime.utcnow()
    expires_at = now + timedelta(days=ARCHIVE_EXPIRY_DAYS)

    payload = {
        "archive_id": archive_id,
        "table": table,
        "columns": columns,
        "rows": rows,
        "original_sql": original_sql,
        "reason": reason,
        "archived_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "row_count": len(rows)
    }

    # Encrypt the entire payload
    encrypted = encrypt(json.dumps(payload))

    # Save to file
    archive_file = _archive_path(archive_id)
    with open(archive_file, "w") as f:
        json.dump({
            "archive_id": archive_id,
            "table": table,
            "row_count": len(rows),
            "archived_at": now.isoformat(),
            "expires_at": expires_at.isoformat(),
            "encrypted_payload": encrypted
        }, f, indent=2)

    print(f"[ARCHIVE] Saved {len(rows)} rows from `{table}` → {archive_id}")

    return {
        "success": True,
        "archive_id": archive_id,
        "row_count": len(rows),
        "table": table,
        "expires_at": expires_at.strftime("%d %b %Y"),
    }


# ── List all archives ─────────────────────────────────────────
def list_archives(table: str = None) -> list:
    """
    List all archives (not expired).
    Optionally filter by table name.
    """
    _ensure_dir()
    archives = []
    now = datetime.utcnow()

    for filename in os.listdir(ARCHIVE_DIR):
        if not filename.endswith(".json"):
            continue
        try:
            filepath = os.path.join(ARCHIVE_DIR, filename)
            with open(filepath, "r") as f:
                meta = json.load(f)

            # Check expiry
            expires_at = datetime.fromisoformat(meta["expires_at"])
            if now > expires_at:
                continue  # expired, skip

            # Filter by table
            if table and meta.get("table") != table:
                continue

            days_left = (expires_at - now).days
            archives.append({
                "archive_id": meta["archive_id"],
                "table": meta["table"],
                "row_count": meta["row_count"],
                "archived_at": meta["archived_at"],
                "expires_at": meta["expires_at"],
                "days_left": days_left
            })

        except Exception as e:
            print(f"[ARCHIVE] Error reading {filename}: {e}")
            continue

    # Sort newest first
    archives.sort(key=lambda x: x["archived_at"], reverse=True)
    return archives


# ── Get single archive (decrypted) ───────────────────────────
def get_archive(archive_id: str) -> dict:
    """
    Decrypt and return full archive by ID.
    """
    archive_file = _archive_path(archive_id)

    if not os.path.exists(archive_file):
        return {"success": False, "error": f"Archive `{archive_id}` not found."}

    try:
        with open(archive_file, "r") as f:
            meta = json.load(f)

        # Check expiry
        expires_at = datetime.fromisoformat(meta["expires_at"])
        if datetime.utcnow() > expires_at:
            return {"success": False, "error": f"Archive `{archive_id}` has expired (after {ARCHIVE_EXPIRY_DAYS} days)."}

        # Decrypt
        decrypted_json = decrypt(meta["encrypted_payload"])
        payload = json.loads(decrypted_json)

        return {"success": True, **payload}

    except Exception as e:
        return {"success": False, "error": f"Could not read archive: {str(e)}"}


# ── Delete expired archives ───────────────────────────────────
def cleanup_expired_archives() -> dict:
    """
    Remove all expired archive files.
    Call this on startup or via a scheduled job.
    """
    _ensure_dir()
    removed = 0
    now = datetime.utcnow()

    for filename in os.listdir(ARCHIVE_DIR):
        if not filename.endswith(".json"):
            continue
        try:
            filepath = os.path.join(ARCHIVE_DIR, filename)
            with open(filepath, "r") as f:
                meta = json.load(f)
            expires_at = datetime.fromisoformat(meta["expires_at"])
            if now > expires_at:
                os.remove(filepath)
                removed += 1
                print(f"[ARCHIVE] Cleaned up expired: {filename}")
        except Exception as e:
            print(f"[ARCHIVE] Cleanup error for {filename}: {e}")

    return {"removed": removed, "message": f"Cleaned up {removed} expired archives."}


# ── Permanently delete a specific archive ────────────────────
def delete_archive(archive_id: str) -> dict:
    """Permanently remove an archive (user-initiated)."""
    archive_file = _archive_path(archive_id)

    if not os.path.exists(archive_file):
        return {"success": False, "error": f"Archive `{archive_id}` not found."}

    try:
        os.remove(archive_file)
        return {"success": True, "message": f"Archive `{archive_id}` permanently deleted."}
    except Exception as e:
        return {"success": False, "error": str(e)}