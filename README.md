# ChummaQuery 🗃️

> Ask your database anything — in Tamil, Hindi, English, Thanglish, or any language. No SQL needed.

Built from Coimbatore, India 🇮🇳 · Open Source · MIT License

---

## What is ChummaQuery?

**Chumma** = "Just like that / Simply" in Tamil.

ChummaQuery lets you talk to your database in plain language. Type a question, get a direct answer. No SQL knowledge required.

```
You:  "evalo customers irukanga?"
CQ:   "Currently 2 customers — Renee and Umesh."

You:  "आज कितने orders आए?"
CQ:   "आज 5 orders आए।"

You:  "What is total revenue this week?"
CQ:   "Total revenue this week is ₹24,500."

You:  "delete all test users"
CQ:   ⚠️ "This will delete 3 records:
        1. Test User · test@gmail.com
        2. Demo User · demo@gmail.com
        3. Temp User · temp@gmail.com
        All will be archived for 90 days. Type YES to confirm."
```

---

## Features

- 🌐 **Multilingual** — Tamil, Hindi, Thanglish, English, Spanish, any language
- 🔌 **Any database** — PostgreSQL, MySQL, SQLite
- 🤖 **Any AI provider** — OpenAI, Claude, Gemini, Groq, Mistral, Ollama (local) and more
- ⚡ **Streaming responses** — see answers word by word
- 🛡️ **Safe writes** — DELETE/UPDATE shows preview + confirmation before executing
- 🗄️ **90-day archive** — deleted rows archived and recoverable
- 💾 **Smart cache** — avoids repeated LLM calls for same queries
- 📜 **Query history** — all past queries saved in browser
- 💬 **Chat sessions** — like Claude, create and switch sessions
- 🔑 **Bring your own key** — no data stored on any server

---

## Quick Start

### Step 1 — Clone the repo

```bash
git clone https://github.com/Sriram-Rajendran1/ChummaQuery.git
cd ChummaQuery
```

### Step 2 — Create virtual environment

```bash
# Windows
python -m venv .venv
.venv\Scripts\activate

# Mac / Linux
python -m venv .venv
source .venv/bin/activate
```

### Step 3 — Install packages

```bash
python setup.py
```

This installs all core packages and asks which AI providers you want.

Or install manually:

```bash
pip install -r requirements.txt
```

### Step 4 — Run

```bash
uvicorn main:app --reload --port 8000
```

### Step 5 — Open browser

```
http://localhost:8000
```

That's it! 🎉

---

## Connecting Your Database

### Connection String Format

**PostgreSQL**
```
postgresql://USERNAME:PASSWORD@HOST:5432/DATABASE
```

**MySQL**
```
mysql+pymysql://USERNAME:PASSWORD@HOST:3306/DATABASE
```

**SQLite**
```
sqlite:///path/to/your/database.db
```

> ⚠️ Special characters in password — encode them:
> `@` → `%40` | `#` → `%23` | `!` → `%21`

---

### Cloud Database Examples

| Provider | Where to find connection string |
|---|---|
| Supabase | Settings → Database → URI |
| Railway | Service → Connect → Database URL |
| Neon | Dashboard → Connection String |
| PlanetScale | Connect → Copy connection string |

---

### VPS / Private Server

If your DB is on a private server (port not exposed publicly), use SSH tunnel:

```bash
# Run in a separate terminal — keep it open
ssh -L 5432:localhost:5432 user@your-server-ip

# Then connect using localhost
postgresql://user:password@localhost:5432/dbname
```

---

## AI Provider Setup

ChummaQuery supports 11+ AI providers. Enter your API key in the sidebar.

| Provider | Where to get key |
|---|---|
| OpenAI | platform.openai.com |
| Anthropic (Claude) | console.anthropic.com |
| Google Gemini | aistudio.google.com |
| Groq | console.groq.com |
| Mistral | console.mistral.ai |
| DeepSeek | platform.deepseek.com |
| Ollama (Free/Local) | ollama.ai — no key needed |

> 💡 **Recommended for beginners:** OpenAI `gpt-4o-mini` — cheap, fast, accurate.
> **Free option:** Ollama with `llama3` — runs fully local, no API key needed.

---

## Safe Write Feature

ChummaQuery is the **only NL2SQL tool** that protects you from accidental data loss.

When you type something like `delete all test users`:

1. ChummaQuery generates the DELETE SQL
2. Runs a SELECT first to find affected rows
3. Shows you exactly which records will be deleted
4. Waits for you to type `YES` (or `DELETE ALL` for large operations)
5. Archives deleted rows for **90 days** before executing
6. You can restore anytime from the **Recovery** panel

---

## Recovery

Click **Recovery** in the top bar to:
- See all archived deletions
- Search by name, email, etc.
- Preview records before restoring
- Restore with one click

---

## Folder Structure

```
ChummaQuery/
├── main.py                  ← FastAPI backend (all routes)
├── index.html               ← Frontend UI (single file)
├── requirements.txt
├── setup.py                 ← One-command installer
├── setup_git_hook.py        ← Security hook (blocks .env commits)
├── .env.example             ← Template (copy to .env)
├── .gitignore
│
└── core/
    ├── __init__.py
    ├── ai_engine.py         ← LLM providers + SQL agent
    ├── db_connector.py      ← DB connection + testing
    ├── schema_cache.py      ← Schema caching + table filtering
    ├── cache.py             ← Smart query cache with TTL
    ├── write_agent.py       ← Safe DELETE/UPDATE flow
    ├── archive.py           ← Encrypted row archiving
    ├── recovery.py          ← Restore archived rows
    ├── security.py          ← Fernet encryption
    └── query_history.py     ← Query history storage
```

---

## Security

- API keys stored only in your browser (localStorage)
- Connection strings never sent to any third party
- Deleted rows encrypted with Fernet before archiving
- Pre-commit git hook blocks accidental `.env` commits

Run this once to install the git hook:

```bash
python setup_git_hook.py
```

---

## Example Questions

**Read queries**
```
How many customers do we have?
இன்று எத்தனை orders வந்தது?
Show top 5 cooks by rating
What is revenue this month?
Yenna revenue last week?
आज कितने orders deliver हुए?
List all active cooks
```

**Write queries (with safety confirmation)**
```
Delete all test users
Remove orders where status is cancelled
```

---

## Tech Stack

| Layer | Tech |
|---|---|
| Backend | FastAPI + Python |
| Frontend | Vanilla HTML/CSS/JS (single file) |
| AI | LangChain SQL Agent |
| Database | SQLAlchemy (PostgreSQL / MySQL / SQLite) |
| Encryption | cryptography (Fernet) |
| Cache | In-memory with TTL |

---

## Contributing

PRs welcome! Built from Coimbatore 🇮🇳

```bash
git clone https://github.com/Sriram-Rajendran1/ChummaQuery.git
cd ChummaQuery
python -m venv .venv && .venv\Scripts\activate
python setup.py
uvicorn main:app --reload --port 8000
```

---

## License

MIT — free to use, modify, and distribute.

---

*"Chumma connect your DB and start asking questions."* 🔥