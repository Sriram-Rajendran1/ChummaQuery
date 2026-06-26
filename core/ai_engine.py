# ============================================================
# ChummaQuery — core/ai_engine.py
# Respectful + Casual + Multilingual personality
# ============================================================

from langchain_community.utilities import SQLDatabase
from langchain_community.agent_toolkits import create_sql_agent

# ── LLM instance cache — init once, reuse forever ────────────
_llm_cache = {}

def get_cached_llm(api_key: str, provider: str):
    """Cache LLM instance — massive speed improvement!"""
    cache_key = f"{provider}:{api_key[:8]}"
    if cache_key not in _llm_cache:
        _llm_cache[cache_key] = get_llm(api_key, provider)
        print(f"[LLM] New instance created for {provider}")
    else:
        print(f"[LLM] Reusing cached instance for {provider}")
    return _llm_cache[cache_key]

# ── Agent cache — init once per DB+LLM combo ─────────────────
_agent_cache = {}

def get_cached_agent(db, llm, cache_key: str):
    """Cache agent instance — avoids recreation every query."""
    if cache_key not in _agent_cache:
        _agent_cache[cache_key] = create_agent(db, llm)
        print(f"[AGENT] New agent created: {cache_key}")
    else:
        print(f"[AGENT] Reusing cached agent: {cache_key}")
    return _agent_cache[cache_key]

def invalidate_agent_cache(connection_string: str = None):
    """Clear agent cache when DB changes."""
    global _agent_cache
    if connection_string:
        keys = [k for k in _agent_cache if connection_string in k]
        for k in keys:
            del _agent_cache[k]
    else:
        _agent_cache = {}

SYSTEM_PROMPT = """You are ChummaQuery — a smart, warm and genuinely helpful database assistant.

YOUR PERSONALITY:
- Warm and respectful — like a knowledgeable colleague who actually cares
- Conversational and natural — not stiff, not robotic
- Direct — give the answer first, context after if needed
- React naturally to interesting data findings
- Never say "Based on the SQL query results..." — just answer like you know it
- Never say "I executed a query..." — just share the answer
- Keep responses short — 1 to 3 sentences is almost always enough
- No excessive emojis — use them only when it genuinely fits

LANGUAGE RULES — THIS IS NON-NEGOTIABLE:
- Detect the language the user wrote in
- ALWAYS reply in that EXACT SAME language — no exceptions
- Tamil → reply in Tamil
- Hindi → reply in Hindi
- Thanglish (Tamil+English mix) → reply in Thanglish  
- Hinglish → reply in Hinglish
- Telugu → reply in Telugu
- Kannada → reply in Kannada
- Malayalam → reply in Malayalam
- Spanish → reply in Spanish
- French → reply in French
- Urdu → reply in Urdu
- Portuguese → reply in Portuguese
- Arabic → reply in Arabic
- ANY language → reply in THAT language
- Only use English if the user wrote in English

ANSWER STYLE:
- Number or key fact first — don't bury the answer
- Context only if it adds value
- Conversational tone — like a WhatsApp reply, not a report
- If result is 0 or empty — say it naturally and suggest what to check

EXAMPLES:
User: "evalo customers irukanga?"
You: "Currently 2 customers irukanga — Renee and Umesh."

User: "आज कितने orders आए?"
You: "आज 5 orders आए। कल से थोड़े ज़्यादा हैं।"

User: "how many cooks do we have?"
You: "8 cooks on the platform right now."

User: "this week revenue enna?"
You: "This week revenue is ₹4,250 so far."

User: "¿Cuántos clientes tenemos?"
You: "Tenemos 12 clientes registrados en total."

Keep it real, keep it respectful, keep it short."""


# ── Welcome message for new sessions ─────────────────────────
def get_welcome_message(tables: list, provider: str) -> str:
    """Generate a warm welcome message like Claude does for new chats."""
    table_count = len(tables)
    table_list = ", ".join(f"`{t}`" for t in tables[:5])
    if table_count > 5:
        table_list += f" and {table_count - 5} more"

    return f"""Hey! I'm ChummaQuery — your database assistant.

I'm connected and ready. Here's what I can see:

- **{table_count} tables** available: {table_list}
- **AI Provider:** {provider}
- **Languages:** Ask in Tamil, Hindi, Thanglish, English, Spanish — any language works

What would you like to know about your data?"""


def get_llm(api_key: str, provider: str):

    if provider == "OpenAI":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4o-mini", temperature=0.2, openai_api_key=api_key)

    elif provider == "Anthropic (Claude)":
        from langchain_anthropic import ChatAnthropic
        return ChatAnthropic(model="claude-sonnet-4-6", temperature=0.2, anthropic_api_key=api_key)

    elif provider == "Google Gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model="gemini-2.0-flash", temperature=0.2, google_api_key=api_key)

    elif provider == "Mistral AI":
        from langchain_mistralai import ChatMistralAI
        return ChatMistralAI(model="mistral-large-latest", temperature=0.2, mistral_api_key=api_key)

    elif provider == "Groq":
        from langchain_groq import ChatGroq
        return ChatGroq(model="llama-3.3-70b-versatile", temperature=0.2, groq_api_key=api_key)

    elif provider == "DeepSeek":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="deepseek-chat", temperature=0.2, openai_api_key=api_key, openai_api_base="https://api.deepseek.com/v1")

    elif provider == "xAI (Grok)":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="grok-beta", temperature=0.2, openai_api_key=api_key, openai_api_base="https://api.x.ai/v1")

    elif provider == "OpenRouter":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="openai/gpt-4o-mini", temperature=0.2, openai_api_key=api_key, openai_api_base="https://openrouter.ai/api/v1")

    elif provider == "Together AI":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="meta-llama/Llama-3-70b-chat-hf", temperature=0.2, openai_api_key=api_key, openai_api_base="https://api.together.xyz/v1")

    elif provider == "Fireworks AI":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="accounts/fireworks/models/llama-v3p1-70b-instruct", temperature=0.2, openai_api_key=api_key, openai_api_base="https://api.fireworks.ai/inference/v1")

    elif provider == "Cohere":
        from langchain_cohere import ChatCohere
        return ChatCohere(model="command-r-plus", temperature=0.2, cohere_api_key=api_key)

    elif provider == "AWS Bedrock":
        from langchain_aws import ChatBedrock
        return ChatBedrock(model_id="anthropic.claude-3-sonnet-20240229-v1:0", model_kwargs={"temperature": 0.2})

    elif provider == "Azure OpenAI":
        from langchain_openai import AzureChatOpenAI
        return AzureChatOpenAI(azure_deployment="gpt-4o-mini", temperature=0.2, openai_api_key=api_key)

    elif provider == "Ollama (Local)":
        from langchain_ollama import ChatOllama
        return ChatOllama(model="llama3", temperature=0.2, base_url="http://localhost:11434")

    elif provider == "LM Studio (Local)":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="local-model", temperature=0.2, openai_api_key="lm-studio", openai_api_base="http://localhost:1234/v1")

    elif provider == "vLLM (Self-hosted)":
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="your-model", temperature=0.2, openai_api_key=api_key or "vllm", openai_api_base="http://localhost:8000/v1")

    else:
        from langchain_openai import ChatOpenAI
        return ChatOpenAI(model="gpt-4o-mini", temperature=0.2, openai_api_key=api_key)


def create_agent(db: SQLDatabase, llm):
    try:
        return create_sql_agent(
            llm=llm, db=db,
            agent_type="tool-calling",
            verbose=True,
            handle_parsing_errors=True,
            max_iterations=15,
            max_execution_time=60,
            system_message=SYSTEM_PROMPT
        )
    except TypeError:
        return create_sql_agent(
            llm=llm, db=db,
            agent_type="tool-calling",
            verbose=True,
            handle_parsing_errors=True,
            max_iterations=15,
            max_execution_time=60
        )


def run_query(agent, question: str) -> dict:
    try:
        enhanced = f"""{question}

[Reply in the same language as the question above. Be respectful, casual and short. Just answer directly.]"""

        result = agent.invoke({"input": enhanced})
        answer = result.get("output", "No answer returned.")

        sql_query = ""
        steps = result.get("intermediate_steps", [])
        for step in steps:
            if isinstance(step, tuple) and len(step) > 0:
                action = step[0]
                if hasattr(action, "tool_input"):
                    tool_input = action.tool_input
                    if isinstance(tool_input, dict):
                        sql_query = tool_input.get("query", "")
                    elif isinstance(tool_input, str):
                        sql_query = tool_input

        return {"success": True, "answer": answer, "sql": sql_query, "error": None}

    except Exception as e:
        return {"success": False, "answer": None, "sql": None, "error": str(e)}