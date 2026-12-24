# Conversely AI — Agent Development Progress

Branch: `feature/ai-voice`  
Upstream: `https://github.com/Nexus-u18/Conversely-AI.git` (`upstream` configured)  
Fork (`origin`): `https://github.com/Srishti-Gupta74/Conversely-AI`  
Architecture: **Approach B** — Direct RTC + LiveKit `AgentServer` (explicit dispatch) + Sarvam `STTRealtime`/`TTS` + Groq primary (`openai/gpt-oss-20b`) / Gemini backup (`gemini-3.5-flash-lite`)

## Verification Status
- [x] **Offline Lint & Test Suite**: `ruff check` clean, **59/59** `pytest` passing (covers all 10 conversation categories + failure/resilience/security/RPC/echo/caching cases)
- [x] **Live Provider Smoke Checks**: LiveKit Cloud (`698 ms`), Groq (`1412 ms`), Gemini (`4432 ms`), Sarvam STT WS (`514 ms`), Sarvam TTS (`499 ms`)
- [x] **Live End-to-End WebRTC Pipeline (`scripts/e2e_live_test.py --live`)**:
  - Real Python agent worker registered with LiveKit Cloud (`11.1 s`), explicit dispatch to `agent_ready` (`2.6 s`)
  - Real Hinglish `saaras:v4` `codemix` STT: `"Monday को 11:00 बजे slot available है, fee ₹1200 है।"` (11 partials, first partial `271 ms`)
  - Real English WebRTC audio → Sarvam STT (`517 ms` from speech end) → live Groq suggestions (`1735 ms`) → deterministic `time_conflict` & `budget_conflict`
  - **21 private events** delivered to `assisted` (all 7 types); **0 private events** leaked to `regular`
  - Spoofed RPC rejected (`unauthorized`), duplicate `request_id` rejected (`duplicate`), authorized reply spoken & **2,183 real PCM frames** received by `regular`, fixed quick reply cached (`cache_hits: 1`), `call_summary` delivered on `end_call`
  - Active rooms cleaned up to **0**
- [x] **Live-Caught Bugs Fixed**:
  1. `main.py` now calls `load_dotenv(AGENT_ROOT / ".env")` and passes credentials to `AgentServer`.
  2. `constraints.py` now parses word-spelled times (`"eleven a.m."`, `"four thirty pm"`) and treats `"<day> is booked"` as unavailable (not confirmed).
  3. `summary.py` no longer reports `"partially_completed"` when unresolved conflicts exist.
  4. `suggestions.py` instructs the LLM not to reveal the user's exact private maximum budget number.
  5. `e2e_live_test.py` timestamps the first *non-silent* remote PCM frame (`max(abs) > 80`).
  6. `agent/README.md` updated for verified LiveKit CLI `3.0.2` flags (`lk agent create/update --secrets-file .env --ignore-empty-secrets`).
- [x] **Docs & Demo Readiness**: `docs/events-contract.md` (with copyable FastAPI + React/TS snippets) and `docs/demo-guide.md` complete.

- [x] **Deployed to LiveKit Cloud (free Build plan, `ap-south`)**:
  - Agent ID: **`CA_UFhbnqamaz2Y`**, Name: **`conversely-agent`**, Version: **`Ujw3kfq7KevH`**, Status: **`Running`** (`1 / 1 / 1` replicas)
  - Cloud live call test verified end-to-end (`dispatch_to_ready: 2361 ms`, exact STT transcript `"Saturday is booked. Monday at eleven a.m. is free for 1200 rupees."`, `final_tx: 471 ms`, automatic Groq→Gemini fallback succeeded seamlessly, `budget_800_leaked: false`, `spoofed_rpc: unauthorized`, `duplicate_rpc: duplicate`, `approve_to_first_non_silent_audio: 656 ms`, `39` non-silent remote PCM frames, `summary_goal_status: incomplete`, `regular_private_events: 0`, **0** leftover active rooms)

## Remaining External / Human Items
- Teammate frontend/backend integration & live two-device physical audio test (repo `upstream/main` still only has initial `README.md`).
- Rotate API keys shared earlier in chat before public submission / after the hackathon (`lk agent update --secrets-file .env --ignore-empty-secrets`).
- Optionally tail `lk agent logs` during first teammate rehearsal to inspect why Groq fell back to Gemini from `ap-south`.
