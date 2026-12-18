# Ship log — Titip agent, Merry Shipmas Fetch.ai track

## v1 — 18 Dec 2026 (day one of our sprint; event closes 20 Dec 14:59 WIB)
- Verified on official pages: no entry fee, 18+, no country exclusion
  that touches Indonesia (sanctioned jurisdictions only), Fetch.ai 1st
  $1,000 cash. Proof required: verified agent1q... address, direct
  https://asi1.ai/ai/<handle> link, 1-line example prompt, reply <20s.
- Built the escrow engine (`titip_agent/core.py`): create/fund/ship/
  confirm/dispute/resolve + 48h refund and 72h auto-release deadlines,
  1% rekber fee, terms hash, per-order ledger. Rules adapted from the
  Stellar Titip escrow, not copied code.
- `agent.py`: Chat Protocol adapter, acknowledgement before work, 15s
  guard with clean fallback, mailbox mode, `--local-test` offline mode.
- 20/20 smoke checks pass; demo runs release + deadline refund +
  dispute split end to end from chat lines. Local reply ~0.000s.
- AGENT_SEED generated and stored in `.env` (mode 600). Address is
  derived from it, so registration can happen any time from here
  without the address moving.

## Still open before submit
- Agentverse account + mailbox connection (browser, Google sign-in) —
  indexing takes 8-24h, so this is the critical path.
- Host the agent somewhere always-on for peer tests and judging
  (Agentverse Hosted or a free-tier host); a laptop process dies asleep.
- Peer gate 2/2/1 inside app.merryshipmas.com: give 2 reviews (45s+
  each), receive 2, ship 1 feedback-driven update.
- Real outside users trying the agent (20% Users + 40% Move) — share
  the ASI:One handle once indexed; log every tester honestly.

## v1.1 — 18 Dec 2026, same morning
- Independent jury (free model, no prior score) scored the day-1 state
  2.3/10: paraphrase landed, but Works/Users/Move all zero until the
  agent is live on Agentverse with real testers. That gap is real and
  is the registration step, not the engine.
- Shipped from that review: `cancel TTP-XXXXXX` before funding (after
  funding it refuses and points at dispute). 22/22 smoke checks pass.

## Registration state — 18 Dec 2026 pagi
- uagents installed in .venv; deterministic address derived from the
  stored seed: agent1q0ngnp4tauvgftru72z2s5vw2ayf6el6kd8wvdfc2a0xjln32syy7klcjtr
  Profile (once connected): https://agentverse.ai/agents/details/agent1q0ngnp4tauvgftru72z2s5vw2ayf6el6kd8wvdfc2a0xjln32syy7klcjtr/profile
- Local boot from this VM dies in the egress proxy handshake before the
  mailbox client connects — local mailbox mode is not reliable here.
  Route: Agentverse Hosted. `hosted_agent.py` is the single-file paste
  build for a Blank Agent in the Agentverse IDE; hosted keeps it online
  for peer tests/judging. Note: hosted assigns its own address; if we
  go hosted, the hosted address/handle is the one to submit.
- Jury split (two free models, no prior scores): 2.3/10 and 6.7/10,
  paraphrase accurate both times, AI-feel gate FAIL both times (both
  juries folded "not live / zero users / simulated funds" into that
  gate). Below the 9.0 bar until live + real users; engine is not the gap.
