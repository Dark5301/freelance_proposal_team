import asyncio
import sys
import logfire
from core.config import settings
from agents.analyst import RequirementsAnalyst
from agents.architect import TechnicalArchitect
from agents.reviewer import RiskReviewer
from agents.writer import ProposalWriter
from supervisor import OrchestrationError, MaxAuditCyclesExceededError, ProposalSupervisor

async def interactive_session() -> None:
    """
    Bootstrap loader and interactive REPL loop for QA testing the Multi-Agent pipeline.
    Includes full system-level telemetry.
    """
    logfire.info("Bootstrapping multi-agent environment...")
    try:
        analyst_node = RequirementsAnalyst()
        architect_node = TechnicalArchitect()
        writer_node = ProposalWriter()
        reviewer_node = RiskReviewer()

        supervisor = ProposalSupervisor(
            analyst=analyst_node,
            architect=architect_node,
            writer=writer_node,
            reviewer=reviewer_node
        )
    except Exception as e:
        logfire.error("Fatal boot error: Failed to initialise agent network", error=str(e))
        print(f"\n[FATAL] Failed to initialise agent network: {str(e)}")
        sys.exit(1)

    print("\n" + "="*50)
    print("🤖 MULTI-AGENT PROPOSAL CLI INITIALIZED")
    print("Type 'exit' or 'quit' to shutdown the server.")
    print("="*50 + "\n")

    while True:
        try:
            raw_inquiry = input("\nClient Inquiry > ").strip()

            if raw_inquiry.lower() in ["exit", "quit"]:
                logfire.info("Interactive session closed by user.")
                print("\nShutting down cleanly. Good work today.")
                break
            if not raw_inquiry:
                continue

            logfire.info("Received client inquiry", text=raw_inquiry)
            print("\n[SYSTEM] Orchestrating agents. Please wait...")

            with logfire.span("Proposal Execution Lifecycle"):
                final_proposal = await supervisor.generate_proposal(raw_inquiry)

            output_file = "final_proposal.json"

            with open(output_file, "w", encoding="utf-8") as f:
                f.write(final_proposal.model_dump_json(indent=2))

            logfire.info("Successfully exported proposal to disk", destination=output_file)
            print(f"[SUCCESS] Proposal written to '{output_file}'!")
        
        except KeyboardInterrupt:
            logfire.info("Process interrupted by user (SIGINT)")
            print("\n\n[WARNING] Process interrupted by user (Ctrl+c). Exiting.")
        
        except MaxAuditCyclesExceededError as e:
            print(f"\n[AUDIT FAILURE] The pipeline could not reach a valid output within the cycle limit.")
            print(f"Details: {str(e)}")
            print("\nResetting environment for your next inquiry...")

        except OrchestrationError as e:
            print(f"\n[PIPELINE CRASH] The orchestration state machine encountered a fatal error.")
            print(f"Details: {str(e)}")
            print("\nResetting environment for your next inquiry...")

        except Exception as e:
            logfire.error("Unhandled REPL crash", error=str(e))
            print(f"\n[UNHANDLED CRASH] The pipeline threw an unexpected error: {str(e)}")

if __name__ == "__main__":
    try:
        asyncio.run(interactive_session())
    except Exception as bootstrap_error:
        logfire.error("Fatal boot error: Failed to bootstrap asyncio event loop", error=str(bootstrap_error))
        print(f"Failed to bootstrap asyncio event loop: {str(bootstrap_error)}")
        sys.exit(1)