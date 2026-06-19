import logfire 
from pathlib import Path 
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from openai import AsyncOpenAI
from tavily import AsyncTavilyClient

logfire.configure(
    service_name="freelance_proposal_team",
    send_to_logfire=True  # Will automatically fall back to console if token is missing
)

class AppSettings(BaseSettings):
    """
    Type-safe configuration loader.
    Centrailizes all API keys, model designations, and tool configurations.
    """
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parent / ".env"),
        env_file_encoding="utf-8",
        extra="ignore"
    )

    # API keys & Base URLs
    aicredits_api_key: str = Field(..., alias="AICREDITS_API_KEY")
    aicredits_base_url: str = Field("https://api.aicredits.in/v1", alias="AICREDITS_URL")

    # Tavily API key
    tavily_api_key: str = Field(..., alias="TAVILY_API_KEY")

    # Target models for individual agent personas
    analyst_model: str = Field("openai/gpt-4o-mini", alias="ANALYST_MODEL")
    architect_model: str = Field("anthropic/claude-sonnet-4", alias="ARCHITECT_MODEL")
    writer_model: str = Field("openai/gpt-4o-mini", alias="WRITER_MODEL")
    reviewer_model: str = Field("openai/gpt-4o", alias="REVIEWER_MODEL")

    # Global connection settings
    request_timeout_seconds: float = Field(60.0, alias="REQUEST_TIMEOUT_SECONDS")
    max_retries: int = Field(3, alias="MAX_RETRIES")

# Instantiate settings as a singleton
settings = AppSettings() # type: ignore

def get_llm_client() -> AsyncOpenAI:
    """
    Synchronous factory that validates configurations and returns a pre-configured, thread-safe AsyncOpenAI client with structural logging.
    """
    # 1. Fail-fast validation check
    if not settings.aicredits_api_key or settings.aicredits_api_key.startswith("your_actual"):
        logfire.error("LLM client initialisation failed: Invalid or missing AICREDITS_API_KEY", base_url=settings.aicredits_base_url)
        raise ValueError(
            "AICREDITS_API_KEY is not correctly set in the environment. "
            "Please configure a valid key."
        )
    
    # 2. Structured trace emission (safe metadata only)
    logfire.info(
        "Async LLM Client initialised successfully",
        base_url=settings.aicredits_base_url,
        timeout_seconds=settings.request_timeout_seconds,
        max_retries=settings.max_retries
    )

    # 3. Direct instantiation and return 
    return AsyncOpenAI(
        api_key=settings.aicredits_api_key,
        base_url=settings.aicredits_base_url,
        timeout=settings.request_timeout_seconds,
        max_retries=settings.max_retries
    )

def get_async_tavily_client() -> AsyncTavilyClient:
    """
    Synchronous factory that validates configurations and returns a pre-configured AsyncTavilyClient for non-blocking web search capabilities.
    """
    # 1. Fail-fast validation 
    if not settings.tavily_api_key or settings.tavily_api_key.startswith("your_actual"):
        logfire.error("Tavily async client initialisation failed: TAVILY_API_KEY is missing or default.")
        raise ValueError(
            "TAVILY_API_KEY is not correctly set in the environment or .env file. "
            "Please configure a valid key from Tavily."
        )
    
    # 2. Structured log emission (Safe metadata only)
    logfire.info("Async Tavily Client initialised successfully")

    # 3. Direct instantiation and return 
    return AsyncTavilyClient(api_key=settings.tavily_api_key)

def get_agent_model(agent_role: str) -> str:
    """
    Centralised registry mapping individual agent personas to their designated production model strings with runtime routing logs.
    """
    # Map roles directly to the validated Pydantic settings attributes
    mapping = {
        "analyst": settings.analyst_model,
        "architect": settings.architect_model,
        "writer": settings.writer_model,
        "reviewer": settings.reviewer_model
    }

    # Normalise input to avoid case-sensitivity bugs in routing 
    normalised_role = agent_role.strip().lower()

    # 1. Route validation 
    if normalised_role not in mapping:
        logfire.error("Model routing failed: Unregistered agent role requested", requested_role=agent_role)
        raise ValueError(
            f"Unknown agent role '{agent_role}'. "
            f"Supported roles are: {list(mapping.keys())}"
        )
    
    target_model = mapping[normalised_role]

    # 2. Emit structured routing metrics
    logfire.info(
        "Agent routed to model",
        agent_role=normalised_role,
        target_model=target_model
    )

    return target_model