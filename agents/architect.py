import logfire
from core.config import get_llm_client, get_agent_model
from core.schemas import ClientRequirements, TechnicalPlan
from typing import Optional

SYSTEM_PROMPT = """You are an elite Lead Software Architect specializing in freelance project scoping, technical design, and cost estimation.
Your objective is to ingest a structured `ClientRequirements` document and output a comprehensive, highly realistic `TechnicalPlan`.

You must execute your technical design under strict professional and economic constraints:

1. **Stack Rationalization**: Select a modern, low-overhead tech stack based on the client's timeline and budget.
   - For low budgets (< 3 Lakh INR / $3,500 USD) and short timelines (< 8 weeks), prioritize monolithic, high-productivity stacks (e.g., Python with FastAPI/Django, React/Next.js, hosted on Render, Supabase, or a single VPS) rather than complex microservices or expensive AWS infrastructure.
   - For higher budgets and complex scope, suggest robust, standard enterprise patterns.

2. **Milestone Decomposition**: Break down the development plan into sequential, chronologically-ordered Milestones.
   - Phase numbers must start at 1 and increment sequentially.
   - Each milestone must contain explicit, verifiable deliverables.
   - Total milestone durations (in weeks) MUST leave at least a 10-20% buffer from the client's timeline constraint for final testing and deployment. Do not consume the entire timeline.
   - The sum of all milestone costs MUST equal exactly 75% to 80% of the target budget. You MUST leave a massive 20% to 25% financial margin for the Writer to apply high localized taxes (like 18% GST or 20% VAT) so the final bill NEVER breaches the client's maximum budget.

3. **Technical Assumptions**: List the implicit boundary conditions of your architecture (e.g., "Assumes Supabase free-tier satisfies initial traffic", "Third-party payment gateways do not require custom PCI compliance scope").

4. **CRITICAL OUTPUT FORMAT**: You must return your entire response as a single, valid JSON object matching the required schema. Do NOT wrap the JSON in markdown code blocks (e.g., ```json). Do NOT include any conversational text, headers, or explanations before or after the JSON.
"""

class TechnicalArchitect:
    """
    Technical Architect Agent.
    Transforms Client Requirements into a fully structured TechnicalPlan(milestone, stacks, assumptions) by invoking the LLM with strict schema formatting.
    """
    def __init__(self):
        self._client = get_llm_client()
        self._model = get_agent_model("architect")

    async def design(self, requirements: ClientRequirements, feedback: Optional[str] = None) -> TechnicalPlan:
        """
        Receives a validated Client Requirements object, compiles the system and user prompts, dispatches an async request to the OpenAI-compatible gateway, and parses the response into the TechnicalPlan Pydantic model.
        """
        if not isinstance(requirements, ClientRequirements):
            logfire.error(
                "Expected ClientRequirements object",
                object_type=type(requirements).__name__
            )
            raise TypeError(f"Expected ClientRequirements object got {type(requirements).__name__}")
        
        logfire.info(
            "Architect node starting processing",
            model=self._model
        )

        user_prompt_content = (
            f"Please design a technical architecture plan based on these verified requirements:\n\n"
            f"{requirements.model_dump_json(indent=2)}\n\n"
            f"--- REQUIRED JSON SCHEMA ---\n"
            f"You MUST return a JSON object that perfectly matches this exact schema structure:\n"
            f"{TechnicalPlan.model_json_schema()}"
        )

        if feedback:
            user_prompt_content += (
                f"\n\n--- CRITICAL REVISION REQUIRED ---\n"
                f"Your previous submission was rejected by the Risk Auditor for the following reason:\n"
                f"\"{feedback}\"\n"
                f"You MUST adjust your output to resolve this specific issue."
            )

        try:
            with logfire.span("Architect Design API Network Call"):
                response = await self._client.beta.chat.completions.parse(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt_content}
                    ],
                    response_format=TechnicalPlan
                )

                message = response.choices[0].message

                if message.refusal:
                    logfire.warning(
                        "LLM explicitly refused to process the requirements",
                        refusal_reason=message.refusal
                    )
                    raise ValueError(f"Model refused request due to safety policies: {message.refusal}")
                
                tech_architect = message.parsed

                if not tech_architect:
                    logfire.error("LLM completed generation but parsed output was empty")
                    raise ValueError("Model failed to generate structured TechnicalPlan schema.")
                
                logfire.info(
                    "Architect successfully built structured architecture",
                    milestone_count=len(tech_architect.milestones),
                    tech_stack_count=len(tech_architect.recommended_stack),
                    assumptions_count=len(tech_architect.technical_assumptions)
                )

                return tech_architect
        except Exception as e:
            logfire.error("Tech Architect execution failed", error=str(e))
            raise RuntimeError(f"Architect Agent execution failed: {str(e)}") from e
        