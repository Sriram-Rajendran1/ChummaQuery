# ============================================================
# ChummaQuery — core/security.py
# Encrypts sensitive data before saving to session.json
# Uses Fernet symmetric encryption (same as RAG Factory!)
# ============================================================

import os
import base64
from cryptography.fernet import Fernet

KEY_FILE = ".chumma_key"   # encryption key file (in .gitignore!)


def _get_or_create_key() -> bytes:
    """Get existing key or create new one."""
    if os.path.exists(KEY_FILE):
        with open(KEY_FILE, "rb") as f:
            return f.read()
    else:
        # Generate new key and save
        key = Fernet.generate_key()
        with open(KEY_FILE, "wb") as f:
            f.write(key)
        return key


def encrypt(value: str) -> str:
    """Encrypt a string value."""
    if not value:
        return ""
    try:
        key = _get_or_create_key()
        f = Fernet(key)
        return f.encrypt(value.encode()).decode()
    except:
        return value


def decrypt(value: str) -> str:
    """Decrypt an encrypted string value."""
    if not value:
        return ""
    try:
        key = _get_or_create_key()
        f = Fernet(key)
        return f.decrypt(value.encode()).decode()
    except:
        return value  # return as-is if decryption fails