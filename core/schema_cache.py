# ============================================================
# ChummaQuery — core/schema_cache.py
# Cache DB schema + smart table relevance detection
# ============================================================

from langchain_community.utilities import SQLDatabase

_schema_cache = {}


def get_schema(connection_string: str) -> dict:
    if connection_string in _schema_cache:
        return _schema_cache[connection_string]
    return load_schema(connection_string)


def load_schema(connection_string: str) -> dict:
    db = SQLDatabase.from_uri(
        connection_string,
        sample_rows_in_table_info=1  # only 1 sample row → faster!
    )
    tables = db.get_usable_table_names()
    schema = {"tables": tables, "table_info": db.get_table_info(), "db": db}
    _schema_cache[connection_string] = schema
    print(f"[SCHEMA] Cached {len(tables)} tables")
    return schema


def get_relevant_tables(question: str, all_tables: list) -> list:
    """
    Smart table detection — only send relevant tables to LLM.
    Reduces tokens and speeds up queries significantly!
    """
    q = question.lower()
    relevant = set()

    # Direct table name in question
    for table in all_tables:
        if table.lower() in q:
            relevant.add(table)

    # Keyword → table mappings (including Tamil/Thanglish keywords!)
    keyword_map = {
        # English
        "customer": ["customers"],
        "customers": ["customers"],
        "cook": ["cooks", "cook_activity"],
        "cooks": ["cooks", "cook_activity"],
        "order": ["orders", "order_items"],
        "orders": ["orders", "order_items"],
        "payment": ["payments"],
        "payments": ["payments"],
        "revenue": ["orders", "payments"],
        "menu": ["menu_items"],
        "dish": ["menu_items", "order_items"],
        "food": ["menu_items"],
        "item": ["menu_items", "order_items"],
        "review": ["order_reviews", "ratings"],
        "rating": ["ratings", "order_reviews"],
        "notification": ["notification_logs"],
        "address": ["customers", "cooks", "orders"],
        "location": ["customers", "cooks"],
        "area": ["customers", "cooks"],
        "active": ["customers", "cooks"],
        "open": ["cooks"],
        "fee": ["cooks", "payments"],
        "earnings": ["orders", "payments"],
        # Tamil/Thanglish keywords
        "customer": ["customers"],
        "evalo": ["customers", "orders", "cooks"],
        "pera": ["customers", "cooks"],
        "address": ["customers", "orders"],
        "saapadu": ["menu_items", "order_items"],
        "order": ["orders"],
        "pay": ["payments"],
        "rating": ["ratings"],
        "irukanga": ["customers", "cooks"],
        "iruku": ["customers", "cooks", "orders"],
        # Hindi keywords
        "kitne": ["customers", "orders", "cooks"],
        "customers": ["customers"],
        "orders": ["orders"],
    }

    for keyword, tables_for_kw in keyword_map.items():
        if keyword in q:
            for t in tables_for_kw:
                if t in all_tables:
                    relevant.add(t)

    result = list(relevant)

    # If only 1-3 tables found → use them (fast!)
    # If 4+ or none found → use all (safe fallback)
    if 0 < len(result) <= 3:
        print(f"[SCHEMA] Filtered to {len(result)} tables: {result}")
        return result

    print(f"[SCHEMA] Using all {len(all_tables)} tables")
    return all_tables


def invalidate_schema(connection_string: str = None):
    global _schema_cache
    if connection_string:
        _schema_cache.pop(connection_string, None)
    else:
        _schema_cache = {}