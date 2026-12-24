# Conversely AI independent engineering audit

**24 December 2026 · Ready with minor limitations for the tested foreground web demonstration. Physical Android release readiness remains unverified.**

The assisted participant completed a real call using the app without speaking. The regular browser received non-silent synthesized audio after all three types of approval. The most important remaining risks are incorrect model perspective, losing the summary when the other side hangs up first, and using a cloud worker that predates the audit fixes. Rehearse with [the two-phone checklist](final-rehearsal.md) before judging.

## Evidence and scope

Both remotes were fetched. The team repository is `upstream` and the personal fork is `origin`. The team default `main` and `feature/backend-integration` were both at `f29c1ae`. `Lenin` was at `cd585c8`. The local main tracked the fork at `4d15544`. Work started from a clean integration checkout on a new local branch `audit/voice-readiness`. No push, history rewrite, cloud release, purchase, native build, public backend or database migration occurred.

- `5730d3e` changes the agent and adds independent regressions. It **requires an agent release**.
- `d6adeee` changes API validation, call transitions and local callback tests. Restart FastAPI to load it.
- `8d4fb85` changes the app, Android setup, browser harness and USB helper. Restart Metro and reload both devices.
- The real call ran against the existing local FastAPI process, the development web app during this audit and the existing cloud agent. Later changes including the budget control, audio cleanup and backend and agent fixes passed their local checks. The final three commits together have not been exercised as one deployed stack.

LiveKit CLI 3.0.2 confirmed project Conversely AI, agent `CA_UFhbnqamaz2Y`, dispatch name `conversely-agent`, production version `QAYPUBgaJA7D`, region `ap-south`, Running and one ready replica. Version metadata listed commit `3de0e3b` and tree `c9e8f7a`. Comparing that actual tree against `f29c1ae` found no differences under `agent/`. The tree resolves the apparent discrepancy with the older commit label. Exact cloud secrets and container contents were not extracted. The CLI project response did not establish the billing plan or remaining credits. No local worker was started.

## Live call and latency

The original servers on 8000 and 8081 responded to health checks. The isolated sessions for Srishti Test and Dr Sharma Clinic authenticated against the backend. SMS was unconfigured. Playwright used two separate Chrome contexts with 412 × 880 viewports. The harness drove home search, AI call, preferences, incoming notification, accept, replies and hangup. It supplied the existing 5.256-second English PCM fixture as the regular microphone through Web Audio, with real LiveKit WebRTC transport. No demo route or synthetic call timer was used to claim success.

Two short attempts reached agent readiness but timed out waiting for the opening draft locator before sending the fixture. Both were ended. The completed attempt waited for the decoded ready event and checked the visible draft. The agent received “Saturday is booked. Monday at eleven a.m. is free for 1200 rupees.” The assisted screen showed the transcript, budget and time warnings, and three Groq choices. The first asked for Monday after 4 PM, the second sought a cheaper option and the third revisited unavailable Saturday. No choice quoted the user's maximum.

| Observation in the completed call | Result |
|---|---:|
| Start click to incoming banner | 862 ms |
| Accept HTTP request to first response byte, including dispatch | 1,610 ms |
| Accept click to private agent ready | 2,844 ms |
| End of fixture to final transcript, including media and endpointing | 1,327 ms |
| Cloud-reported turn analysis including Groq | 881 ms |
| Final transcript to suggestions received | 892 ms |
| Suggestion click initiation to first remote audio | 752 ms |
| Custom reply, then quick phrase to first remote audio | 467 ms, 473 ms |
| Fixture start to first reply audio | 8,502 ms |
| Fixture end to first reply audio, including automated selection | 3,246 ms |

These are single observations. Dispatch alone and pure cloud inference time were not separately instrumented. HTTP timings on the two preliminary accepts were about 297 and 228 ms. There is no controlled cold versus warm comparison. The reported historical 613 ms median, 822 ms turn and 1,130 ms delivery were not independently reproduced as benchmarks.

The regular browser's remote MediaStream analyser sampled at 20 ms intervals. No preapproval samples exceeded RMS 0.005. Peak RMS was 0.361, 0.250 and 0.338 respectively. The regular audio element was playing unmuted. Microphone requests were 0 assisted and 1 regular. The in-session summary appeared, the other screen ended and the API recorded completion. A separate LiveKit room query found **0 remaining** across the three calls. This establishes signal delivery. Human intelligibility, device output routing, clipping and acoustic echo still need listeners.

## Component verdicts

| Component | Status | Evidence or boundary |
|---|---|---|
| Account sessions and search | PASS | Real token validation, matching users, real app lookup. No tokens in this report. |
| Live OTP | UNVERIFIED | Wrong-code rejection tested locally. SMS disabled. Existing test sessions used. |
| Initiation, foreground banner, accept and dispatch | PASS | Distinct role grants, cloud ready, voice track and provider event. Background notifications are absent. |
| Decline, cancel, early end, duplicate accept and retry | PASS | FastAPI integration tests with simulated LiveKit control calls. Separate physical UI checks remain. |
| English STT and approved TTS | PASS | Live signal paths, useful transcript, suggestions, custom text and quick phrase. Exact remote model/voice settings rely on configuration evidence. |
| Groq delivery perspective | FAIL | Two live prompts reversed caller and recipient roles. Local guard rejected all six recorded outputs offline. Cloud still runs the older behavior. |
| Broader Groq quality | PARTIAL | Useful conflict handling and salon choices. Some redundant or awkward wording, weak tone evidence and an already-rejected day resurfaced. |
| Gemini fallback | PASS | Simulated Groq outage followed by real Gemini service. Equivalent prompts checked offline. |
| Both providers unavailable | MOCKED | Exceptions, empty JSON, malformed backup, bounded calls and deterministic responses exercised offline. |
| Hindi and Hinglish | PARTIAL | Live mixed-script STT on one fixture. Spoken hundreds, time, negation and OTP tests offline. No full Hindi device call. |
| Memory, goal and preference changes | PARTIAL | 12-turn baseline and new 18-caller-turn test passed. Live budget control and broad linguistic coverage pending. |
| Calendar | MOCKED | The calendar fixture is used in simulations. No external calendar, booking or payment execution. |
| Privacy and approval | PARTIAL | Zero private events observed by the regular decoder, no unsolicited audio, directed-event and identity tests. Raw channel probe was inconclusive and was removed. |
| Summary and cleanup | PASS | Assisted hangup showed a live summary. Three isolated rooms removed. API callback tested through ASGI and SQLite. |
| Persistent cloud callback and public hosting | DEFERRED | A reachable backend and matching shared secret are still required. |
| Web app | PASS | Real two-context call and production web export. Final no-call smoke reran after the UI edits. |
| Android web and native | PARTIAL | Both Expo checks and JS exports passed. USB routing simulated. Native install and on-device use remain unverified. |
| Reconnect, sustained traffic and battery | UNVERIFIED | Subscription and teardown logic reviewed. No induced real network drop or endurance run. |

## Provider and memory findings

Groq `openai/gpt-oss-20b` ran first with low reasoning effort. Direct original-prompt latencies were 1,559 ms for delivery and 1,017 ms for a salon question. A revised delivery prompt took 970 ms and still reversed roles. The filter now catches the observed missing-address reversals, unsupported payment claims, conflicting acceptances and exact numeric budget disclosure. It provides neutral clarification options after rejection. These are heuristics. A user should always read a suggestion before tapping it.

Gemini `gemini-3.5-flash-lite` answered a repair scheduling question after a simulated Groq timeout. It respected the later time and sought a lower price. The first probe took 1,174 ms. An intermediate asynchronous client configuration returned HTTP 400. Removing its explicit SDK timeout header while retaining the application deadline and one SDK attempt produced a successful 1,591 ms fallback. The regular path does not call Gemini on a valid Groq response. Groq allows one conditional retry for a JSON validation error or short rate-limit delay. A worst-case outage can still cause several seconds of waiting. Quick phrases and typed replies bypass the LLM but require working TTS and LiveKit.

Local configuration uses Sarvam `saaras:v4` at 16 kHz mono and `bulbul:v4-flash` with `shubh_enhi_companion` at 22,050 Hz mono. A separate 4.54-second Hinglish fixture produced 11 interim results, first partial at 285 ms and the final “Monday को 11:00 बजे slot available है, fee ₹1200 है।” The direct harness pumps frames faster than real time. That fixture used numeric speech, distinct from the offline “barah sau” test. The synthesizer buffers a complete response before publication. Longer replies can take longer to start.

The worker uses manual subscriptions and now filters for the specified regular user's microphone source. Finals enter the rolling conversation and structured memory before awaiting inference. Stale tasks and preference revisions cannot restore superseded replies. Replayed finals at the same known audio position are suppressed while repeated words at later positions remain valid. The prompt carries ten recent turns, structured fields and up to eight rejected offers. It does not guarantee that a model will honor every rejected option.

### Preference path

The pre-call screen keeps the draft in memory, passing a temporary ID to Expo Router. FastAPI normalizes request fields and stores the call in SQLite. On acceptance it sends explicit job metadata. The engine builds a structured model prompt and applies deterministic rules before presenting private options.

| Fields | Behavior |
|---|---|
| Goal, purpose, tone, additional context | Sent to the worker and model. Goal also seeds inferred constraints. Tone and context are instructions, with no guarantee of exact stylistic differences. |
| Language | Chooses transcription mode, synthesis language, reply prompt and fallback phrases. Use the pre-call selector. Changing language over RPC does not recreate running speech clients. |
| Preferred, alternative and unavailable days, after and before times | Explicit fields travel from the form through normalization to deterministic checks and model context. Use English weekdays and 24-hour times. Exact boundary times are treated as allowed. |
| Maximum budget and no advance | Numeric comparison in INR and explicit false for advance consent. The model receives these limits. The regular participant must not see them. Use **Update budget** during a call. |
| Opening draft | Private quick option. No automatic speech. Excluded from model context until spoken. |
| Private notes | The new app field stays on the assisted device. Legacy API callers can still supply private notes to the backend and worker. That field is excluded from the model state. Avoid duplicating sensitive notes in goal, context or speech. |

The backend still stores call preferences separately from summaries. Disabling summary storage does not erase those fields. Call tokens and local test sessions are sensitive. Local sign-in uses a temporary URL fragment instead of printing credentials or putting them in HTTP query strings. Use trusted devices only.

### Defects corrected and residual risks

- The home assistant previously entered a placeholder connecting screen. It now resolves a real account and opens the same pre-call form as search. The old quick search also discarded the entered number.
- The former UI exposed the brief in navigation parameters, lacked several preferences, kept old warnings, and could associate old text with a new reply ID. The app now checks the agent identity, call and turn. Speech locks and request IDs protect against overlap and replay. Explicit busy or failed responses allow a fresh retry. An uncertain transport outcome retains its ID.
- The previous hangup handler could read a stale summary and navigate away. The new path retains the event during the end RPC. The agent moves persistence outside the RPC. A regular-first departure can still race room deletion.
- Backend early hangup could leave a ringing invitation. Terminal calls could be overwritten by late cancellation or rejection. Dispatch failure could leave an active row. Added lifecycle guards, expiry checks, preference bounds and a retry path. A hard browser or network crash can still leave stale history. The original 20-second pair-and-mode deduplication window may reuse a changed brief on an abnormal retry.
- The old parser accepted negated confirmation, missed immediate transfers, lacked cancellation and missed Hindi amounts. A price offer alone could complete a goal. Explicit acceptance, rejection, withdrawal, cancellation, conflicting correction and later reconfirmation now have regression coverage. Tentative values remain proposed with a tentative detail. General outcomes and ambiguous speech still need human verification.
- Older cancellation could erase an entire final turn. Sensitive utterances could return in later model history. The worker now retains deterministic state and masks protected caller turns. Typed user text is still user-controlled and spoken text may enter later model context.
- Android audio sessions were missing, web playback errors were silent, the speaker button changed only an icon, and the USB helper assumed a single device and printed credentials. Added native session handling, web playback recovery, per-device USB routing and nonprinting session launch. The launcher was tested with two simulated authorized devices and one unauthorized device. ADB reported zero real authorized phones.
- The Expo icon was a JPEG named PNG, a native peer was missing and lint was not configured. Corrected the asset format, installed Expo-compatible dependencies, and fixed the initial 12 lint errors and 8 warnings. The npm production dependency audit reported 7 moderate and 2 high findings. These require separate dependency review before public distribution. No forced upgrades were performed.
- Earlier progress notes list an obsolete version and unfinished frontend wiring. The real path uses foreground polling every five seconds, visual disclosure and explicit approval. Historical performance, exact credits and a physical two-device pass should not be quoted as established facts.

## Repeatable checks

| Check | Result |
|---|---|
| Agent pytest | 129 baseline → 151 passing. The added tests include all requested A–K categories. Eleven of the initial sixteen independent cases failed before fixes. |
| Evaluation matrix | 56/56 offline, included in the agent count. No full paid evaluation. |
| Backend pytest | 6 baseline → 9 passing, one Starlette TestClient deprecation warning. |
| Ruff and uv | Agent and backend checks passed. Agent lock verified offline. |
| TypeScript and Expo lint | Both exited 0. |
| SDK compatibility | Expo install check current. Doctor 18/20 initially, 20/20 after fixes. |
| Export | Web and Android JS bundles exported locally. No APK or EAS job. |
| Offline simulation | Time, fee, advance, confirmation, contradiction and OTP produced a final unresolved status. |

Tested with Node 24.14.0, Python 3.12.16, Expo 58.1.5, Router 58.1.2, React Native 0.88.2, LiveKit JS 2.26.3, React Native SDK 3.2.0, WebRTC 150.2.0 and Expo plugin 1.2.0. Python packages included LiveKit 1.3.0, agents and Sarvam plugin 1.9.7, LiveKit API 2.1.0, Groq 1.7.0 and Google GenAI 3.12.0. The isolated backend test environment used FastAPI 0.168.4, Uvicorn 0.58.0 and HTTPX 0.29.0. Backend requirements are version ranges.

From the repository root use the PowerShell tool paths in [the rehearsal guide](final-rehearsal.md).

```powershell
Push-Location agent
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest tests/test_ai_behavior_eval.py -k scenario_matrix -q
.\.venv\Scripts\ruff.exe check . ../backend
& $uv lock --check --offline
Pop-Location
& $uv run --offline --python 3.12 --with-requirements backend/requirements.txt python -m pytest backend/tests -q
npx.cmd tsc --noEmit
npx.cmd expo lint
npx.cmd expo install --check
npx.cmd --yes expo-doctor
```

The audit followed the [SDK 58 reference](https://docs.expo.dev/versions/v58.0.0/), [Expo environment configuration](https://docs.expo.dev/guides/environment-variables/), [LiveKit Expo setup](https://docs.livekit.io/transport/sdk-platforms/expo/) and [LiveKit packet delivery documentation](https://docs.livekit.io/transport/data/packets/). The calendar, simulated outages and test microphone are explicit test aids.
