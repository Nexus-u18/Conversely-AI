# Conversely AI — Backend & Agent Integration Progress

Integration Branch: **`feature/backend-integration`** (based on `upstream/Lenin` `cd585c8`, restoring `agent/` + `docs/` from `upstream/main` `89a2829`)  
- `upstream/Lenin` (`cd585c8`): **NOT modified, NOT pushed to**
- `upstream/main` (`89a2829`): **NOT modified** (per rule not to push changes depending on unmerged teammate branch)
- LiveKit Cloud Agent: **`conversely-agent`** (`CA_UFhbnqamaz2Y`, Version **`6zzHHVBy7Hcf`**, region **`ap-south`**, status **`Running`**, free Build plan)

## Completed on `feature/backend-integration`
- [x] Restored full `agent/` + `docs/` alongside Lenin's `src/` + `backend/` (zero teammate UI overwritten)
- [x] Extended `backend/db.py` with `user_settings`, `calls`, `call_summaries` (`CREATE TABLE IF NOT EXISTS`)
- [x] Added `backend/livekit_bridge.py` (server-side JWT minting, canonical `assisted:<id>`/`regular:<id>` identities, constraint normalization preserving `0`/`False`, explicit dispatch, safe room cleanup)
- [x] Upgraded `backend/main.py`:
  - Fixed OTP hash comparison bug (`hmac.compare_digest`) & literal `"sms_2fa"` SMS body bug
  - Added `GET /users/search`, `GET /users/{user_id}`, `GET/PATCH /settings/notifications`, `GET/PATCH /settings/privacy`
  - Added `GET /calls`, `GET /calls/incoming`, `GET /calls/{call_id}`, `POST /calls/token`, `POST /calls/{call_id}/accept` (idempotent single dispatch), `/reject`, `/cancel`, `/end`
  - Added `POST /api/internal/calls/{call_id}/summary` (`X-Agent-Secret`, retry-safe UPSERT, respects `saveCallTranscripts`) & `GET /calls/{call_id}/summary` (strictly restricted to assisted user on `ai_assisted` calls)
- [x] Added additive TypeScript helpers: `src/types/index.ts`, `src/services/api.ts`, `src/services/converselyEvents.ts` (zero npm dependency changes to protect Expo Go)
- [x] Verified:
  - Backend integration pytest: **6/6 passed** (validates metadata directly against `CallDispatchMetadata`)
  - Backend `ruff check`: **All checks passed**
  - Agent `pytest`: **60/60 passed**
  - Agent `ruff check`: **All checks passed**
  - Deployed cloud agent (`6zzHHVBy7Hcf`): live-verified **`provider: "groq"`, `868 ms` turn latency**, **`0` private events leaked**

## Remaining External / Teammate Actions
1. Review/merge `feature/backend-integration` (it reconciles `Lenin` + `main`'s `agent/` & `docs/` cleanly).
2. Add `@livekit/react-native` (native dev build) or `livekit-client` (web) and wire `src/services/converselyEvents.ts` into `src/app/call/live.tsx` + incoming call banner.
3. Host FastAPI backend on an HTTPS URL, set `LIVEKIT_*` + `AGENT_SHARED_SECRET` in `backend/.env`, and push `BACKEND_BASE_URL` + `AGENT_SHARED_SECRET` to LiveKit Cloud agent via `lk agent update --secrets-file .env --ignore-empty-secrets`.
4. Note: `agent/src/conversely_agent/intelligence/` already accepts extended metadata cleanly (`BaseModel` ignores extra fields), so **no cloud agent redeploy is needed** until `BACKEND_BASE_URL` & `AGENT_SHARED_SECRET` are ready.
