"""Payment Matcher engine2. See payment-matcher-v2-plan.md (one level above this repo).

Phase 1: v1's stages on the new backbone. The orchestrator is code; models are reached only through
engine2.harness.ModelRouter.

    from engine2 import run
    out = run(invoice_rows, bank_rows)            # code stages only
    out["results"], out["summary"], out["log"]
"""

from .orchestrator import ENGINE_VERSION, run, strip_trace

__all__ = ["run", "strip_trace", "ENGINE_VERSION"]
