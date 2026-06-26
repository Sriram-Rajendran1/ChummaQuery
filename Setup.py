# ============================================================
# ChummaQuery — setup.py
# Run ONCE after cloning: python setup.py
# ============================================================

import subprocess
import sys

print("🤖 ChummaQuery — Setup Starting...")
print("=" * 60)

# Core packages (always needed)
CORE_PACKAGES = [
    # ── API Server ────────────────────────────────────────
    "fastapi",                # Core API framework
    "uvicorn",                # ASGI server
    "python-multipart",       # Form data support

    # ── LangChain Core ───────────────────────────────────
    "langchain",
    "langchain-core",
    "langchain-openai",       # Default provider (OpenAI / GPT)
    "langchain-community",    # SQL agent + tools
    "langchain-text-splitters",

    # ── Database ─────────────────────────────────────────
    "sqlalchemy",             # SQL toolkit (all DBs)
    "psycopg2-binary",        # PostgreSQL driver
    "pymysql",                # MySQL driver

    # ── Security + Encryption ────────────────────────────
    "cryptography",           # Fernet encryption (archive + security)

    # ── Utilities ────────────────────────────────────────
    "python-dotenv",
    "pandas",
    "openai",                 # Required by langchain-openai
    "tiktoken",               # Token counting
]

# Provider-specific packages (install based on what you use)
PROVIDER_PACKAGES = {
    "Anthropic (Claude)":   ["langchain-anthropic", "anthropic"],
    "Google Gemini":        ["langchain-google-genai", "google-generativeai"],
    "Mistral AI":           ["langchain-mistralai"],
    "Groq":                 ["langchain-groq"],
    "Cohere":               ["langchain-cohere", "cohere"],
    "Ollama (Local)":       ["langchain-ollama"],
    "AWS Bedrock":          ["langchain-aws", "boto3"],
    "Google Vertex AI":     ["langchain-google-vertexai"],
}

print("\n📦 Installing CORE packages...\n")
failed_core = []
for pkg in CORE_PACKAGES:
    print(f"  Installing {pkg}...", end=" ", flush=True)
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", pkg, "-q"],
        capture_output=True
    )
    if result.returncode == 0:
        print("✅")
    else:
        print("❌")
        failed_core.append(pkg)

print("\n" + "=" * 60)
print("\n🔌 Which AI providers do you want to use?")
print("(Press Enter to skip, type 'y' to install)\n")

failed_providers = []
for provider, packages in PROVIDER_PACKAGES.items():
    answer = input(f"  Install {provider}? (y/N): ").strip().lower()
    if answer == 'y':
        for pkg in packages:
            print(f"    Installing {pkg}...", end=" ", flush=True)
            result = subprocess.run(
                [sys.executable, "-m", "pip", "install", pkg, "-q"],
                capture_output=True
            )
            if result.returncode == 0:
                print("✅")
            else:
                print("❌")
                failed_providers.append(pkg)

print("\n" + "=" * 60)

# Summary
all_failed = failed_core + failed_providers
if all_failed:
    print(f"\n⚠️  These packages failed:")
    for pkg in all_failed:
        print(f"   pip install {pkg}")
else:
    print("\n✅ All packages installed successfully!")

print("""
🚀 Run ChummaQuery:
   uvicorn main:app --reload --port 8000
   Open: http://localhost:8000

📝 Notes:
   - AWS Bedrock needs AWS credentials configured separately
   - Ollama needs Ollama installed locally (ollama.ai)
   - LM Studio / vLLM need no extra packages (OpenAI-compatible API)
""")
print("=" * 60)