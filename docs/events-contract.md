# Conversely AI — Frontend / Backend ↔ Agent Communication Contract (v1.0)

This contract defines every interface between **Person 1** (Frontend + FastAPI Backend) and **Person 2** (`agent/` Python AI & Voice Subsystem).

---

## 1. Calling Model & Participant Identities
- **In-app calling only** (no meeting links, room codes, PSTN, or speakerphone workarounds).
- FastAPI creates a hidden room (`call-<call_id>`) and mints separate JWT access tokens with distinct server-verified identities:
  - Assisted User: `assisted:<user_id>`
  - Regular User: `regular:<user_id>`
- **Audio UX requirements for client apps**:
  - Enable WebRTC `echoCancellation: true`, `noiseSuppression: true`, `autoGainControl: true` on the Regular User's microphone.
  - Keep the **Assisted User's microphone off/unpublished by default**.
  - Display a brief consent/disclosure badge to the Regular User: *"Assisted call — live transcription & synthesized voice active."*

---

## 2. Explicit Agent Dispatch (Backend → LiveKit Cloud)
When the Regular User accepts a call, FastAPI invokes `CreateAgentDispatchRequest`:
- **`agent_name`**: `"conversely-agent"` (must match `LIVEKIT_AGENT_NAME` in `agent/.env`)
- **`room`**: `"call-<call_id>"`
- **`metadata`** *(JSON string)*:
```json
{
  "call_id": "c_123",
  "assisted_user_identity": "assisted:u_1",
  "regular_user_identity": "regular:u_2",
  "language": "en-IN",
  "goal_text": "Book a dentist appointment on Saturday or Monday after 4 PM. Max budget ₹800, no advance.",
  "constraints": {
    "preferred_day": "Saturday",
    "alternative_days": ["Monday"],
    "available_after": "16:00",
    "available_before": null,
    "max_budget": 800,
    "currency": "INR",
    "advance_payment_allowed": false,
    "blocked_slots": [],
    "custom_rules": [],
    "private_notes": []
  }
}
```
`constraints` is optional — the agent can extract core fields deterministically from `goal_text` if omitted.

---

## 3. Private Data Events (Agent → Assisted User ONLY)
- **LiveKit Topic**: `"conversely.events"`
- **Delivery**: `reliable=True`, `destination_identities=[assisted_user_identity]`
- **Guarantee**: Fail-closed — the Regular User **never** receives these payloads.

| `type` | Key fields | Purpose |
|---|---|---|
| `agent_ready` | `language`, `goal_text`, `llm_primary`, `quick_replies[]` | Agent joined & initialized |
| `transcript` | `turn_id`, `speaker="regular_user"`, `text`, `is_final`, `language` | Live interim & final captions |
| `suggestions` | `turn_id`, `replies[{id,text,intent,requires_confirmation}]`, `conflict`, `provider`, `latency_ms`, `degraded` | Up to 3 contextual replies |
| `constraint_warning` | `turn_id`, `warnings[]` | Time/budget/advance/calendar/contradiction/OTP/injection warnings |
| `goal_progress` | `goal`, `overall_status`, `items[]`, `missing_information[]` | Live goal requirement tracker |
| `agent_activity` | `turn_id`, `status`, `tool` | Human-friendly agent activity log (never chain-of-thought) |
| `call_summary` | `summary{goal,goal_status,confirmed_details,tentative_offers,rejected_offers,disputed_items,unresolved_items,next_steps}` | Verified post-call summary |
| `agent_error` | `code`, `message`, `recoverable`, `turn_id` | Recoverable error message |

All private events include `schema_version: "1.0"`, `call_id`, and ISO `timestamp`.

---

## 4. Public Status Event (Agent → Both Participants)
- **LiveKit Topic**: `"conversely.status"`
- **Payload**: `{ "schema_version": "1.0", "type": "speaking_status", "status": "idle|synthesizing|speaking|error", "timestamp": "..." }`
- **Guarantee**: Zero private goals, constraints, transcripts, or suggestions.

---

## 5. Authorized RPC Methods (Assisted User → Agent)
Invoke via `localParticipant.performRpc({ destinationIdentity: agentIdentity, method, payload })`.  
The agent rejects any RPC where `caller_identity !== assisted_user_identity` with `status: "unauthorized"`.  
Always pass a fresh UUID as `request_id` (`crypto.randomUUID()`).

| Method | Payload JSON | Description |
|---|---|---|
| `selected_reply` | `{ "request_id": "uuid", "turn_id": "turn_03", "reply_id": "reply_1" }` | Resolves exact server-stored suggestion or quick/safety reply ID and speaks it |
| `custom_reply` | `{ "request_id": "uuid", "text": "..." }` | Validates (1–500 chars) and speaks custom typed reply |
| `update_call_config` | `{ "request_id": "uuid", "goal_text": "...", "constraints": {...}, "language": "en-IN" }` | Updates goal/constraints/language mid-call |
| `end_call` | `{ "request_id": "uuid" }` | Triggers summary generation and clean shutdown |

**RPC response schema**:
```json
{
  "ok": true,
  "status": "accepted | duplicate | rejected | unauthorized | stale | busy | error",
  "request_id": "uuid",
  "spoken_text": "...",
  "reason": null
}
```

---

## 6. Durable Summary Callback (Agent → FastAPI Backend)
Optional (strongly recommended so summaries survive early tab closes). Configure `BACKEND_BASE_URL` and `AGENT_SHARED_SECRET` in `agent/.env`:
- **Endpoint**: `POST {BACKEND_BASE_URL}/api/internal/calls/{call_id}/summary`
- **Headers**: `Content-Type: application/json`, `X-Agent-Secret: {AGENT_SHARED_SECRET}`
- **Body**: `CallSummary` JSON object (same shape as `call_summary.summary`).

---

## 7. Copyable Integration Snippets

### Backend (FastAPI) — Explicit Dispatch on Call Accept
```python
import json, os
from livekit import api

async def dispatch_conversely_agent(
    call_id: str,
    assisted_identity: str,
    regular_identity: str,
    goal_text: str,
    language: str = "en-IN",
    constraints: dict | None = None,
) -> str:
    room_name = f"call-{call_id}"
    metadata = json.dumps({
        "call_id": call_id,
        "assisted_user_identity": assisted_identity,
        "regular_user_identity": regular_identity,
        "language": language,
        "goal_text": goal_text,
        "constraints": constraints or {},
    })
    lk = api.LiveKitAPI()  # reads LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET
    try:
        dispatch = await lk.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(
                agent_name=os.getenv("LIVEKIT_AGENT_NAME", "conversely-agent"),
                room=room_name,
                metadata=metadata,
            )
        )
        return dispatch.id
    finally:
        await lk.aclose()
```

### Backend (FastAPI) — Summary Callback Endpoint
```python
import hmac, os
from fastapi import APIRouter, Header, HTTPException

router = APIRouter()

@router.post("/api/internal/calls/{call_id}/summary")
async def save_call_summary(
    call_id: str,
    summary: dict,
    x_agent_secret: str = Header(default=""),
):
    expected = os.getenv("AGENT_SHARED_SECRET", "")
    if not expected or not hmac.compare_digest(x_agent_secret, expected):
        raise HTTPException(status_code=401, detail="Unauthorized agent callback")
    # Persist `summary` into SQLite for `call_id`
    return {"ok": True, "call_id": call_id}
```

### Frontend (React / TypeScript) — Subscribe & Approve Reply
```ts
import { Room, RoomEvent } from "livekit-client";

// 1. Listen for private events (Assisted User UI) & public speaking status (both)
room.on(RoomEvent.DataReceived, (payload: Uint8Array, _participant, _kind, topic?: string) => {
  const event = JSON.parse(new TextDecoder().decode(payload));
  if (topic === "conversely.events") {
    // Handle agent_ready | transcript | suggestions | constraint_warning | goal_progress | agent_activity | call_summary | agent_error
  } else if (topic === "conversely.status") {
    // Handle speaking_status ("idle" | "synthesizing" | "speaking" | "error")
  }
});

// 2. Approve a suggested reply (Assisted User ONLY)
export async function sendSelectedReply(
  room: Room,
  agentIdentity: string,
  turnId: string,
  replyId: string,
) {
  const raw = await room.localParticipant.performRpc({
    destinationIdentity: agentIdentity,
    method: "selected_reply",
    payload: JSON.stringify({
      request_id: crypto.randomUUID(),
      turn_id: turnId,
      reply_id: replyId,
    }),
    responseTimeout: 15000,
  });
  return JSON.parse(raw);
}
```

### Recommended Audio Settings (Client Mic Capture)
- **Regular User**: `audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true }`
- **Assisted User**: Keep microphone **disabled / unpublished by default** (can toggle on later only if desired).
