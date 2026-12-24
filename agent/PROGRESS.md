# Conversely AI — Agent Development Progress

Branch: `feature/ai-voice`  
Upstream: `https://github.com/Nexus-u18/Conversely-AI.git`  
Fork (`origin`): `https://github.com/Srishti-Gupta74/Conversely-AI`  
Architecture: **Approach B** — Direct RTC + LiveKit `AgentServer` (explicit dispatch) + Sarvam `STTRealtime`/`TTS` + Groq primary / Gemini backup  

## Milestones
- [x] **M1 (20%) — Foundation & Environment**: repo cloned, `feature/ai-voice` created, `.gitignore` protects `.env`, `uv` + Python 3.12.16 synced, SDK signatures verified (`livekit 1.3.0`, `livekit-agents 1.9.7`, `livekit-plugins-sarvam 1.9.7`, `groq 1.7.0`, `google-genai 3.12.0`), config/logging/usage tracker built, local `.env` + `.env.example` created
- [x] **M2 (40%) — Real-Time Voice Infrastructure**: Direct RTC `ConverselyCallSession` (`AutoSubscribe.SUBSCRIBE_NONE`), explicit dispatch metadata validation, Sarvam `STTRealtime` (`saaras:v4`, `codemix` for Hinglish/Hindi, `transcribe` for `en-IN`), manual-only Sarvam `TTS` (`bulbul:v4-flash`, speaker compatibility guard `shubh_enhi_companion`), fixed-phrase PCM cache, `AcousticEchoGuard`
- [x] **M3 (60%) — AI Intelligence & Agent Logic**: Groq primary (`openai/gpt-oss-20b`) + Gemini backup (`gemini-3.5-flash-lite`), structured JSON validation, isolated per-room memory, deterministic constraint engine (time/budget/advance/calendar/appearance-order day extraction), contradiction detection reopening confirmed fields, OTP/PIN/CVV/payment/prompt-injection guards, internal tools + clearly labelled mock calendar fixture, live goal progress, verified post-call summaries
- [x] **M4 (80%) — Private Events, RPC & Integration**: fail-closed `EventEmitter` (`conversely.events` strictly targeted, `conversely.status` public only), authorized `RPCHandler` with `request_id` dedup + single-flight speech lock + stale-turn checks, optional FastAPI summary callback (`X-Agent-Secret`), `docs/events-contract.md`, `cli_sim.py` & `room_sim.py` harnesses
- [x] **M5 (100%) — Hardening, Tests, Deploy Config & QA**: 41 offline pytest tests passing, `ruff` 100% clean, offline demo verified, `Dockerfile` + `.dockerignore` + `livekit.toml.example`, `agent/README.md`, minimal live smoke test run (results recorded in final delivery report)

## Remaining External / Human Items
- Real two-device browser/mobile integration testing once teammate's frontend & FastAPI backend are ready (and remote `git push` / `lk agent create` deployment after user approval).
- Aligning root `README.md` stack listing with teammate (currently still mentions *React Native/Expo*, *Gemini API*, and *Kokoro-82M*).
