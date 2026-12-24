# Conversely AI — Agent Development Progress

Branch: `feature/ai-voice`  
Upstream: `https://github.com/Nexus-u18/Conversely-AI.git`  
Fork (`origin`): `https://github.com/Srishti-Gupta74/Conversely-AI`  
Architecture: **Approach B** — Direct RTC + LiveKit `AgentServer` (explicit dispatch) + Sarvam `STTRealtime`/`TTS` + Groq primary / Gemini backup  

## Milestones
- [ ] **M1 (20%) — Foundation & Environment**: repo check, `.gitignore`, `uv` + Python 3.12, SDK verification, config/logging/usage tracker, `.env` + `.env.example`, live API smoke connectivity check
- [ ] **M2 (40%) — Real-Time Voice Infrastructure**: LiveKit `AgentServer` lifecycle, explicit dispatch & metadata validation, strict participant identity & audio subscription, Sarvam streaming STT, manual-only Sarvam TTS + audio publishing, TTS cache for fixed phrases, acoustic echo guard, duplicate `request_id` prevention
- [ ] **M3 (60%) — AI Intelligence & Agent Logic**: Groq primary + Gemini backup structured outputs, conversation memory, goal extraction, deterministic constraint engine (time/budget/advance/calendar), contextual reply generation + dynamic replanning, contradiction detection, OTP/safety/prompt-injection guards, internal tools + test-fixture calendar tool, live goal tracking, post-call summary
- [ ] **M4 (80%) — Private Events, RPC & Integration**: fail-closed targeted `publish_data`, public `speaking_status`, authorized LiveKit RPC handlers (`selected_reply`, `custom_reply`, `update_call_config`, `end_call`), FastAPI summary callback, standalone simulated room client + full event contract doc (`docs/events-contract.md`)
- [ ] **M5 (100%) — Hardening, Tests, Deploy Config & QA**: comprehensive offline test suite (all 28 scenarios), minimal live API smoke tests, latency measurements, resource usage report, `Dockerfile` + `.dockerignore` + `livekit.toml` readiness guide, `agent/README.md`, final engineering review

## Discrepancies Noted
- Teammate's root `README.md` currently lists `React Native, Expo, TypeScript`, `Gemini API`, and `Kokoro-82M`. Per finalized team brief, `agent/` implements **LiveKit Agents + Sarvam STT/TTS + Groq primary / Gemini backup** (provider-agnostic, human-in-the-loop). Root `README.md` is intentionally left untouched to preserve teammate's file.
