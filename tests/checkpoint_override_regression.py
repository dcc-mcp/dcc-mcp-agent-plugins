"""Verify that an applied proof survives a failed resumed final readback."""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, sys.argv[1])
from checkpoint_plan import (  # noqa: E402
    Action,
    Batch,
    Binding,
    CheckpointBlocked,
    Proof,
    Readback,
    run_program,
)

binding = Binding(1234, 5678, "document")
actions = (Action("a", "A", {}), Action("b", "B", {}))
state = {"stage": 1}

def decide(current, completed):
    return Batch("batch", actions) if not completed else None

def dispatch(bound, batch_id, pending):
    return Readback(
        bound,
        {action.id: Proof("applied", {"ok": True}) for action in pending},
        state,
    )

def readback(bound, ids):
    proofs = {"a": Proof("applied", {"ok": True}), "b": Proof("not_applied", {"ok": True})}
    requested = {action.id for action in ids}
    return Readback(bound, {name: proof for name, proof in proofs.items() if name in requested}, state)

with TemporaryDirectory() as directory:
    blocked = False
    try:
        run_program(
            "program", binding, ("A", "B"), directory,
            decide=decide, dispatch=dispatch, readback=readback,
        )
    except CheckpointBlocked:
        blocked = True
    assert blocked, "missing final readback contradiction: run_program returned normally"
    journal = json.loads((Path(directory) / "batch-0000.json").read_text(encoding="utf-8"))
    assert journal["entries"]["a"]["status"] == "verified"
    assert journal["entries"]["b"]["status"] == "verified"
print("applied proof persisted before failed final readback")
