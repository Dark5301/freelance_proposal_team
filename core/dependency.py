from dataclasses import dataclass
from tavily import AsyncTavilyClient

@dataclass(frozen=True)
class AppDependency:
    tavily_client: AsyncTavilyClient