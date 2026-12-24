# Conversely AI — Voice & AI Agent (`agent/`)

Human-in-the-loop, real-time assistive voice agent for **Conversely AI**.  
Built with **Approach B**: LiveKit `AgentServer` (explicit dispatch, `AutoSubscribe.SUBSCRIBE_NONE`) + Direct RTC audio tracks + Sarvam streaming STT (`saaras:v4`) & TTS (`bulbul:v4-flash` / `bulbul:v3`) + **Groq primary** (`openai/gpt-oss-20b`) / **Gemini backup** (`gemini-3.5-flash-lite`).

> **Note on root `README.md`**: The repository's initial root `README.md` lists *React Native, Expo, TypeScript*, *Gemini API*, and *Kokoro-82M*. Per the finalized architecture brief, this `agent/` subsystem implements **LiveKit Agents + Sarvam STT/TTS + Groq primary / Gemini backup** with human-controlled speech only (never autonomous calling). Root `README.md` was left untouched to preserve teammate changes.

---

## Architecture Highlights
- **Human-in-the-loop guarantee**: The agent *never* speaks automatically after transcribing speech. It only publishes synthesized audio after receiving an authorized `selected_reply` or `custom_reply` RPC from the assisted user.
- **Role-locked Direct RTC**: Uses `AutoSubscribe.SUBSCRIBE_NONE` and manually subscribes **exclusively** to `regular_user_identity`'s audio track (16 kHz mono PCM → Sarvam `STTRealtime`).
- **Fail-closed privacy**: Private events (`transcript`, `suggestions`, `constraint_warning`, `goal_progress`, `agent_activity`, `call_summary`, `agent_error`) are sent strictly with `destination_identities=[assisted_user_identity]` on topic `conversely.events`. Only `speaking_status` (`idle|synthesizing|speaking|error`) is broadcast on `conversely.status`.
- **Identity & deduplication**: Every RPC verifies `caller_identity == assisted_user_identity`, checks a per-call processed `request_id` set, enforces a single-flight speech lock, and rejects stale turns.
- **Physical echo suppression**: `AcousticEchoGuard` tracks the agent's active speaking window + cooldown (`ECHO_COOLDOWN_MS`) and filters probable speaker-to-mic echoes matching just-spoken replies.
- **Deterministic intelligence first**: Budget math, advance-payment rules, time-window checks, calendar slot checks, contradiction detection (reopening confirmed fields instead of silently overwriting them), OTP/PIN/CVV detection, and prompt-injection guards run in deterministic Python.
- **API credit conservation**:
  - Offline tests run with zero API calls (`pytest` skips `@pytest.mark.live` by default).
  - LLM runs *only* on final transcripts (skipped on OTP/injection turns), Groq primary with Gemini backup on failure/429 only.
  - TTS runs *only* on explicitly approved replies, with local PCM caching for reusable fixed accessibility phrases.
  - Lightweight usage tracker persisted at `data/usage_tracker.json` (gitignored).

---

## Project Structure
```text
agent/
├── pyproject.toml              # uv / Python 3.12 project & tool config
├── uv.lock                     # Locked dependencies
├── .env.example                # Empty env template (copy to .env locally)
├── Dockerfile                  # Production image for LiveKit Cloud
├── .dockerignore
├── livekit.toml.example        # Reference for `lk agent create`
├── PROGRESS.md                 # Resumable build progress record
├── src/conversely_agent/
│   ├── main.py                 # LiveKit AgentServer entrypoint
│   ├── config.py               # Pydantic Settings (SecretStr-protected)
│   ├── logging_utils.py        # Secret-redacting logging filter
│   ├── usage_tracker.py        # Local credit/token/audio usage tracker
│   ├── communication/
│   │   ├── schemas.py          # Shared event, RPC & metadata schemas
│   │   ├── events.py           # Fail-closed EventEmitter
│   │   └── handlers.py         # Authorized, deduplicated RPCHandler
│   ├── intelligence/
│   │   ├── phrases.py          # Fixed EN/HI quick & safety replies
│   │   ├── safety.py           # OTP/PIN/payment/injection/leak guards
│   │   ├── constraints.py      # Deterministic time/budget/advance/contradiction engine
│   │   ├── memory.py           # Isolated per-room structured state
│   │   ├── tools.py            # Internal tools + clearly marked mock calendar fixture
│   │   ├── suggestions.py      # Prompt builder + deterministic safe fallbacks
│   │   ├── summary.py          # Verified post-call summary builder
│   │   └── conversation.py     # ConversationEngine orchestrator
│   └── services/
│       ├── livekit_service.py  # Direct RTC session lifecycle
│       ├── speech_to_text.py   # Sarvam STTRealtime + AcousticEchoGuard
│       ├── text_to_speech.py   # Sarvam TTS + speaker guard + fixed-phrase cache
│       ├── llm.py              # Groq primary -> Gemini backup structured JSON client
│       └── backend_client.py   # Optional FastAPI summary POST callback
├── scripts/
│   ├── cli_sim.py              # Test A: offline/live text simulation harness
│   ├── check_providers.py      # Minimal live API smoke test (--live required)
│   └── room_sim.py             # Test D: LiveKit two-user room test (--live required)
└── tests/
    ├── test_constraints.py
    ├── test_safety.py
    ├── test_conversation.py
    ├── test_events_and_rpc.py
    └── test_voice_and_infra.py
```

---

## Setup & Local Commands (Windows PowerShell)
```powershell
cd agent
uv sync --python 3.12
Copy-Item .env.example .env   # then fill in local keys (NEVER commit .env)

# Offline lint & tests (0 API credits)
uv run ruff check src tests scripts
uv run pytest -v

# Offline dentist demo simulation (0 API credits)
uv run python scripts/cli_sim.py --demo

# Optional minimal live smoke check (hits each provider once)
uv run python scripts/check_providers.py --live

# Run agent worker locally for LiveKit dev testing
uv run python -m conversely_agent.main dev
```

---

## Deployment to LiveKit Cloud (CLI 3.0.2 verified)
Do not deploy until ready and approved:
```powershell
cd agent
lk cloud auth
lk project set-default "Conversely AI"
lk agent create --secrets-file .env --ignore-empty-secrets   # generates livekit.toml & deploys Dockerfile
lk agent status
lk agent logs
```
To update secrets later: `lk agent update --secrets-file .env --ignore-empty-secrets`.  
For subsequent code deployments: `lk agent deploy`.

See [`../docs/events-contract.md`](../docs/events-contract.md) for the exact frontend/backend dispatch, event, RPC, and summary-callback contract.
