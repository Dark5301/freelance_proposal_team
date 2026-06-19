from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, Field, model_validator

class TaxLineItem(BaseModel):
    """Represents a localised tax or levy."""
    tax_name: str = Field(..., description="Name of the tax (e.g., GST, VAT, State Sales Tax)")
    rate_percentage: Decimal = Field(..., ge=0, le=100, description="Tax rate percentage")
    calculated_amount: Decimal = Field(..., ge=0, description="The calculated tax value")

class PricingDetails(BaseModel):
    """Safe financial calculation structure."""
    base_amount: Decimal = Field(..., ge=0, description="Base project cost before taxes")
    currency_code: str = Field("INR", min_length=3, max_length=3, description="ISO 4217 Currency Code (e.g., INR, USD)")
    taxes: List[TaxLineItem] = Field(default_factory=list, description="List of localised taxes applied")
    total_amount: Decimal = Field(..., ge=0, description="Total cost including all taxes")

    @model_validator(mode="after")
    def validate_total(self) -> "PricingDetails":
        """Ensures total matches base amount + sum of tax line items."""
        tax_sum = sum(item.calculated_amount for item in self.taxes)
        expected_total = self.base_amount + tax_sum
        # Allow small tolerance for decimal precision variances 
        if abs(self.total_amount - expected_total) > Decimal("0.01"):
            raise ValueError(
                f"Total amount ({self.total_amount}) does not match "
                f"base amount ({self.base_amount}) + taxes ({tax_sum})"
            )
        return self
    
class Milestone(BaseModel):
    """Hierarchical milestone phase representation."""
    phase_number: int = Field(..., ge=1, description="Sequential phase identifier")
    title: str = Field(..., min_length=3, description="Phase title (e.g., Database Schema Design)")
    description: str = Field(..., description="Scope details for this milestone")
    duration_weeks: Decimal = Field(..., gt=0, description="Estimated effort in weeks")
    deliverables: List[str] = Field(..., min_length=1, description="Clear, verifiable artifacts delivered")
    cost_allocation: Decimal = Field(..., ge=0, description="Amount allocated to this milestone phase")

class ClientRequirements(BaseModel):
    """Output from Requirements Analyst."""
    raw_inquiry: str = Field(..., description="The original client inquiry text")
    core_scope: List[str] = Field(..., min_length=1, description="Extracted core scope of work")
    out_of_scope: List[str] = Field(default_factory=list, description="Explicitly excluded features")
    timeline_constraints: str = Field(..., description="Extracted or assumed client timeline boundaries")
    target_budget: Optional[Decimal] = Field(None, ge=0, description="Extracted target budget if provided")

class TechnicalPlan(BaseModel):
    """Output from Technical Architect."""
    recommended_stack: List[str] = Field(..., description="Underlying languages, frameworks, and databases")
    architecture_style: str = Field(..., description="Monolithic, microservices, serverless, etc.")
    milestones: List[Milestone] = Field(..., min_length=1, description="Development phase breakdowns")
    technical_assumptions: List[str] = Field(..., description="Implicit architectural assumptions made")

class Proposal(BaseModel):
    """Output from Proposal Writer."""
    executive_summary: str = Field(..., description="High-level commercial hook and problem definition")
    milestones: List[Milestone] = Field(..., description="Phase breakdown referenced from technical plan")
    pricing: PricingDetails = Field(..., description="Complete commercial terms and breakdown")
    payment_terms: str = Field(..., description="SLA, billing milestone, and deposit requirements")

class RiskAssessment(BaseModel):
    """Output from Risk Reviewer."""
    identified_risks: List[str] = Field(..., description="List of technical, timeline, or financial risks")
    mitigation_strategies: List[str] = Field(..., description="Corresponding mitigation steps for each risk")
    approved: bool = Field(..., description="Whether the proposal passes risk and compliance checks")
    rejection_reason: Optional[str] = Field(None, description="Detailed critique if approved is False")

class FinalProposal(BaseModel):
    """Consolidated orchestration artifact outputted to client."""
    requirements: ClientRequirements
    technical_plan: TechnicalPlan
    commercial_proposal: Proposal
    risk_assessment: RiskAssessment