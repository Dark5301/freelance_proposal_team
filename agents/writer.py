import logfire
from decimal import Decimal
from typing import List, Optional
from core.config import get_llm_client, get_agent_model
from core.schemas import ClientRequirements, TechnicalPlan, Proposal, Milestone

SYSTEM_PROMPT = """You are an elite IT Sales Director and Commercial Account Executive specializing in high-value software contracting.
Your core objective is to ingest a `ClientRequirements` document and a `TechnicalPlan` and compile them into a persuasive, legally-sound `Proposal`.

Your proposal generation must adhere to these strict execution rules:

1. **Executive Summary**: Write a compelling, business-value-focused summary. 
   - Define the client's current business pain points (e.g., patient scheduling delays) and present your engineered solution as the ultimate modern solution.
   - Do not talk about code syntax here; focus on business results, automation, and user experience.

2. **Milestone Preservation**: You must preserve and reference the identical `Milestone` list designed by the Technical Architect.
   - Do not alter milestone titles, durations, or deliverables.
   - Ensure the milestone phase numbers remain in strict chronological order.

3. **Financial Math Constraints (Crucial)**:
   - You must construct a `PricingDetails` object that matches the mathematically verified base cost.
   - Apply a standard localized tax (e.g., 18% GST for INR currency, or 20% VAT for GBP, or 8% State Tax for USD). 
   - Generate explicit `TaxLineItem` elements representing the tax.
   - The total_amount MUST mathematically equal: base_amount + sum(calculated_tax_amounts).

4. **Payment Terms**: Outline realistic payment terms tied to verifiable milestones.
   - Example: "50% upfront mobilization deposit, 25% upon Phase 2 delivery, 25% upon final testing sign-off."
   - Explicitly define standard warranty windows and post-launch SLA support boundaries.

5. **CRITICAL OUTPUT FORMAT**: You must return your entire response as a single, valid JSON object matching the required schema. Do NOT wrap the JSON in markdown code blocks (e.g., ```json). Do NOT include any conversational text, headers, or explanations before or after the JSON.
"""

class ProposalWriter:
    """
    Proposal Writer Agent.
    Consolidates requirements and technical designs into a persuasive commerical proposal.
    Enforces absoulte mathematical alignment between milestone allocations and pricing totals.
    """
    def __init__(self):
        self._client = get_llm_client()
        self._model = get_agent_model("writer")

    def _calculate_base_price(self, milestones: List[Milestone]) -> Decimal:
        """
        HELPER: Deterministically sums up the cost allocation of all milestones.
        This provides a mathematically proven base price to prevent LLM rounding errors.
        """
        total = Decimal("0.0")
        for single_milestone in milestones:
            total += single_milestone.cost_allocation
        return total
    
    async def write_proposal(self, requirements: ClientRequirements, tech_plan: TechnicalPlan, feedback: Optional[str] = None) -> Proposal:
        """
        Synthesises requirements and tech plan, executes the structured LLM completion request, and outputs a fully populated Proposal model.
        """
        if not isinstance(requirements, ClientRequirements) or not isinstance(tech_plan, TechnicalPlan):
            logfire.error(
                "Expected ClientRequirements and TechnicalPlan type of objects",
                requirements_object_type=type(requirements).__name__,
                tech_plan_object_type=type(tech_plan).__name__
            )
            raise TypeError(f"Wrong object type received 'requirements': {type(requirements).__name__} 'tech_plan': {type(tech_plan).__name__}")
        
        calculated_base_price = self._calculate_base_price(tech_plan.milestones)

        user_prompt_content = f"""
        Please generate a professional commercial proposal. 
        Below are the raw client requirements and the verified technical architecture plan.

        --- CLIENT REQUIREMENTS ---
        {requirements.model_dump_json(indent=2)}

        --- TECHNICAL ARCHITECTURE PLAN ---
        {tech_plan.model_dump_json(indent=2)}

        --- STRICT FINANCIAL GUARDRAIL ---
        The mathematically verified base price for this project is EXACTLY ${calculated_base_price}. 
        You must use this exact number as the base amount in your pricing breakdown. 
        Do not attempt to add up the milestones yourself. Do not recalculate the total.
        
        --- REQUIRED JSON SCHEMA ---
        You MUST return a JSON object that perfectly matches this exact schema structure:
        {Proposal.model_json_schema()}
        """

        if feedback:
            user_prompt_content += (
                f"\n\n--- CRITICAL REVISION REQUIRED ---\n"
                f"Your previous submission was rejected by the Risk Auditor for the following reason:\n"
                f"\"{feedback}\"\n"
                f"You MUST adjust your output to resolve this specific issue."
            )

        try:
            with logfire.span("Writer Proposal API Network Cal."):
                response = await self._client.beta.chat.completions.parse(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt_content}
                    ],
                    response_format=Proposal
                )

                message = response.choices[0].message

                if message.refusal:
                    logfire.warning(
                        "LLM explicitly refused to process the proposal",
                        refusal_reason=message.refusal
                    )
                    raise ValueError(f"Model refused request due to safety policies: {message.refusal}")
                
                proposal = message.parsed

                if not proposal:
                    logfire.error("LLM completed generation but parsed output was empty")
                    raise ValueError("Model failed to generate structured client proposal schema.")
                
                if proposal.pricing.base_amount != calculated_base_price:
                    # 1. Log a warning, not an error. The system is fixing it, so we don't need a 3:00 AM pager alert.
                    logfire.warning(
                        "LLM hallucinated the base price. Executing self-healing override.",
                        original_base_price=calculated_base_price,
                        llm_base_price=proposal.pricing.base_amount
                    )
                    
                    # 2. Overwrite the hallucinated base amount with the strict Python-calculated baseline
                    proposal.pricing.base_amount = calculated_base_price
                    
                    # 3. Recalculate the total amount to guarantee the final math is flawless
                    # We sum the tax amounts (if any exist) and add them to the repaired base price
                    total_tax = sum(tax.calculated_amount for tax in proposal.pricing.taxes) if proposal.pricing.taxes else Decimal("0.0")
                    proposal.pricing.total_amount = proposal.pricing.base_amount + total_tax
                
                logfire.info(
                    "Writer Agent successfully built client proposal",
                    total_price=proposal.pricing.total_amount,
                    tax_applied=proposal.pricing.taxes[0] if proposal.pricing.taxes else None,
                    currency=proposal.pricing.currency_code
                )
                
                return proposal
        except Exception as e:
            logfire.error("Proposal Writer Agent execution failed", error=str(e))
            raise RuntimeError(f"Proposal Writer Agent execution failed: {str(e)}") from e
