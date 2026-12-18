"""Scripted end-to-end walk: one clean deal, one refund-by-deadline,
one dispute split. Run: python3 demo.py"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from titip_agent.core import TitipEngine, handle

engine = TitipEngine()


def say(who: str, text: str) -> str:
    print(f"\n>>> {who}: {text}")
    reply = handle(engine, who, text)
    print(reply)
    return reply


# 1) The happy path a judge should see in 30 seconds.
r = say("buyer-rani", "titip 120 USDC to @dimas for a used ThinkPad X1")
code = r.split("`")[1]
say("buyer-rani", f"fund {code}")
say("dimas", f"shipped {code} JNE-8841205573")
say("buyer-rani", f"confirm {code}")

# 2) Seller never ships: 48h deadline refunds the buyer in full.
r = say("buyer-bimo", "titip 45 USDC to @sari for a mechanical keyboard")
code2 = r.split("`")[1]
say("buyer-bimo", f"fund {code2}")
say("buyer-bimo", "simulate +49h")
say("buyer-bimo", f"timeout {code2}")

# 3) Item arrives damaged: dispute freezes it, arbiter splits 60/40.
r = say("buyer-rani", "titip 200 USDC to @agus for a mirrorless camera body")
code3 = r.split("`")[1]
say("buyer-rani", f"fund {code3}")
say("agus", f"shipped {code3} SICEPAT-00991234")
say("buyer-rani", f"dispute {code3} shutter curtain torn, not as described")
say("arbiter", f"resolve {code3} 60")

print("\nDemo done: release, deadline refund, and dispute split all settled from chat lines alone.")
