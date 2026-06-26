# ============================================================
# ChummaQuery — main.py
# Fix 1: Schema cache
# Fix 2: Relevant tables only
# Fix 3: Streaming response
# Fix 4: Bypass agent for simple queries
# + Write Agent: Safe DELETE/UPDATE with preview + archive
# ============================================================

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
from typing import Optional
import os, json, re

from core.db_connector import test_connection, get_table_names
from core.schema_cache import get_schema, load_schema, get_relevant_tables, invalidate_schema
from core.cache import (
    detect_query_type_dynamic as detect_query_type,
    get_from_cache, save_to_cache,
    invalidate_cache, get_cache_stats,
    update_settings, get_settings, is_cache_enabled
)
from core.ai_engine import get_llm, get_cached_llm, get_cached_agent, invalidate_agent_cache, SYSTEM_PROMPT

# ── NEW: Write agent imports ──────────────────────────────────
from core.write_agent import (
    detect_write_intent,
    generate_write_sql,
    build_preview_sql,
    fetch_affected_rows,
    format_preview_message,
    execute_confirmed_write,
)
from core.archive import list_archives, get_archive, delete_archive, cleanup_expired_archives
from core.recovery import search_archives, preview_restore, restore_archive

app = FastAPI(title="ChummaQuery API")

# DB object cache
_db_cache = {}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Models ────────────────────────────────────────────────────
class ConnectRequest(BaseModel):
    connection_string: str
    api_key: str
    provider: str

class QueryRequest(BaseModel):
    question: str
    connection_string: str
    api_key: str
    provider: str
    bypass_cache: bool = False
    stream: bool = True   # streaming by default!

class InvalidateRequest(BaseModel):
    connection_string: Optional[str] = None

class CacheSettingsRequest(BaseModel):
    ttl_short: int = 300
    ttl_historical: int = 3600
    ttl_static: int = 86400
    cache_enabled: bool = True
    realtime_keywords: list = []

# ── NEW: Write agent models ───────────────────────────────────
class WriteQueryRequest(BaseModel):
    question: str
    connection_string: str
    api_key: str
    provider: str

class ConfirmWriteRequest(BaseModel):
    connection_string: str
    pending_sql: str
    preview_rows: list
    table: str
    columns: list
    intent: str

class RestoreRequest(BaseModel):
    archive_id: str
    connection_string: str

class SearchArchiveRequest(BaseModel):
    query: Optional[str] = None
    table: Optional[str] = None


# ── Simple query detector (Fix 4) ─────────────────────────────
SIMPLE_PATTERNS = [
    (r'\bhow many\b.*\b(\w+)\b', 'count'),
    (r'\bcount\b.*\b(\w+)\b', 'count'),
    (r'\bevalo\b', 'count'),
    (r'\bkitne\b', 'count'),
    (r'\blist\b.*\b(\w+)\b', 'list'),
    (r'\bshow\b.*\b(\w+)\b', 'list'),
    (r'\ball\b.*\b(\w+)\b', 'list'),
    (r'\btotal\b.*\b(revenue|amount|sales)\b', 'sum'),
    (r'\bsum\b', 'sum'),
]

def is_simple_query(question: str) -> bool:
    """Check if this is a simple query we can handle directly."""
    q = question.lower()
    for pattern, _ in SIMPLE_PATTERNS:
        if re.search(pattern, q):
            return True
    return False


def run_direct_sql(question: str, connection_string: str, llm) -> dict:
    """
    Fix 4 — Bypass agent for simple queries.
    Single LLM call: question → SQL → run → answer
    Much faster than agent's 4 round trips!
    """
    from core.schema_cache import get_schema
    from sqlalchemy import create_engine, text

    schema_info = get_schema(connection_string)
    relevant_tables = get_relevant_tables(question, schema_info["tables"])

    # Build minimal schema for only relevant tables
    db = schema_info["db"]
    try:
        table_info = db.get_table_info(table_names=relevant_tables)
    except:
        table_info = schema_info["table_info"]

    # Single LLM call to get SQL
    from langchain_core.messages import HumanMessage, SystemMessage
    sql_prompt = f"""Given this database schema:
{table_info}

Write a SQL query to answer: {question}

Return ONLY the SQL query, nothing else. No explanation, no markdown."""

    sql_response = llm.invoke([
        SystemMessage(content="You are a SQL expert. Return only valid SQL queries, nothing else."),
        HumanMessage(content=sql_prompt)
    ])

    sql = sql_response.content.strip()
    sql = re.sub(r'```sql\n?', '', sql).replace('```', '').strip()

    # Run the SQL
    engine = create_engine(connection_string)
    with engine.connect() as conn:
        result = conn.execute(text(sql))
        rows = result.fetchall()
        columns = list(result.keys())

    # Format result as natural language
    if not rows:
        raw_result = "No data found."
    elif len(rows) == 1 and len(columns) == 1:
        raw_result = str(rows[0][0])
    else:
        raw_result = str([dict(zip(columns, row)) for row in rows[:20]])

    # Final LLM call to make it conversational
    answer_prompt = f"""Question: {question}
SQL Result: {raw_result}

{SYSTEM_PROMPT}

Answer the question conversationally in the same language as the question. Be short and direct."""

    answer_response = llm.invoke([HumanMessage(content=answer_prompt)])

    return {
        "success": True,
        "answer": answer_response.content,
        "sql": sql,
        "error": None
    }


# ── Routes ────────────────────────────────────────────────────
@app.get("/")
def root():
    return FileResponse("index.html")


@app.post("/connect")
def connect(req: ConnectRequest):
    """Test DB connection, cache schema, return table names."""
    success, message = test_connection(req.connection_string)
    if not success:
        raise HTTPException(status_code=400, detail=message)

    # Fix 1 — Cache schema on connect!
    schema = load_schema(req.connection_string)
    tables = schema["tables"]

    return {"success": True, "message": message, "tables": tables}


@app.post("/query")
async def query(req: QueryRequest):
    """
    Smart query endpoint:
    - Check cache first
    - Simple queries → direct SQL (fast!)
    - Complex queries → full agent
    - Stream response for instant feel
    """
    try:
        import time
        t0 = time.time()

        # Check cache
        query_type, ttl = detect_query_type(req.question)

        if not req.bypass_cache and query_type != "realtime":
            cached = get_from_cache(req.question, req.connection_string)
            if cached:
                print(f"[CACHE HIT] {time.time()-t0:.2f}s")
                return cached

        t1 = time.time()

        # Get LLM (cached!)
        llm = get_cached_llm(req.api_key, req.provider)
        print(f"[LLM INIT] {time.time()-t1:.2f}s")

        t2 = time.time()

        # Fix 4 — Try simple query path first
        if is_simple_query(req.question):
            try:
                result = run_direct_sql(req.question, req.connection_string, llm)
                if result["success"]:
                    print(f"[DIRECT SQL] {time.time()-t2:.2f}s | TOTAL: {time.time()-t0:.2f}s")
                    result["from_cache"] = False
                    result["query_type"] = query_type
                    result["fast_mode"] = True
                    if query_type != "realtime":
                        save_to_cache(req.question, req.connection_string, result, ttl)
                    return result
            except Exception as e:
                print(f"[DIRECT SQL FAILED] {e} — falling back to agent")

        t3 = time.time()

        # Full agent path for complex queries
        from core.ai_engine import create_agent, run_query

        # Fix 2 — Use only relevant tables
        schema_info = get_schema(req.connection_string)
        relevant_tables = get_relevant_tables(req.question, schema_info["tables"])
        print(f"[SCHEMA] {time.time()-t3:.2f}s | Relevant tables: {relevant_tables}")

        t4 = time.time()
        from langchain_community.utilities import SQLDatabase
        if len(relevant_tables) < len(schema_info["tables"]):
            db = SQLDatabase.from_uri(
                req.connection_string,
                include_tables=relevant_tables
            )
        else:
            db = schema_info["db"]

        agent = create_agent(db, llm)
        print(f"[AGENT CREATE] {time.time()-t4:.2f}s")

        t5 = time.time()
        result = run_query(agent, req.question)
        print(f"[AGENT RUN] {time.time()-t5:.2f}s | TOTAL: {time.time()-t0:.2f}s")

        if result["success"]:
            result["from_cache"] = False
            result["query_type"] = query_type
            result["fast_mode"] = False
            if query_type != "realtime":
                save_to_cache(req.question, req.connection_string, result, ttl)

        return result

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/query/stream")
async def query_stream(req: QueryRequest):
    """
    Fix 3 — Streaming endpoint.
    Streams answer word by word so user sees instant response!
    """
    async def generate():
        try:
            import time
            T = {}
            T['start'] = time.time()

            def log(label):
                elapsed = time.time() - T['start']
                print(f"[STREAM][{label}] {elapsed:.2f}s")

            # Check cache first
            query_type, ttl = detect_query_type(req.question)
            log("cache_check")

            if not req.bypass_cache and query_type != "realtime":
                cached = get_from_cache(req.question, req.connection_string)
                if cached:
                    log("CACHE HIT - returning")
                    yield f"data: {json.dumps({'type':'cached','data':cached})}\n\n"
                    return

            llm = get_cached_llm(req.api_key, req.provider)
            log("llm_init")

            # Try simple/direct path first
            sql_result = None
            if is_simple_query(req.question):
                try:
                    log("direct_sql_start")
                    sql_result = run_direct_sql(req.question, req.connection_string, llm)
                    log("direct_sql_done")
                except Exception as e:
                    print(f"[STREAM][direct_sql_failed] {e}")
                    sql_result = None

            if sql_result and sql_result["success"]:
                # Stream the answer word by word
                words = sql_result["answer"].split(" ")
                answer_so_far = ""
                for word in words:
                    answer_so_far += word + " "
                    yield f"data: {json.dumps({'type':'token','token':word+' '})}\n\n"
                    import asyncio
                    await asyncio.sleep(0.03)  # Small delay for streaming effect

                # Send final with SQL + metadata
                final = {
                    "type": "done",
                    "answer": sql_result["answer"],
                    "sql": sql_result.get("sql",""),
                    "from_cache": False,
                    "query_type": query_type,
                    "fast_mode": True
                }
                if query_type != "realtime":
                    save_to_cache(req.question, req.connection_string, sql_result, ttl)
                yield f"data: {json.dumps(final)}\n\n"

            else:
                # Complex query — stream via agent
                log("agent_path_start")
                schema_info = get_schema(req.connection_string)
                relevant_tables = get_relevant_tables(req.question, schema_info["tables"])
                print(f"[STREAM] Relevant tables: {relevant_tables}")
                log("schema_done")

                from langchain_community.utilities import SQLDatabase
                from core.ai_engine import create_agent, run_query

                if len(relevant_tables) < len(schema_info["tables"]):
                    db = SQLDatabase.from_uri(req.connection_string, include_tables=relevant_tables)
                else:
                    db = schema_info["db"]

                log("db_ready")

                # Send "thinking" signal
                yield f"data: {json.dumps({'type':'thinking'})}\n\n"

                agent = create_agent(db, llm)
                log("agent_created")
                result = run_query(agent, req.question)
                log("agent_done - TOTAL")

                if result["success"]:
                    # Stream answer
                    words = result["answer"].split(" ")
                    for word in words:
                        yield f"data: {json.dumps({'type':'token','token':word+' '})}\n\n"
                        import asyncio
                        await asyncio.sleep(0.03)

                    final = {
                        "type": "done",
                        "answer": result["answer"],
                        "sql": result.get("sql",""),
                        "from_cache": False,
                        "query_type": query_type,
                        "fast_mode": False
                    }
                    if query_type != "realtime":
                        save_to_cache(req.question, req.connection_string, result, ttl)
                    yield f"data: {json.dumps(final)}\n\n"
                else:
                    yield f"data: {json.dumps({'type':'error','error':result['error']})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'type':'error','error':str(e)})}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no"
        }
    )


@app.post("/cache/invalidate")
def invalidate(req: InvalidateRequest):
    invalidate_cache(req.connection_string)
    invalidate_schema(req.connection_string)
    invalidate_agent_cache(req.connection_string)
    # Clear DB cache too
    global _db_cache
    if req.connection_string:
        _db_cache = {k:v for k,v in _db_cache.items() if req.connection_string[:20] not in k}
    else:
        _db_cache = {}
    return {"success": True, "message": "Cache cleared!"}


@app.get("/cache/stats")
def cache_stats():
    return get_cache_stats()


@app.post("/cache/settings")
def update_cache_settings(req: CacheSettingsRequest):
    update_settings(
        cache_enabled=req.cache_enabled,
        ttl_short=req.ttl_short,
        ttl_historical=req.ttl_historical,
        ttl_static=req.ttl_static,
        realtime_keywords=req.realtime_keywords if req.realtime_keywords else None
    )
    return {"success": True, "settings": get_settings()}


@app.get("/cache/settings")
def get_cache_settings():
    return get_settings()


@app.post("/welcome")
def welcome(req: ConnectRequest):
    """Generate personalized welcome message for new session."""
    from core.ai_engine import get_welcome_message
    from core.schema_cache import get_schema
    schema = get_schema(req.connection_string)
    msg = get_welcome_message(schema["tables"], req.provider)
    return {"message": msg, "tables": schema["tables"]}

@app.get("/health")
def health():
    return {"status": "ok"}


# ══════════════════════════════════════════════════════════════
# NEW: WRITE AGENT ROUTES
# ══════════════════════════════════════════════════════════════

@app.post("/write/preview")
async def write_preview(req: WriteQueryRequest):
    """
    Step 1 of write flow:
    - Detect write intent
    - Generate SQL via LLM
    - Fetch affected rows (SELECT first — never execute blind!)
    - Return preview + confirm payload to frontend
    """
    try:
        intent = detect_write_intent(req.question)
        if not intent:
            return {"is_write": False, "message": "This doesn't look like a write operation."}

        llm = get_cached_llm(req.api_key, req.provider)
        schema_info = get_schema(req.connection_string)

        sql_result = generate_write_sql(req.question, schema_info, llm)
        if not sql_result["success"]:
            raise HTTPException(status_code=500, detail=sql_result["error"])

        write_sql = sql_result["sql"]

        preview_sql = build_preview_sql(write_sql)
        if not preview_sql:
            return {
                "is_write": True,
                "intent": intent,
                "requires_confirm": True,
                "pending_sql": write_sql,
                "message": f"⚠️ Ready to execute: `{write_sql}`\n\nCould not preview affected rows. Type **YES** to confirm.",
                "preview_rows": [],
                "all_rows": [],
                "count": 0,
                "confirm_keyword": "YES",
                "table": "",
                "columns": []
            }

        preview_data = fetch_affected_rows(req.connection_string, preview_sql)
        if not preview_data["success"]:
            return {
                "is_write": True,
                "intent": intent,
                "requires_confirm": True,
                "pending_sql": write_sql,
                "message": f"Could not preview rows: {preview_data.get('error')}. Type **YES** to proceed anyway.",
                "preview_rows": [],
                "all_rows": [],
                "count": 0,
                "confirm_keyword": "YES",
                "table": "",
                "columns": []
            }

        preview_payload = format_preview_message(
            intent=intent,
            preview_data=preview_data,
            write_sql=write_sql,
            question=req.question
        )

        return {"is_write": True, **preview_payload}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/write/confirm")
async def write_confirm(req: ConfirmWriteRequest):
    """
    Step 2 of write flow:
    User confirmed → archive rows → execute SQL.
    """
    try:
        result = execute_confirmed_write(
            connection_string=req.connection_string,
            write_sql=req.pending_sql,
            preview_rows=req.preview_rows,
            table=req.table,
            columns=req.columns,
            intent=req.intent
        )
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ── Archive routes ────────────────────────────────────────────

@app.get("/archives")
async def get_archives(table: str = None):
    """List all non-expired archives."""
    return {"archives": list_archives(table=table)}


@app.post("/archives/search")
async def search_archive_route(req: SearchArchiveRequest):
    """Search archived records by text or table."""
    return search_archives(query=req.query, table=req.table)


@app.get("/archives/{archive_id}/preview")
async def preview_restore_route(archive_id: str):
    """Preview what will be restored before doing it."""
    result = preview_restore(archive_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.post("/archives/{archive_id}/restore")
async def restore_archive_route(archive_id: str, req: RestoreRequest):
    """Restore archived rows back to the database."""
    result = restore_archive(archive_id, req.connection_string)
    if not result["success"]:
        raise HTTPException(status_code=500, detail=result["error"])
    return result


@app.get("/archives/{archive_id}")
async def get_archive_route(archive_id: str):
    """Get full decrypted archive by ID."""
    result = get_archive(archive_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.delete("/archives/{archive_id}")
async def delete_archive_route(archive_id: str):
    """Permanently delete an archive."""
    result = delete_archive(archive_id)
    if not result["success"]:
        raise HTTPException(status_code=404, detail=result["error"])
    return result


@app.post("/archives/cleanup")
async def cleanup_archives():
    """Remove all expired archives."""
    return cleanup_expired_archives()