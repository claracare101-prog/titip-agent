"""Offline smoke tests for the escrow engine. Run: python3 test_smoke.py
Exits non-zero on the first failure; prints one line per check."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from titip_agent.core import TitipEngine, handle

CHECKS = 0


def check(name: str, cond: bool) -> None:
    global CHECKS
    CHECKS += 1
    print(f"{'ok' if cond else 'FAIL'}  {name}")
    if not cond:
        sys.exit(1)


e = TitipEngine()

# Happy path, exact split: 120 -> seller 118.80, fee 1.20.
r = handle(e, "rani", "titip 120 USDC to @dimas for a used ThinkPad X1")
code = r.split("`")[1]
check("create returns order code", code.startswith("TTP-"))
check("fee is 1%", "118.80" in r and "1.20" in r)
check("cannot confirm before shipping", "nothing to confirm" in handle(e, "rani", f"confirm {code}"))
check("fund works", "FUNDED" in handle(e, "rani", f"fund {code}"))
check("cannot fund twice", "can't be funded again" in handle(e, "rani", f"fund {code}"))
check("ship needs real tracking", "tracking" in handle(e, "dimas", f"shipped {code} x"))
check("ship anchors proof", "SHIPPED" in handle(e, "dimas", f"shipped {code} JNE-8841205573"))
check("confirm releases", "RELEASED" in handle(e, "rani", f"confirm {code}"))
check("settled order is final", "only a funded" in handle(e, "rani", f"dispute {code} changed my mind"))

# Deadline refund: no shipment in 48h.
r = handle(e, "bimo", "titip 45 USDC to @sari for a mechanical keyboard")
c2 = r.split("`")[1]
handle(e, "bimo", f"fund {c2}")
check("timeout too early is refused", "hasn't passed" in handle(e, "bimo", f"timeout {c2}"))
handle(e, "bimo", "simulate +49h")
check("48h no-ship refunds in full", "REFUNDED" in handle(e, "bimo", f"timeout {c2}"))

# Auto-release: shipped, buyer silent 72h.
r = handle(e, "rani", "titip 80 USDC to @agus for a camera lens")
c3 = r.split("`")[1]
handle(e, "rani", f"fund {c3}")
handle(e, "agus", f"shipped {c3} SICEPAT-00991234")
handle(e, "agus", "simulate +73h")
check("72h silence auto-releases", "RELEASED" in handle(e, "agus", f"timeout {c3}"))

# Dispute split 60/40 on 200: fee 2.00, seller 118.80, buyer 79.20.
r = handle(e, "rani", "titip 200 USDC to @agus for a mirrorless camera body")
c4 = r.split("`")[1]
handle(e, "rani", f"fund {c4}")
handle(e, "agus", f"shipped {c4} JNE-111222333")
check("dispute freezes", "DISPUTED" in handle(e, "rani", f"dispute {c4} shutter torn"))
out = handle(e, "arbiter", f"resolve {c4} 60")
check("arbiter split math", "118.80" in out and "79.20" in out)

# Guards and parsing edges.
check("same-party deal refused", "same person" in handle(e, "dimas", "titip 10 USDC to @dimas for a cable"))
check("amount floor enforced", "between" in handle(e, "rani", "titip 0.50 USDC to @dimas for a cable"))
check("unknown code answered, not crashed", "No order" in handle(e, "rani", "status TTP-ZZZZZZ"))
check("malformed create gets format hint", "one line" in handle(e, "rani", "titip some money please"))
check("help explains rekber", "rekber" in handle(e, "rani", "help"))
check("repeat identical order gets fresh code",
      handle(e, "rani", "titip 120 USDC to @dimas for a used ThinkPad X1").split("`")[1] != code)

r = handle(e, "rani", "titip 30 USDC to @dimas for a phone case")
c5 = r.split("`")[1]
check("cancel before funding works", "REFUNDED" in handle(e, "rani", f"cancel {c5}"))
r = handle(e, "rani", "titip 30 USDC to @dimas for a phone charger")
c6 = r.split("`")[1]
handle(e, "rani", f"fund {c6}")
check("cancel after funding refused", "dispute path" in handle(e, "rani", f"cancel {c6}"))

print(f"\n{CHECKS} checks passed.")
