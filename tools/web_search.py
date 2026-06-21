import asyncio 
import logfire
from typing import List, Union, Dict, Any, Literal
from tavily import AsyncTavilyClient

# Clean type contracts bound to Tavily's expected SDK inputs
SearchDepth = Literal["basic", "advanced", "fast", "ultra-fast"]
TimeRange = Literal["day", "week", "month", "year"]

class AsyncWebSearchTool:
    """
    Decoupled Asynchronous Web Search Service.
    Utilizes an injected AsyncTavilyClient to search for project benchmarks, 
    pricing, and technology stacks with structured logging.
    """
    def __init__(self, client: AsyncTavilyClient):
        # Strict dependency inversion: we only accept the exact client we need
        self._client = client
        self.MAX_QUERY_LENGTH = 400

    def _sanitize_query(self, query: str) -> str:
        """
        Cleans LLM-generated queries by removing hallucinated quotes 
        and truncating to safe API payload bounds.
        """
        clean = query.strip().strip('"').strip("'")
        if len(clean) > self.MAX_QUERY_LENGTH:
            logfire.warning(
                "Search query exceeded length limit. Truncating.", 
                original_length=len(clean), 
                max_allowed=self.MAX_QUERY_LENGTH
            )
            clean = clean[:self.MAX_QUERY_LENGTH].rsplit(" ", 1)[0]
        return clean
    
    async def _execute_single_search(
        self, query: str, max_results: int, search_depth: SearchDepth, time_range: TimeRange
    ) -> str:
        
        sanitized_query = self._sanitize_query(query)

        if not sanitized_query:
            logfire.warning("Search aborted: Query wiped during sanitization", original_query=query)
            return "Error: Sanitize step returned an empty query."
        
        logfire.info(
            "Dispatching Tavily search", query=sanitized_query, depth=search_depth, time_range=time_range
        )

        # Single Exit Point variable assignment
        final_result_text: str 

        try:
            with logfire.span("Tavily API Network Call", query=sanitized_query) as span:
                response: Dict[str, Any] = await self._client.search(
                    query=sanitized_query,
                    max_results=max_results,
                    search_depth=search_depth,
                    time_range=time_range, 
                    include_raw_content=False
                )
                
                results = response.get("results", [])
                span.set_attribute("results_count", len(results))

            if not results:
                final_result_text = f"### Query: '{sanitized_query}'\nNo relevant search results found."
            else:
                formatted_output = [f"### Results for Query: '{sanitized_query}'"]
                for idx, item in enumerate(results, start=1):
                    title = item.get("title", "Untitled Webpage")
                    url = item.get("url", "No URL Provided")
                    content = item.get("content", "No content snippet available.")

                    formatted_output.append(
                        f"**[{idx}] {title}**\n- Source URL: {url}\n- Summary: {content}\n"
                    )
                final_result_text = "\n".join(formatted_output)

        except Exception as e:
            # Capture network boundaries gracefully
            logfire.error("Tavily search execution failed", query=sanitized_query, error=str(e))
            final_result_text = f"### Query: '{sanitized_query}'\nSearch failed due to API error: {str(e)}"
        
        # Guaranteed single return path for static analysis tools
        return final_result_text
        
    async def execute(
        self, 
        queries: Union[str, List[str]], 
        max_results: int = 5, 
        search_depth: SearchDepth = "basic", 
        time_range: TimeRange = "year"
    ) -> str:
        """
        Entrypoint for the search tool.
        Supports single queries (str) or concurrent multi-queries (List[str]).
        """
        if isinstance(queries, list):
            if not queries:
                return "Error: Empty query list provided."
            
            logfire.info("Processing concurrent multi-query search", count=len(queries))
            tasks = [self._execute_single_search(q, max_results, search_depth, time_range) for q in queries]
            results = await asyncio.gather(*tasks)
            return "\n---\n".join(results)
        
        elif isinstance(queries, str):
            return await self._execute_single_search(queries, max_results, search_depth, time_range)
        
        logfire.error("Invalid query type provided", provided_type=type(queries).__name__)
        return "Error: Search queries must be a string or a list of strings."