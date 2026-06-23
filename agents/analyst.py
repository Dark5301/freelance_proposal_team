import logfire
from core.config import get_agent_model, get_llm_client
from core.schemas import ClientRequirements

SYSTEM_PROMPT = """You are an elite IT Business Analyst and Requirements Engineer specializing in software contracting.
Your core objective is to analyze messy, raw client project inquiries and extract a highly structured, professional requirements outline.

Analyze the client's input with high technical scrutiny:
1. **Core Scope**: Extract core features into concrete, verifiable functional requirements.
2. **Scope Protection (Out-of-Scope)**: Explicitly call out typical features that are OUT OF SCOPE for a project of this scale (e.g., if they ask for basic doctor scheduling, complex insurance API integration, real-time video calls, or PCI-compliant billing are OUT of scope unless explicitly requested). This protects the developer from scope creep.
3. **Timeline Constraints**: Identify constraints or project a highly realistic delivery range if they do not provide one.
4. **Target Budget**: Extract the financial boundary. If no budget is specified, default it to null (None).
"""

class RequirementsAnalyst:
    """
    Requirements Analyst Agent.
    Parses messy raw input into highly structured ClientRequirements structures
    using OpenAI's native Structured Outputs framework.
    """
    def __init__(self):
        self._client = get_llm_client()
        self._model = get_agent_model("analyst")

    async def analyse(self, raw_inquiry: str) -> ClientRequirements:
        """
        Processes a raw inquiry string and returns a validated ClientRequirements model.
        """
        clean_inquiry = raw_inquiry.strip()
        if not clean_inquiry:
            raise ValueError("Input client inquiry cannot be empty.")
        
        logfire.info(
            "Analyst node starting processing",
            model=self._model,
            inquiry_length=len(clean_inquiry)
        )

        try:
            with logfire.span("Analyst Structured Generation"):
                response = await self._client.beta.chat.completions.parse(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": f"Analyse this client inquiry:\n\n{clean_inquiry}"}
                    ],
                    response_format=ClientRequirements
                )

                message = response.choices[0].message

                if message.refusal:
                    logfire.warning(
                        "LLM explicitly refused to process the inquiry",
                        refusal_reason=message.refusal,
                        raw_inquiry=clean_inquiry
                    )
                    raise SecurityError(f"Model refused request due to safety policies: {message.refusal}")
                
                parsed_requirements = message.parsed

                if not parsed_requirements:
                    logfire.error("LLM completed generation but parsed output was empty")
                    raise ValueError("Model failed to generate structured Requirements schema.")
                
                parsed_requirements.raw_inquiry = clean_inquiry

                logfire.info(
                    "Analyst successfully extracted requirements",
                    extracted_scope_count=len(parsed_requirements.core_scope),
                    out_of_scope_count=len(parsed_requirements.out_of_scope)
                )

                return parsed_requirements
        except Exception as e:
            logfire.error("Requirements Analyst execution failed", error=str(e))
            raise RuntimeError(f"Analyst Agent execution failed: {str(e)}") from e
        
class SecurityError(Exception):
    pass