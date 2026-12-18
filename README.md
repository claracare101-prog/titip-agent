# Titip — the rekber you hire in chat

Buy a used phone or a game account from a stranger in Indonesia and you
don't pay the seller first. You pay a **rekber** — usually the admin of
the WhatsApp, Telegram or forum group — who holds the money until the
goods arrive, forwards it, and keeps about 1%. It's been the social
solution since Kaskus forum trading around 2006.

It breaks one familiar way: the middleman, or someone impersonating a
known admin, vanishes with money sitting in one personal account.

Titip keeps the middleman and removes the personal account. You hire it
inside ASI:One with one line:

```
titip 120 USDC to @dimas for a used ThinkPad X1
```

## How a deal runs

1. **Terms lock first.** The agent hashes buyer, seller, item, amount,
   the 1% fee and both deadlines into a terms fingerprint and shows the
   exact split (seller 118.80 / fee 1.20 on 120) before anyone pays.
2. **`fund TTP-XXXXXX`** — buyer locks the money in. The seller now has
   48 hours to ship, or the buyer refunds in full, no fee taken.
3. **`shipped TTP-XXXXXX JNE-8841205573`** — the tracking proof is
   anchored in the order ledger. That entry is what closes the refund
   path, the same trick our Stellar testnet build uses on-chain.
4. **`confirm TTP-XXXXXX`** — buyer confirms, money releases
   (buyer + arbiter, 2-of-3). Buyer silent for 72h after shipment?
   It auto-releases to the seller, so a ghosting buyer can't hold a
   honest seller hostage either.
5. **`dispute TTP-XXXXXX <reason>`** — funds freeze. The arbiter rules
   a split; neither side can move a disputed order alone.

Every step appends to a ledger on the order card, so either party can
audit exactly what happened and when. Amounts are simulated USDC in
this pilot — no real funds move — while the state machine, deadlines
and split math are the real rules from the Stellar escrow build this
agent is adapted from.

## Why it's built this way

- **No LLM in the money path.** Replies are deterministic and land in
  milliseconds, well inside ASI:One's response window. A chat wrapper
  that improvises around other people's money is how escrow goes wrong.
- **Both endings agreed before funding.** Refund-if-never-ships and
  release-if-buyer-silent are fixed at creation, not negotiated after
  something goes sideways.
- **Deadlines execute, they don't plead.** `timeout TTP-XXXXXX` after
  a deadline passes runs the pre-agreed ending; before it passes, the
  agent refuses. `simulate +49h` exists so anyone can watch that in a
  demo instead of waiting two days.

## Run it

```
python3 agent.py --local-test "titip 120 USDC to @dimas for a used ThinkPad X1"
python3 demo.py        # clean deal + deadline refund + dispute split
python3 test_smoke.py  # 22 offline checks on the state machine
python3 agent.py       # live uAgent: Chat Protocol + Agentverse mailbox
```

Live mode needs `AGENT_SEED` in `.env` (see `.env.example`) and a
one-time mailbox connection to an Agentverse account from the Agent
Inspector. The seed fixes the `agent1q...` address, so it never changes
once set.

## Status

Built for Merry Shipmas (Fetch.ai track, Dec 2026) on top of Titip, our
Stellar testnet escrow where each order is a 2-of-3 multisig account
and the middleman never holds the money alone. Next step after the
sprint: wire the fund/release legs to that testnet escrow so the chat
agent settles on-chain, then pilot with real trading-group admins.
