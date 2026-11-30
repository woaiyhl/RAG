import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIRECTORY = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIRECTORY / ".env")

class Settings:
    DEMO_MODE = os.getenv("DEMO_MODE", "false").lower() == "true"
    DATA_DIRECTORY = Path(os.getenv(
        "DATA_DIRECTORY", str(BACKEND_DIRECTORY / ("demo_data" if DEMO_MODE else "data"))
    )).resolve()
    DEMO_DAILY_LIMIT = int(os.getenv("DEMO_DAILY_LIMIT", "100"))
    DEMO_VISITOR_DAILY_LIMIT = int(os.getenv("DEMO_VISITOR_DAILY_LIMIT", "10"))
    DEMO_MAX_OUTPUT_TOKENS = int(os.getenv("DEMO_MAX_OUTPUT_TOKENS", "800"))
    DEMO_COOKIE_SECURE = os.getenv("DEMO_COOKIE_SECURE", "false").lower() == "true"
    RETRIEVAL_STRATEGY = os.getenv("RETRIEVAL_STRATEGY", "hybrid")
    RETRIEVAL_TOP_K = int(os.getenv("RETRIEVAL_TOP_K", "4"))
    RERANK_MODEL_NAME = os.getenv("RERANK_MODEL_NAME", "")
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
    OPENAI_API_BASE = os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")
    CHROMA_PERSIST_DIRECTORY = str(DATA_DIRECTORY / "chroma_db")
    
    # Embedding Model Configuration
    EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL_NAME", "text-embedding-3-small")
    
    # LLM Configuration
    LLM_MODEL_NAME = os.getenv("LLM_MODEL_NAME", "gpt-3.5-turbo")
    _llm_enable_thinking = os.getenv("LLM_ENABLE_THINKING")
    LLM_ENABLE_THINKING = (
        _llm_enable_thinking.lower() == "true" if _llm_enable_thinking is not None else None
    )
    
    # Mock Configuration
    USE_MOCK_RAG = os.getenv("USE_MOCK_RAG", "false").lower() == "true"
    
    def is_api_key_valid(self) -> bool:
        """Check if the API Key is valid (non-empty and ASCII only)."""
        if not self.OPENAI_API_KEY:
            return False
        if self.OPENAI_API_KEY.startswith("sk-xxxx"):
            return False
        # Check if it contains the default placeholder text
        if "在此处填入" in self.OPENAI_API_KEY:
            return False
        # Check for non-ASCII characters
        try:
            self.OPENAI_API_KEY.encode('ascii')
            return True
        except UnicodeEncodeError:
            return False
    
settings = Settings()
