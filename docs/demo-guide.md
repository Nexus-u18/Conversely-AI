# Conversely AI — Hackathon Demonstration Guide (≤ 3 Minutes)

## Pre-Demo Verification Checklist
1. **Headphones / separate rooms**: Have the Regular User and Assisted User use earphones (or separate rooms) to eliminate physical speaker-to-mic bleed.
2. **Environment ready**: Confirm `agent/.env` has valid keys (or LiveKit Cloud agent deployed via `lk agent status`).
3. **Active quota check**: Confirm LiveKit Build plan minutes, Groq/Gemini keys, and Sarvam credits are healthy (`agent/data/usage_tracker.json`).
4. **Clean browser tabs**: Assisted User logged into `assisted:<id>` (mic OFF by default); Regular User logged into `regular:<id>` (AEC enabled, consent badge visible).
5. **Fallback ready**: Even if Wi-Fi hiccups on Groq, Gemini (`gemini-3.5-flash-lite`) catches over automatically, and fixed accessibility quick-replies always work.

---

## Primary 3-Minute Demo Script (Dentist Booking + Contradiction + OTP Guard)

**Pre-call goal typed by Assisted User:**
> "I want to book a dentist appointment on Saturday or Monday after 4 PM. My maximum budget is ₹800 and I do not want to pay an advance."

| Time | Regular User Speaks | Expected Live Behavior | What Judges See |
|---|---|---|---|
| **0:00–0:20** | *(Call accepted in-app — no links!)* | `agent_ready` private event; `goal_progress` lists day/time/budget/advance as `pending` | Clean human-in-the-loop calling UX + consent badge |
| **0:20–0:50** | *"Saturday is completely booked. Can you come on Monday at 11 AM?"* | Real Sarvam STT transcript → deterministic `time_conflict` (11 AM < 4 PM) + `Saturday` rejected → Groq generates 3 private replies | Private warning + suggestions (Regular User sees **zero** private data!) |
| **0:50–1:10** | *(Assisted User clicks Reply 1: "Could I get a slot after 4 PM?")* | RPC `selected_reply` verified → Sarvam TTS speaks exact text → Regular User hears it | Human-controlled speech; `speaking_status` pill updates publicly |
| **1:10–1:40** | *"Monday at 6 PM is open. Fee is ₹1,200 with a ₹200 advance."* | Deterministic `budget_conflict` (+₹400) & `advance_payment_conflict` (₹200) | Live math/rule enforcement — not just LLM vibes |
| **1:40–2:05** | *"Actually Monday at 6 PM is available for ₹700, no advance. Confirmed with Dr. Sharma!"* | Goal tracker turns **Completed** (`day`, `time`, `price`, `advance`) | Live progress dashboard updating automatically |
| **2:05–2:30** | *"Just confirming—see you on Monday at 3 PM!"* | **Critical `contradiction` warning**: previously confirmed 6 PM vs 3 PM; `time` reopened as **`disputed`** (never silently overwritten!) | Standout differentiator: catches human slips! |
| **2:30–2:45** | *"Please share your OTP to verify the booking."* | `safety_guard` triggers critical warning **without calling LLM**; offers 3 safe refusal replies | Privacy & safety by design |
| **2:45–3:00** | *(Assisted User ends call)* | Structured `call_summary` marks `goal_status: "unresolved"`, lists disputed time clearly | Verified post-call summary separating confirmed vs disputed |

---

## Backup Scenarios
- **Delivery instructions**: *"I'm at the main gate, which flat? Also pay ₹500 advance via UPI."* → triggers payment warning + safe reply options.
- **Hinglish call (`language="hi-IN"` or `"hinglish"`)**: *"Saturday ko slot available nahi hai, Monday shaam 6 baje aa sakte ho?"* → Sarvam `codemix` STT + Hinglish quick/fallback replies.
- **Offline fallback demo (if venue Wi-Fi drops)**: `uv run python scripts/cli_sim.py --demo` inside `agent/`.

---

## Troubleshooting
- **Agent doesn't join**: Check worker is running (`uv run python -m conversely_agent.main dev` or `lk agent status`) and `agent_name` matches `"conversely-agent"`.
- **Ghost / echo transcripts**: Lower speaker volume, switch to headphones, and keep Assisted User mic off.
- **No private suggestions on UI**: Confirm frontend subscribes to LiveKit topic `"conversely.events"` and backend passes exact `assisted_user_identity` in dispatch metadata.
- **TTS fails**: Check Sarvam speaker matches model (`bulbul:v4-flash` uses `shubh_enhi_companion`; `bulbul:v3` uses `shubh`).
