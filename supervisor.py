import logfire
from typing import Optional, Literal
from agents.analyst import RequirementsAnalyst
from agents.architect import TechnicalArchitect
from agents.writer import ProposalWriter
from agents.reviewer import RiskReviewer
from core.schemas import FinalProposal, ClientRequirements, TechnicalPlan, Proposal, RiskAssessment

class OrchestrationError(Exception):
    """
    Raised when the multi-agent proposal pipeline fails.
    Wraps underlying agent or network exceptions.
    """
    pass

class MaxAuditCyclesExceededError(Exception):
    """
    Raised when the supervisor exceeds the maximum allowed review feedback loops.
    """
    pass

class ProposalSupervisor:
    """
    State Machine Orchestrator for the Multi-Agent Proposal Team.
    Executes sequential node transitions, manages state persistence across runs, and runs a self-healing audit loop with strict cycle limits.
    """
    def __init__(
            self,
            analyst: RequirementsAnalyst,
            architect: TechnicalArchitect,
            writer: ProposalWriter,
            reviewer: RiskReviewer,
            max_review_cycles: int = 3
    ):
        self._max_review_cycles = max_review_cycles
        self._analyst = analyst
        self._architect = architect
        self._writer = writer
        self._reviewer = reviewer

    async def generate_proposal(self, raw_client_inquiry: str) -> FinalProposal:
        """
        Main orchestration loop executing the state machine transitions.
        """

        logfire.info("Starting multi-agent proposal generation pipeline")
        
        requirements: ClientRequirements = await self._analyst.analyse(raw_client_inquiry)

        cycle_count: int = 0
        rejection_reason: Optional[str] = None
        rejection_target: Optional[Literal["architect", "writer", "both"]] = None
        tech_plan: Optional[TechnicalPlan] = None
        draft_proposal: Optional[Proposal] = None 
        audit: Optional[RiskAssessment] = None

        while cycle_count < self._max_review_cycles:
            cycle_count += 1

            with logfire.span("Orchestration Cycle", cycle=cycle_count, is_retry=(cycle_count > 1)):
                try:
                    if tech_plan is None or rejection_target in ["architect", "both"]:
                        tech_plan = await self._architect.design(requirements, feedback=rejection_reason)

                    if draft_proposal is None or rejection_target in ["writer", "both"]:
                        draft_proposal = await self._writer.write_proposal(requirements, tech_plan, feedback=rejection_reason)

                    audit = await self._reviewer.review(requirements, tech_plan, draft_proposal)

                    if audit.approved:
                        break
                    else:
                        rejection_target = audit.rejection_target
                        rejection_reason = audit.rejection_reason
                except Exception as e:
                    logfire.error("Orchestration cycle failed", cycle=cycle_count, error=str(e))
                    raise OrchestrationError(
                        f"Proposal generation failed on cycle {cycle_count}."
                        f"Underlying cause: {str(e)}"
                    ) from e
                
        if not tech_plan or not draft_proposal or not audit:
            raise OrchestrationError("Critical state failure: Pipeline exited without generating artifacts.")
        
        if not audit.approved:
            error_msg = (
                f"Pipeline aborted: Exceeded {self._max_review_cycles} cycles."
                f"Last Rejection: {audit.rejection_reason}"
            )
            logfire.error(error_msg)
            raise MaxAuditCyclesExceededError(error_msg)
        
        return FinalProposal(
            requirements=requirements,
            technical_plan=tech_plan,
            commercial_proposal=draft_proposal,
            risk_assessment=audit
        )