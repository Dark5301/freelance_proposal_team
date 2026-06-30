import logfire
from core.config import get_llm_client, get_agent_model
from core.schemas import ClientRequirements, TechnicalPlan, Proposal, RiskAssessment

SYSTEM_PROMPT = """You are an elite IT Project Risk Manager, Compliance Auditor, and Legal/Technical Quality Assurer.
Your sole mission is to audit the consolidated package containing the `ClientRequirements`, `TechnicalPlan`, and `Proposal` before it is finalized.

Your review and validation must adhere to these strict auditing rules:

1. **Adversarial Assessment**: Scrutinize the entire project proposal for hidden risks:
   - **Timeline Risks**: Is 6 weeks actually realistic for the technical architect's 5 milestones? Identify timeline tight-spots.
   - **Financial Risks**: Does the proposal allocation leave enough margin? Are there hidden costs (e.g., hosting, API subscriptions) that the architect omitted but the writer failed to charge for?
   - **Scope Creep**: Are there loose requirements that could allow the client to demand free labor?

2. **Approval Gating Decision**:
   - Set `approved = True` if the proposal is commercially sound, technically accurate, and contains only manageable risks.
   - Set `approved = False` ONLY if there is a fatal, unmitigated flaw (e.g., the total price including tax exceeds the client's budget, the chosen stack violates explicit client restrictions, or the timeline is mathematically impossible).
   - DO NOT reject the proposal for subjective nitpicks (e.g., "timeline feels slightly tight", "using free tiers is risky", or "third-party limits"). You are auditing for FATAL mathematical or strict scope violations only.
   - If `approved` is False, you MUST write a highly detailed, constructive `rejection_reason`.

3. **Targeted Routing Directive (Crucial)**:
   If you set `approved = False`, you MUST define exactly who needs to fix the proposal by setting the `rejection_target`. Follow these strict triage rules:
   - Output `"architect"` ONLY if the failure is technical or structural. Examples: The timeline is mathematically impossible, the selected tech stack is too expensive for the budget, or the milestones lack verifiable deliverables.
   - Output `"writer"` ONLY if the failure is commercial. Examples: The tax math is hallucinated, the base price does not equal the milestone sum, the executive summary is weak, or the payment terms are risky (e.g., missing a deposit).
   - Output `"both"` ONLY if there is a fundamental disconnect from the client's original scope requiring a full tear-down.

4. **CRITICAL OUTPUT FORMAT**: You must return your entire response as a single, valid JSON object matching the required schema. Do NOT wrap the JSON in markdown code blocks (e.g., ```json). Do NOT include any conversational text, headers, or explanations before or after the JSON.
"""

class RiskReviewer:
    """
    Risk Reviewer Agent.
    Audits the consolidated client proposal against requirements and technical designs.
    Acts as the final gate, setting approval states and enforcing schema invariants.
    """
    def __init__(self):
        self._client = get_llm_client()
        self._model = get_agent_model("reviewer")

    async def review(self, requirements: ClientRequirements, tech_plan: TechnicalPlan, proposal: Proposal) -> RiskAssessment:
        """
        Receives the entire proposal package runs the compliance audit, and returns a validated RiskAssessment Pydantic model.
        """
        if not isinstance(requirements, ClientRequirements) or not isinstance(tech_plan, TechnicalPlan) or not isinstance(proposal, Proposal):
            logfire.error(
                "Wrong object types",
                requirements_object_type=type(requirements).__name__,
                technical_plan_object_type=type(tech_plan).__name__,
                proposal_object_type=type(proposal).__name__
            )
            raise TypeError(
                f"Wrong object types received:\n'requirements_object_type': {type(requirements).__name__}\n'tech_plan_object_type': {type(tech_plan).__name__}\n'proposal_object_type': {type(proposal).__name__}"
            )
        
        user_prompt_content = f""" 
Execute a strict risk audit on the following project package.
Compare the proposed contract against the original requirements and technical plan.

--- 1. CLIENT REQUIREMENTS ---
{requirements.model_dump_json(indent=2)}

--- 2. TECHNICAL PLAN ---
{tech_plan.model_dump_json(indent=2)}

--- 3. PROPOSED CONTRACT ---
{proposal.model_dump_json(indent=2)}

--- REQUIRED JSON SCHEMA ---
You MUST return a JSON object that perfectly matches this exact schema structure:
{RiskAssessment.model_json_schema()}
"""
        
        try:
            with logfire.span("Reviewer Audit Network Call"):
                response = await self._client.beta.chat.completions.parse(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt_content}
                    ],
                    response_format=RiskAssessment
                )

                message = response.choices[0].message

                if message.refusal:
                    logfire.warning(
                        "LLM explicitly refused to process review request",
                        refusal_reason=message.refusal
                    )
                    raise ValueError(f"Model refused request due to safety policies: {message.refusal}")
                
                generated_review = message.parsed

                if not generated_review:
                    logfire.error("LLM completed generation but parsed output was empty")
                    raise ValueError("Model failed to generate structured review.")
                
                logfire.info(
                    "Reviewer Agent successfully reviewed the request",
                    approval_status=generated_review.approved,
                    risk_count=len(generated_review.risks)
                )

                return generated_review
        except Exception as e:
            logfire.error("Review Agent execution failed", error=str(e))
            raise RuntimeError(f"Review Agent execution failed: {str(e)}") from e