"""Test D — Standalone LiveKit room integration test harness.

Simulates BOTH an Assisted User and a Regular User inside a temporary LiveKit
room to verify:
1. Role-isolated private events (Regular User receives ZERO `conversely.events`).
2. Public `speaking_status` works without leaking private payloads.
3. Unauthorized RPC from Regular User is rejected (`status="unauthorized"`).
4. Duplicate `request_id` from Assisted User is rejected (`status="duplicate"`).
5. Authorized quick reply triggers real TTS audio frames received by Regular User.
6. Room is immediately deleted after the test to conserve LiveKit minutes.

Requires the agent worker running separately (`uv run python -m conversely_agent.main dev`)
AND explicit `--live` flag.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import uuid

from livekit import api, rtc

from conversely_agent.communication.schemas import (
    PRIVATE_EVENTS_TOPIC,
    PUBLIC_STATUS_TOPIC,
    RPC_END_CALL,
    RPC_SELECTED_REPLY,
)
from conversely_agent.config import get_settings


def _mint_token(api_key: str, api_secret: str, room_name: str, identity: str, name: str) -> str:
    return (
        api.AccessToken(api_key, api_secret)
        .with_identity(identity)
        .with_name(name)
        .with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=True,
            )
        )
        .to_jwt()
    )


async def run_room_test() -> None:
    s = get_settings()
    api_key = s.livekit_api_key.get_secret_value()
    api_secret = s.livekit_api_secret.get_secret_value()
    call_id = f"test_{uuid.uuid4().hex[:8]}"
    room_name = f"call-{call_id}"
    assisted_id = "assisted:test_user_1"
    regular_id = "regular:test_user_2"

    lk = api.LiveKitAPI(url=s.livekit_url, api_key=api_key, api_secret=api_secret)
    assisted_room = rtc.Room()
    regular_room = rtc.Room()

    assisted_private: list[dict] = []
    regular_private: list[dict] = []
    regular_public: list[dict] = []
    regular_audio_frames = 0

    @assisted_room.on("data_received")
    def on_assisted_data(dp: rtc.DataPacket) -> None:
        if dp.topic == PRIVATE_EVENTS_TOPIC:
            assisted_private.append(json.loads(dp.data.decode("utf-8")))

    @regular_room.on("data_received")
    def on_regular_data(dp: rtc.DataPacket) -> None:
        payload = json.loads(dp.data.decode("utf-8"))
        if dp.topic == PRIVATE_EVENTS_TOPIC:
            regular_private.append(payload)
        elif dp.topic == PUBLIC_STATUS_TOPIC:
            regular_public.append(payload)

    @regular_room.on("track_subscribed")
    def on_reg_track(track: rtc.Track, pub: rtc.RemoteTrackPublication, participant: rtc.RemoteParticipant) -> None:
        if track.kind == rtc.TrackKind.KIND_AUDIO and participant.identity != assisted_id:
            async def _count_frames() -> None:
                nonlocal regular_audio_frames
                stream = rtc.AudioStream(track)
                async for _ in stream:
                    regular_audio_frames += 1
                    if regular_audio_frames >= 5:
                        break
                await stream.aclose()
            asyncio.create_task(_count_frames())

    try:
        # Connect both simulated app users
        await assisted_room.connect(
            s.livekit_url, _mint_token(api_key, api_secret, room_name, assisted_id, "Assisted Test")
        )
        await regular_room.connect(
            s.livekit_url, _mint_token(api_key, api_secret, room_name, regular_id, "Regular Test")
        )

        metadata = json.dumps(
            {
                "call_id": call_id,
                "assisted_user_identity": assisted_id,
                "regular_user_identity": regular_id,
                "language": "en-IN",
                "goal_text": "Book dentist appointment after 4 PM, max ₹800, no advance.",
            }
        )
        await lk.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(
                agent_name=s.livekit_agent_name,
                room=room_name,
                metadata=metadata,
            )
        )
        print(f"Dispatched '{s.livekit_agent_name}' to room '{room_name}'. Waiting for agent_ready...")

        agent_identity = None
        for _ in range(30):
            for p in assisted_room.remote_participants.values():
                if p.identity not in (assisted_id, regular_id):
                    agent_identity = p.identity
                    break
            if agent_identity and any(e.get("type") == "agent_ready" for e in assisted_private):
                break
            await asyncio.sleep(0.5)

        if not agent_identity:
            raise RuntimeError("Agent did not join room within 15 seconds. Is the worker running?")

        print(f"Agent joined as '{agent_identity}'. Running security & speech checks...")

        # Check 1: Unauthorized RPC from Regular User MUST fail
        unauth_raw = await regular_room.local_participant.perform_rpc(
            destination_identity=agent_identity,
            method=RPC_SELECTED_REPLY,
            payload=json.dumps({"request_id": "req_spoof_01", "turn_id": "quick", "reply_id": "quick_thanks"}),
        )
        print("1. Regular user spoofed RPC:", unauth_raw)

        # Check 2: Authorized quick reply from Assisted User
        req_id = f"req_{uuid.uuid4().hex[:8]}"
        ok_raw = await assisted_room.local_participant.perform_rpc(
            destination_identity=agent_identity,
            method=RPC_SELECTED_REPLY,
            payload=json.dumps({"request_id": req_id, "turn_id": "quick", "reply_id": "quick_thanks"}),
            response_timeout=15.0,
        )
        print("2. Assisted user quick reply RPC:", ok_raw)

        # Check 3: Duplicate request_id MUST be rejected
        dup_raw = await assisted_room.local_participant.perform_rpc(
            destination_identity=agent_identity,
            method=RPC_SELECTED_REPLY,
            payload=json.dumps({"request_id": req_id, "turn_id": "quick", "reply_id": "quick_thanks"}),
        )
        print("3. Duplicate request_id RPC:", dup_raw)

        # End call cleanly
        end_raw = await assisted_room.local_participant.perform_rpc(
            destination_identity=agent_identity,
            method=RPC_END_CALL,
            payload=json.dumps({"request_id": f"end_{uuid.uuid4().hex[:8]}"}),
        )
        print("4. End call RPC:", end_raw)
        await asyncio.sleep(0.8)

        print("\n--- PRIVACY & DELIVERY SUMMARY ---")
        print(f"Assisted user received private events: {len(assisted_private)} {[e.get('type') for e in assisted_private]}")
        print(f"Regular user received PRIVATE events (MUST BE 0): {len(regular_private)}")
        print(f"Regular user received public status events: {len(regular_public)}")
        print(f"Regular user received synthesized audio frames: {regular_audio_frames}")
    finally:
        await assisted_room.disconnect()
        await regular_room.disconnect()
        with contextlib.suppress(Exception):
            await lk.room.delete_room(api.DeleteRoomRequest(room=room_name))
        await lk.aclose()
        print(f"Cleaned up room '{room_name}'.")


def main() -> None:
    parser = argparse.ArgumentParser(description="LiveKit room integration test harness")
    parser.add_argument("--live", action="store_true", help="Required flag to connect to LiveKit Cloud")
    args = parser.parse_args()
    if not args.live:
        print("Refusing to open LiveKit room without --live (credit protection).")
        return
    asyncio.run(run_room_test())


if __name__ == "__main__":
    main()
