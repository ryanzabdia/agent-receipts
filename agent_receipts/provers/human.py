"""Claims no machine can prove. They are never hidden: they go to the human, marked [LOOK]."""
from __future__ import annotations

from ..models import Claim, Evidence, Status
from . import Context, prover


@prover("judgment")
def prove_judgment(claim: Claim, ctx: Context) -> Evidence:
    return Evidence(Status.NEEDS_HUMAN, "judgment call, check this one yourself")
