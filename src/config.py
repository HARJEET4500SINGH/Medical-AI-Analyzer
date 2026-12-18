import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
INDEX = ROOT / ".local" / "references.npz"
load_dotenv(ROOT / ".env", interpolate=False)
# Raw graph state must never be automatically captured by tracing integrations.
for flag in ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING"):
    os.environ[flag] = "false"
KEY = os.getenv("NVIDIA_API_KEY", "").strip()
CHAT = os.getenv("NVIDIA_CHAT_MODEL", "nvidia/nemotron-3.5-bolt-e4b")
# Existing .env files may still contain the retired staging alias.
if CHAT == "stg/nvidia/nemotron-3.5-bolt-e4b":
    CHAT = "nvidia/nemotron-3.5-bolt-e4b"
EMBED = os.getenv("NVIDIA_EMBED_MODEL", "nvidia/nemotron-3.5-embed-1b")
LF = all(os.getenv(k) for k in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY"))
