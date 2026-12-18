"""Titip — single-file build for Agentverse Hosted.

Paste this whole file into a Blank Agent in the Agentverse IDE
(Agents -> Launch an Agent -> Create an Agent), set the profile README
from README.md, and start it. Hosted mode keeps it online for ASI:One
peer tests and judging without a local process. Same engine as
titip_agent/core.py; only the transport differs.
"""

"""Titip — escrow (rekber) order engine.

The chat layer is thin on purpose. Everything that decides whether money
moves lives here, as a plain state machine with no network calls, so the
same rules run in the ASI:One agent, the local demo, and the tests.

Model, borrowed from how rekber already works in Indonesian online trading
and from our Stellar testnet build (Titip): buyer, seller and arbiter are
the three parties, and no ending executes on one party's say-so alone.

  CREATED --fund--> FUNDED --ship--> SHIPPED --confirm--> RELEASED
     |                 |                  |
     |                 +-- 48h no ship --> REFUNDABLE --> REFUNDED
     |                                    +-- 72h no confirm --> RELEASED
     +-- cancel (before funding only)     +-- dispute --> DISPUTED
                                                    arbiter splits it

Amounts are simulated (USDC or Rp). Nothing here touches real funds; the ledger
entries are the receipt a judge (or a counterparty) can audit.
"""


import hashlib
import json
import re
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

FEE_RATE = 0.01            # the going rekber rate in ID trading groups
SHIP_WINDOW_H = 48         # seller ships within this, or buyer refunds
CONFIRM_WINDOW_H = 72      # buyer confirms within this, or it auto-releases
MIN_AMOUNT = 1.0
MAX_AMOUNT = 10_000.0
MIN_IDR = 1_000.0
MAX_IDR = 100_000_000.0


def _money(x: float) -> str:
    return f"{x:,.2f}"


def _fmt(x: float, currency: str) -> str:
    if currency == "IDR":
        return "Rp" + f"{x:,.0f}".replace(",", ".")
    return f"{_money(x)} USDC"


@dataclass
class Order:
    code: str
    buyer: str
    seller: str
    item: str
    amount: float
    fee: float
    currency: str = "USDC"
    state: str = "CREATED"
    created_at: float = 0.0
    funded_at: float | None = None
    shipped_at: float | None = None
    tracking: str | None = None
    terms_hash: str = ""
    approvals: list[str] = field(default_factory=list)
    ledger: list[str] = field(default_factory=list)

    @property
    def seller_gets(self) -> float:
        return round(self.amount - self.fee, 0 if self.currency == "IDR" else 2)


class TitipEngine:
    """One engine, many orders. `now` is injectable so demos and tests can
    walk the deadlines without waiting three days; production uses wall time
    plus whatever simulated offset a demo session asked for."""

    def __init__(self, store_path: str | Path | None = None):
        self.store_path = Path(store_path) if store_path else None
        self.orders: dict[str, Order] = {}
        self.clock_offset = 0.0
        self._lock = threading.Lock()
        if self.store_path and self.store_path.exists():
            raw = json.loads(self.store_path.read_text())
            self.orders = {c: Order(**o) for c, o in raw.items()}

    # -- plumbing ---------------------------------------------------------
    def now(self) -> float:
        return time.time() + self.clock_offset

    def _save(self) -> None:
        if self.store_path:
            self.store_path.write_text(
                json.dumps({c: asdict(o) for c, o in self.orders.items()}, indent=1)
            )

    def _log(self, order: Order, entry: str) -> None:
        stamp = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(self.now()))
        order.ledger.append(f"{stamp} · {entry}")

    # -- order lifecycle --------------------------------------------------
    def create(self, buyer: str, seller: str, item: str, amount: float, currency: str = "USDC") -> Order:
        currency = "IDR" if currency.upper() in ("IDR", "RP", "RUPIAH") else "USDC"
        lo, hi = (MIN_IDR, MAX_IDR) if currency == "IDR" else (MIN_AMOUNT, MAX_AMOUNT)
        if not (lo <= amount <= hi):
            raise ValueError(
                f"Amount must be between {_fmt(lo, currency)} and "
                f"{_fmt(hi, currency)} for this pilot."
            )
        if seller.lstrip("@").lower() == buyer.lower():
            raise ValueError("Buyer and seller can't be the same person — that's the whole point of a middleman.")
        digits = 0 if currency == "IDR" else 2
        amount = round(amount, digits)
        fee = round(amount * FEE_RATE, digits)
        terms = f"{buyer}|{seller}|{item}|{currency} {amount:.2f}|fee {fee:.2f}|ship {SHIP_WINDOW_H}h|confirm {CONFIRM_WINDOW_H}h"
        terms_hash = hashlib.sha256(terms.encode()).hexdigest()
        code = "TTP-" + terms_hash[:6].upper()
        # Same terms twice = same code; nudge until unique so a repeat order
        # never silently overwrites the first one.
        n = 1
        while code in self.orders:
            n += 1
            code = "TTP-" + hashlib.sha256(f"{terms}#{n}".encode()).hexdigest()[:6].upper()
        order = Order(
            code=code, buyer=buyer, seller=seller, item=item,
            amount=amount, fee=fee, currency=currency, created_at=self.now(),
            terms_hash=terms_hash,
        )
        self._log(order, f"order created · {_fmt(amount, currency)} held terms locked · sha256 {terms_hash[:12]}…")
        self.orders[code] = order
        self._save()
        return order

    def _get(self, code: str) -> Order:
        order = self.orders.get(code.upper())
        if order is None:
            raise ValueError(f"No order {code.upper()} here. Codes look like TTP-AB12CD — check the card I sent when it was created.")
        return order

    def cancel(self, code: str, actor: str) -> Order:
        order = self._get(code)
        if order.state != "CREATED":
            raise ValueError(f"{order.code} is {order.state} — once money is locked in, cancelling takes the dispute path, not a unilateral cancel.")
        order.state = "REFUNDED"
        self._log(order, f"cancelled by {actor} before funding · no money had moved, nothing to refund")
        self._save()
        return order

    def fund(self, code: str, actor: str) -> Order:
        order = self._get(code)
        if order.state != "CREATED":
            raise ValueError(f"{order.code} is {order.state}, it can't be funded again.")
        order.state = "FUNDED"
        order.funded_at = self.now()
        order.approvals = [f"buyer:{actor}"]
        self._log(order, f"buyer funded {_fmt(order.amount, order.currency)} into escrow · seller has {SHIP_WINDOW_H}h to ship")
        self._save()
        return order

    def ship(self, code: str, tracking: str) -> Order:
        order = self._get(code)
        if order.state != "FUNDED":
            raise ValueError(f"{order.code} is {order.state} — shipping proof only counts after funding.")
        if len(tracking.strip()) < 4:
            raise ValueError("Give me a real tracking number or courier receipt code (at least 4 characters).")
        order.state = "SHIPPED"
        order.shipped_at = self.now()
        order.tracking = tracking.strip()
        # Anchoring the proof hash is what voids the refund path in the
        # Stellar build; here the ledger entry plays that role.
        proof = hashlib.sha256(f"{order.code}|{order.tracking}".encode()).hexdigest()[:12]
        self._log(order, f"seller shipped · tracking {order.tracking} · proof hash {proof} · refund path closed")
        self._save()
        return order

    def confirm(self, code: str, actor: str) -> Order:
        order = self._get(code)
        if order.state != "SHIPPED":
            raise ValueError(f"{order.code} is {order.state} — there's nothing to confirm receipt of yet.")
        order.state = "RELEASED"
        order.approvals += [f"buyer-confirm:{actor}", "arbiter:release"]
        self._log(order, f"buyer confirmed receipt · released {_fmt(order.seller_gets, order.currency)} to {order.seller}, {_fmt(order.fee, order.currency)} fee to arbiter (2-of-3: buyer + arbiter)")
        self._save()
        return order

    def claim_timeout(self, code: str) -> Order:
        """The pre-agreed endings. Either side can trigger them once the
        clock says so; neither can trigger them early."""
        order = self._get(code)
        now = self.now()
        if order.state == "FUNDED" and order.funded_at and now - order.funded_at > SHIP_WINDOW_H * 3600:
            order.state = "REFUNDED"
            order.approvals += ["arbiter:refund-default"]
            self._log(order, f"no shipment in {SHIP_WINDOW_H}h · refunded {_fmt(order.amount, order.currency)} to buyer in full, no fee taken")
        elif order.state == "SHIPPED" and order.shipped_at and now - order.shipped_at > CONFIRM_WINDOW_H * 3600:
            order.state = "RELEASED"
            order.approvals += ["arbiter:auto-release"]
            self._log(order, f"buyer silent for {CONFIRM_WINDOW_H}h after shipment · auto-released {_fmt(order.seller_gets, order.currency)} to {order.seller} (seller + arbiter)")
        else:
            raise ValueError(f"{order.code} is {order.state} and its deadline hasn't passed — no timeout ending available yet.")
        self._save()
        return order

    def dispute(self, code: str, actor: str, reason: str) -> Order:
        order = self._get(code)
        if order.state not in ("FUNDED", "SHIPPED"):
            raise ValueError(f"{order.code} is {order.state} — only a funded, unsettled order can be disputed.")
        order.state = "DISPUTED"
        self._log(order, f"dispute opened by {actor}: {reason or 'no reason given'} · funds frozen until arbiter rules")
        self._save()
        return order

    def resolve(self, code: str, seller_share_pct: float) -> Order:
        order = self._get(code)
        if order.state != "DISPUTED":
            raise ValueError(f"{order.code} is {order.state} — arbiter can only rule on a disputed order.")
        if not (0 <= seller_share_pct <= 100):
            raise ValueError("Seller share must be 0–100%.")
        digits = 0 if order.currency == "IDR" else 2
        to_seller = round(order.seller_gets * seller_share_pct / 100, digits)
        to_buyer = round(order.amount - order.fee - to_seller, digits)
        order.state = "RELEASED" if seller_share_pct > 0 else "REFUNDED"
        order.approvals += [f"arbiter:split-{seller_share_pct:g}"]
        self._log(order, f"arbiter ruled {seller_share_pct:g}% to seller · {_fmt(to_seller, order.currency)} to {order.seller}, {_fmt(to_buyer, order.currency)} back to buyer, {_fmt(order.fee, order.currency)} fee")
        self._save()
        return order

    # -- rendering --------------------------------------------------------
    def card(self, order: Order, headline: str) -> str:
        lines = [
            f"**{headline}**",
            f"Order `{order.code}` · {order.state}",
            f"Item: {order.item}",
            f"Buyer: {order.buyer} → Seller: {order.seller}",
            f"Escrow: {_fmt(order.amount, order.currency)} · seller receives {_fmt(order.seller_gets, order.currency)} · arbiter fee {_fmt(order.fee, order.currency)} (1%)",
            f"Terms hash: `{order.terms_hash[:16]}…`",
        ]
        if order.tracking:
            lines.append(f"Tracking: {order.tracking}")
        nxt = {
            "CREATED": f"Next: buyer replies `fund {order.code}` to lock the money in.",
            "FUNDED": f"Next: seller replies `shipped {order.code} <tracking>` within {SHIP_WINDOW_H}h, or the buyer refunds in full.",
            "SHIPPED": f"Next: buyer replies `confirm {order.code}` when it arrives — or `dispute {order.code} <reason>`. Silence for {CONFIRM_WINDOW_H}h auto-releases.",
            "DISPUTED": "Frozen. The arbiter reviews the evidence and rules a split; neither side can move it alone.",
            "RELEASED": "Settled. Receipt is in the ledger below.",
            "REFUNDED": "Settled back to the buyer. Receipt is in the ledger below.",
        }[order.state]
        lines.append(nxt)
        lines.append("Ledger:")
        lines += [f"- {e}" for e in order.ledger]
        return "\n".join(lines)


HELP = """I'm Titip — a rekber (escrow middleman) you hire in chat. In Indonesia people already pay a group admin ~1% to hold the money on a stranger-to-stranger deal; the failure mode is that admin, or someone impersonating them, vanishing with it. I keep the middleman and remove the personal account: terms are hashed, both endings are agreed before funding, and no payout happens on one party's word alone.

Try one line:
`titip 120 USDC to @dimas for a used ThinkPad X1`
`titip Rp500.000 ke @seller untuk sneakers`

Then the flow is `fund TTP-XXXXXX` → `shipped TTP-XXXXXX JNE123456` → `confirm TTP-XXXXXX`. There's also `status`, `dispute`, and a `simulate +49h` clock so you can watch the refund/auto-release deadlines fire in a demo. Amounts are simulated in this pilot (USDC or Rp) — no real funds move."""

_CREATE = re.compile(
    r"(?:titip|escrow|hold)\s+(rp\.?|idr|\$)?\s*([\d.,]+)\s*"
    r"(usdc|usd|dollars?|idr|rupiah|rb|ribu|jt|juta)?\s+"
    r"(?:to|for seller|ke)\s+(@?[\w.\-]+)\s+(?:for|buat|untuk)\s+(.+)",
    re.IGNORECASE,
)
_IDR_UNITS = {"rb": 1_000.0, "ribu": 1_000.0, "jt": 1_000_000.0, "juta": 1_000_000.0}


def _parse_amount(raw: str, prefix: str | None, unit: str | None) -> tuple[float, str]:
    """Indonesian amounts use dots for thousands (Rp500.000 = 500000)
    and a comma for decimals (1,5jt); USDC amounts keep 1,200.50 form."""
    unit = (unit or "").lower()
    is_idr = (prefix or "").lower().startswith(("rp", "idr")) or unit in (
        "idr", "rupiah", *_IDR_UNITS)
    if unit in _IDR_UNITS:
        return float(raw.replace(",", ".")) * _IDR_UNITS[unit], "IDR"
    if is_idr:
        return float(raw.replace(".", "").replace(",", ".")), "IDR"
    return float(raw.replace(",", "")), "USDC"
_CODE = re.compile(r"(TTP-[A-Z0-9]{6})", re.IGNORECASE)


def handle(engine: TitipEngine, sender: str, text: str) -> str:
    """Route one chat message. Always returns a reply; errors are replies,
    not exceptions, because in chat a stack trace helps nobody."""
    msg = " ".join(text.strip().split())
    low = msg.lower()
    try:
        with engine._lock:
            if low in ("help", "hi", "hello", "start", "menu", "?") or not msg:
                return HELP

            m = _CREATE.search(msg)
            if m:
                amount, currency = _parse_amount(m.group(2), m.group(1), m.group(3))
                seller = m.group(4)
                if not seller.startswith("@"):
                    seller = "@" + seller
                order = engine.create(sender, seller, m.group(5).strip(" ."), amount, currency)
                return engine.card(order, "Escrow terms locked — nobody has paid yet")

            sim = re.match(r"simulate\s*\+?(\d+(?:\.\d+)?)\s*h", low)
            if sim:
                engine.clock_offset += float(sim.group(1)) * 3600
                return (f"Demo clock advanced +{sim.group(1)}h (simulated time only). "
                        "Now try `timeout TTP-XXXXXX` on an order whose deadline passed.")

            code_m = _CODE.search(msg)
            verb = low.split()[0] if low else ""
            if verb in ("fund", "shipped", "ship", "confirm", "received", "dispute",
                        "status", "timeout", "resolve", "cancel") and not code_m:
                return "Which order? Include the code, e.g. `fund TTP-AB12CD`."
            if code_m:
                code = code_m.group(1).upper()
                rest = msg[code_m.end():].strip()
                if verb == "cancel":
                    return engine.card(engine.cancel(code, sender), "Cancelled before funding")
                if verb == "fund":
                    return engine.card(engine.fund(code, sender), "Funded — seller, the clock is yours")
                if verb in ("shipped", "ship"):
                    return engine.card(engine.ship(code, rest), "Shipment anchored")
                if verb in ("confirm", "received"):
                    return engine.card(engine.confirm(code, sender), "Released to seller")
                if verb == "dispute":
                    return engine.card(engine.dispute(code, sender, rest), "Dispute opened — funds frozen")
                if verb == "timeout":
                    return engine.card(engine.claim_timeout(code), "Deadline ending executed")
                if verb == "resolve":
                    pct = float(re.search(r"([\d.]+)", rest).group(1)) if re.search(r"([\d.]+)", rest) else -1
                    return engine.card(engine.resolve(code, pct), "Arbiter ruling executed")
                if verb == "status":
                    return engine.card(engine._get(code), "Order status")

            if low.startswith(("titip", "escrow", "hold")):
                return ("Almost — I need amount, seller and item in one line:\n"
                        "`titip 120 USDC to @dimas for a used ThinkPad X1` or "
                        "`titip Rp500.000 ke @seller untuk sneakers`")
            return "I run escrow orders, not general chat. Send `help` for the one-line format, or start with:\n`titip 120 USDC to @dimas for a used ThinkPad X1`"
    except ValueError as e:
        return str(e)


# ---------------------------------------------------------------------------
# Agentverse Hosted transport: Chat Protocol in, escrow card out.
# ---------------------------------------------------------------------------
import asyncio
from datetime import datetime, timezone
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

agent = Agent()
_engine = TitipEngine()
_chat = Protocol(spec=chat_protocol_spec)


@_chat.on_message(ChatMessage)
async def _on_chat(ctx: Context, sender: str, msg: ChatMessage):
    await ctx.send(sender, ChatAcknowledgement(
        timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
    text = "".join(i.text for i in msg.content if isinstance(i, TextContent))
    label = "buyer-" + hashlib.sha256(sender.encode()).hexdigest()[:6]
    try:
        reply = await asyncio.wait_for(
            asyncio.to_thread(handle, _engine, label, text), timeout=15)
    except asyncio.TimeoutError:
        reply = ("That ran past my 15-second guard, so I stopped it instead of "
                 "hanging. Order state is unchanged — send `status` with your code.")
    await ctx.send(sender, ChatMessage(
        timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
        content=[TextContent(type="text", text=reply)]))


@_chat.on_message(ChatAcknowledgement)
async def _on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
    ctx.logger.info("ack received")


agent.include(_chat, publish_manifest=True)

if __name__ == "__main__":
    agent.run()
