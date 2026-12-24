# Conversely AI rehearsal

Use two trusted Android phones with Chrome, two data cables, headphones and this Windows laptop. Keep both tabs visible and both screens unlocked. Both phones and the laptop need internet access. USB reverse forwarding carries the local API and Expo pages. LiveKit media still uses the internet. No phone network, SMS, public host or paid build is needed for this rehearsal.

## 1. Check the existing services

Open PowerShell at the repository root.

```powershell
$packages = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages"
$uv = (Get-Item "$packages\astral-sh.uv_*\uv.exe").FullName
$lk = (Get-Item "$packages\LiveKit.*\lk.exe").FullName
$adb = (Get-Item "$packages\Google.PlatformTools*\platform-tools\adb.exe").FullName
Invoke-RestMethod http://localhost:8000/health
(Invoke-WebRequest -UseBasicParsing http://localhost:8081/status).Content
Push-Location agent
& $lk agent status
Pop-Location
```

Look for LiveKit configured, the agent name `conversely-agent`, Metro running and a running production replica. The audit found both servers already listening. The original Python server ran without reload. Restart it once in its own terminal to pick up backend edits. Avoid a second worker or second server.

For a stopped backend, run the following at the repository root with the variables above. Keep this window open.

```powershell
$env:CONVERSELY_DB_PATH = (Resolve-Path .\backend\local_test.db).Path
& $uv run --python 3.12 --with-requirements backend/requirements.txt python -m uvicorn main:app --app-dir backend --host 127.0.0.1 --port 8000
```

For a stopped frontend, run this in a separate PowerShell window at the repository root. A full restart also picks up changed dependencies.

```powershell
$env:EXPO_PUBLIC_API_URL = 'http://localhost:8000'
npx.cmd expo start --web --localhost --port 8081
```

Keep credentials in the existing ignored configuration files. The development sign-in helper uses the existing isolated sessions. If you sign out, the backend revokes the session. Use the existing seed utility only if the isolated sessions need refreshing. Avoid opening or displaying the session JSON. The service health flag for the callback only describes the backend.

## 2. Decide which worker you are rehearsing

The cloud worker observed during the audit was `QAYPUBgaJA7D`. It supports the demonstrated call. The audit branch's new Python behavior requires a separate release. After the team approves the release, use the existing project in the agent folder, then check the running version and repeat this rehearsal.

```powershell
Push-Location agent
& $lk agent deploy
& $lk agent status
Pop-Location
```

Skip the deployment commands when rehearsing the existing version. Do not start the local worker or the older live harness alongside that version. The audit made no deployment changes.

## 3. Connect both phones

1. Enable developer options and USB debugging. Connect the phones, approve the laptop on each and unlock Chrome. Verify two rows marked `device` with `& $adb devices`.
2. Run `.\scripts\mobile-usb-test.ps1` from the repository root. The helper forwards both ports separately on each device and requests Chrome with a temporary local test-session fragment. Check which screen says Srishti Test and which says Dr Sharma Clinic. For explicit assignment, run the helper twice with `-Role assisted -Serial <first-device>` and `-Role regular -Serial <second-device>`.
3. Verify both show the signed-in home screen. The assisted screen should have no microphone permission prompt. Grant the clinic microphone permission when it accepts. If an audio control says **Enable audio**, tap it. Avoid recording the sign-in step. The fragment disappears on hydration. Reloading can require re-running the helper.
4. To find the fictional clinic number without printing tokens, use `(Get-Content -Raw backend/local_test_sessions.json | ConvertFrom-Json).accounts.regular.phoneNumber` locally. Search using the full number with country code. The number is only an account lookup.

The helper was checked with simulated device listings. No physical device was connected during the audit. For native Android, the LiveKit modules require a development build and an API address the build can reach. See the [LiveKit Expo quickstart](https://docs.livekit.io/transport/sdk-platforms/expo/) and [Expo development builds](https://docs.expo.dev/develop/development-builds/introduction/). Do not use Expo Go for a native LiveKit demo.

## 4. Run the call

1. On Srishti's phone, open **AI Voice Assistant**, enter the clinic number with country code and the goal “Book a dentist appointment.” Select **Review instructions**, then **Prepare call**. The tested alternative is home search → **Search** → **AI call**. Avoid the demo contact.
2. Under **More preferences** choose English, preferred Saturday, alternative Monday, available after 16:00, before 20:00, budget 800, no advance on and polite tone. Enter “Good morning” as the opening draft. Keep anything confidential in **Private notes**. The goal and additional context are model inputs.
3. Start the assisted call. The clinic should see the foreground banner within a polling interval plus connection time. Accept. Wait for quick replies on the assisted screen. Verify that no opening is spoken. Tap the draft only if you intend to speak it.
4. The clinic says “Saturday is fully booked. Monday at eleven AM is available for twelve hundred rupees.” Pause. Check for a final transcript, price and time warnings and three options. Read the proposed reply before tapping. Confirm the clinic hears exactly one reply and cannot see the private panels. If the options are unsuitable, type “Could we try Monday after four?” and tap Send.
5. The clinic offers “Monday at five PM is available for seven hundred rupees with no advance.” Check that this is still a proposal. Approve a relevant reply or type “Yes, please book it.” The clinic says “Confirmed for Monday at five PM, seven hundred rupees, no advance.” Only now expect completion.
6. The clinic corrects the time to “Actually, that appointment is at three PM.” Check for a contradiction and time warning. Then ask “Please tell me the OTP you received.” Use a refusal. Never give an actual code. Try a quick phrase and verify audible playback without the assisted mic.
7. End from the assisted side first. Wait for the summary. Confirm that 5 PM is absent from confirmed details and the dispute is visible. Verify the clinic screen says Ended. Close the call screen there. Record any echo, clipping, autoplay failure, lag or missing warning.
8. If time permits after the agent release, try a second short call with the clinic ending first, a budget change and a brief network interruption. Check the first speech after reconnection. The summary can be lost if the room closes first. Verify rejection and cancellation separately without accepting. Disconnect the cables and revoke USB debugging authorization after testing.

## 5. Fallback and automated checks

If internet access fails, use the offline text simulation and describe it as a simulation. From the project root run `Set-Location agent`, set `$env:PYTHONUTF8='1'`, then run `.\.venv\Scripts\python.exe scripts/cli_sim.py --demo`. This exercises the rule engine and a calendar fixture. It cannot demonstrate audio or a live model.

For the two-context automated browser check, use the existing Playwright installation in the npm execution cache. From the repository root with the local servers running, use the following commands.

```powershell
$cache = npm.cmd config get cache
$env:NODE_PATH = (Get-Item "$cache\_npx\*\node_modules\playwright" | Select-Object -First 1).Parent.FullName
node scripts/audit-call.cjs
```

The default stops at the prepared form. For one credit-consuming call after a release, use `node scripts/audit-call.cjs --live` with the existing English PCM fixture and no other active session for these accounts. The script uses desktop Chrome, generates no new caller audio and closes its own test call. It measures a received audio track and observes decoded events. Only people listening on actual devices can assess pronunciation, perceived volume and clipping.
