import { Platform } from 'react-native';

import type { CallMode, CallTokenRequest, LiveConnectionState } from '@/types';
import { callService, isBackendConfigured } from './api';
import {
  type AgentPrivateEvent,
  type AgentRpcResponse,
  buildCustomReplyPayload,
  buildEndCallPayload,
  buildSelectedReplyPayload,
  createRequestId,
  parsePrivateAgentEvent,
  parsePublicStatusEvent,
  PRIVATE_EVENTS_TOPIC,
  PUBLIC_STATUS_TOPIC,
  RPC_CUSTOM_REPLY,
  RPC_END_CALL,
  RPC_SELECTED_REPLY,
  RPC_UPDATE_CALL_CONFIG,
  type SpeakingStatusEvent,
} from './converselyEvents';

/**
 * LiveKit integration adapter.
 *
 * Uses dynamic import of `livekit-client` so:
 * - Expo Web connects directly via WebRTC once `livekit-client` is installed.
 * - Native Android/iOS connects via an Expo development build once
 *   `@livekit/react-native` (+ `registerGlobals()` in entry) is installed.
 * - Standard Expo Go degrades cleanly with an explicit status message
 *   instead of crashing at import time.
 */

export interface LiveCallRoomSession {
  callId: string;
  roomName: string;
  livekitUrl: string;
  token: string;
  mode: CallMode;
  role: 'caller' | 'recipient';
  participantIdentity?: string;
}

export interface LiveCallCallbacks {
  onStateChange: (state: LiveConnectionState, message?: string) => void;
  onPrivateEvent?: (event: AgentPrivateEvent) => void;
  onSpeakingStatus?: (status: SpeakingStatusEvent) => void;
  onAudioBlocked?: (blocked: boolean) => void;
  onPeerJoined?: () => void;
  onAgentJoined?: (agentIdentity: string) => void;
}

interface ActiveRoomHandle {
  room: any;
  audioElements: HTMLAudioElement[];
  agentIdentity: string | null;
}

let activeHandle: ActiveRoomHandle | null = null;
const pendingRequestIds = new Map<string, string>();

function decodeUtf8(payload: Uint8Array): string {
  if (typeof TextDecoder !== 'undefined') {
    return new TextDecoder().decode(payload);
  }
  let out = '';
  for (let i = 0; i < payload.length; i += 1) {
    out += String.fromCharCode(payload[i]);
  }
  return out;
}

export function getOrCreateRetryRequestId(actionKey: string): string {
  const existing = pendingRequestIds.get(actionKey);
  if (existing) return existing;
  const fresh = createRequestId();
  pendingRequestIds.set(actionKey, fresh);
  return fresh;
}

export function clearRetryRequestId(actionKey: string): void {
  pendingRequestIds.delete(actionKey);
}

export const liveKitAdapter = {
  async prepareRoom(
    params: CallTokenRequest & { accessToken?: string | null },
    callbacks: LiveCallCallbacks,
  ): Promise<LiveCallRoomSession | null> {
    if (!isBackendConfigured()) {
      callbacks.onStateChange(
        'unconfigured',
        'Real-time voice calling requires a configured backend (EXPO_PUBLIC_API_URL).',
      );
      return null;
    }

    callbacks.onStateChange('requesting_token', 'Requesting secure call room…');

    const { accessToken, ...payload } = params;
    const result = await callService.createCallToken(payload, accessToken);

    if (!result.ok) {
      callbacks.onStateChange('failed', result.error.message);
      return null;
    }

    callbacks.onStateChange('connecting', 'Connecting via LiveKit…');

    return {
      callId: result.data.callId,
      roomName: result.data.roomName,
      livekitUrl: result.data.livekitUrl,
      token: result.data.token,
      mode: params.mode,
      role: 'caller',
      participantIdentity: result.data.participantIdentity,
    };
  },

  async acceptRoom(
    callId: string,
    accessToken: string | null | undefined,
    callbacks: LiveCallCallbacks,
  ): Promise<LiveCallRoomSession | null> {
    if (!isBackendConfigured()) {
      callbacks.onStateChange('unconfigured', 'Backend is not configured.');
      return null;
    }
    callbacks.onStateChange('requesting_token', 'Joining incoming call…');
    const result = await callService.acceptCall(callId, accessToken);
    if (!result.ok) {
      callbacks.onStateChange('failed', result.error.message);
      return null;
    }
    callbacks.onStateChange('connecting', 'Connecting via LiveKit…');
    return {
      callId: result.data.callId,
      roomName: result.data.roomName,
      livekitUrl: result.data.livekitUrl,
      token: result.data.token,
      mode: result.data.mode,
      role: 'recipient',
      participantIdentity: result.data.participantIdentity,
    };
  },

  async connectSession(
    session: LiveCallRoomSession,
    callbacks: LiveCallCallbacks,
  ): Promise<boolean> {
    let lkModule: any;
    try {
      // Dynamic import keeps Expo Go usable when native WebRTC modules are not built yet
      lkModule = await import('livekit-client');
    } catch {
      callbacks.onStateChange(
        'unconfigured',
        Platform.OS === 'web'
          ? 'Install `livekit-client` to enable live browser WebRTC audio.'
          : 'Native calls require an Expo dev build with `@livekit/react-native`.',
      );
      return false;
    }

    if (Platform.OS !== 'web') {
      try {
        const { AudioSession } = await import('@livekit/react-native');
        await AudioSession.startAudioSession();
      } catch {
        callbacks.onStateChange('failed', 'Audio unavailable. Open a LiveKit development build.');
        return false;
      }
    }
    const { Room, RoomEvent, Track } = lkModule;
    const room = new Room({
      adaptiveStream: true,
      dynacast: true,
    });
    const audioElements: HTMLAudioElement[] = [];
    const handle: ActiveRoomHandle = { room, audioElements, agentIdentity: null };
    activeHandle = handle;

    const checkForAgent = (participant: any) => {
      const id = String(participant?.identity ?? '');
      if (participant.isAgent && id) {
        handle.agentIdentity = id;
        callbacks.onAgentJoined?.(id);
      } else if (id && id !== session.participantIdentity) {
        callbacks.onPeerJoined?.();
      }
    };

    room.on(RoomEvent.ParticipantConnected, checkForAgent);
    room.on(RoomEvent.ParticipantDisconnected, (participant: any) => {
      if (participant.identity === handle.agentIdentity) {
        handle.agentIdentity = null;
        callbacks.onStateChange('failed', 'AI assistant disconnected. End this call and retry.');
      }
    });
    room.on(RoomEvent.AudioPlaybackStatusChanged, () => callbacks.onAudioBlocked?.(!room.canPlaybackAudio));
    room.on(RoomEvent.Reconnecting, () =>
      callbacks.onStateChange('reconnecting', 'Connection unstable — reconnecting…'),
    );
    room.on(RoomEvent.Reconnected, () =>
      callbacks.onStateChange('connected', 'Reconnected'),
    );
    room.on(RoomEvent.Disconnected, () => {
      callbacks.onStateChange('disconnected', 'Call ended.');
      if (activeHandle === handle) void liveKitAdapter.disconnect();
    });

    room.on(
      RoomEvent.TrackSubscribed,
      (track: any) => {
        if (track?.kind === Track.Kind.Audio && Platform.OS === 'web' && typeof document !== 'undefined') {
          const el = track.attach() as HTMLAudioElement;
          el.autoplay = true;
          el.setAttribute('playsinline', 'true');
          el.muted = false;
          el.volume = 1.0;
          el.style.display = 'none';
          document.body.appendChild(el);
          // Mobile browsers (Android Chrome) may require an explicit play() promise
          el.play().catch(() => callbacks.onAudioBlocked?.(true));
          audioElements.push(el);
        }
      },
    );

    room.on(RoomEvent.TrackUnsubscribed, (track: any) => {
      if (Platform.OS !== 'web' || track?.kind !== Track.Kind.Audio) return;
      for (const el of track.detach()) {
        const index = audioElements.indexOf(el);
        if (index !== -1) audioElements.splice(index, 1);
        el.remove();
      }
    });

    room.on(
      RoomEvent.DataReceived,
      (payload: Uint8Array, participant: any, _kind: any, topic?: string) => {
        if (!participant?.isAgent || session.mode !== 'ai_assisted') return;
        if (!handle.agentIdentity) checkForAgent(participant);
        if (participant.identity !== handle.agentIdentity) return;
        const text = decodeUtf8(payload);
        if (topic === PRIVATE_EVENTS_TOPIC && session.role === 'caller') {
          const evt = parsePrivateAgentEvent(text);
          if (evt?.call_id === session.callId) callbacks.onPrivateEvent?.(evt);
        } else if (topic === PUBLIC_STATUS_TOPIC) {
          const status = parsePublicStatusEvent(text);
          if (status) callbacks.onSpeakingStatus?.(status);
        }
      },
    );

    try {
      await room.connect(session.livekitUrl, session.token);

      // Unlock audio playback on mobile browsers (Android Chrome autoplay policy)
      if (Platform.OS === 'web' && typeof room.startAudio === 'function') {
        await room.startAudio().catch(() => callbacks.onAudioBlocked?.(true));
      }

      // Assisted user (caller in ai_assisted mode) keeps mic OFF by default.
      // Regular user enables mic with echo cancellation / noise suppression / auto gain.
      const assistedUser = session.mode === 'ai_assisted' && session.role === 'caller';
      if (!assistedUser) {
        await room.localParticipant.setMicrophoneEnabled(true, {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        });
      }

      room.remoteParticipants?.forEach((p: any) => checkForAgent(p));
      callbacks.onStateChange(
        'connected',
        assistedUser ? 'Connected — your mic is off by default' : 'Connected',
      );
      return true;
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to connect to LiveKit room.';
      if (activeHandle === handle) await liveKitAdapter.disconnect();
      callbacks.onStateChange('failed', msg);
      return false;
    }
  },

  async enablePlayback(speaker: boolean): Promise<void> {
    if (!activeHandle) throw new Error('Call is not connected.');
    if (Platform.OS === 'web') {
      await Promise.all([activeHandle.room.startAudio(), ...activeHandle.audioElements.map(el => el.play())]);
    } else {
      const { AudioSession } = await import('@livekit/react-native');
      const output = Platform.OS === 'ios' ? (speaker ? 'force_speaker' : 'default') : (speaker ? 'speaker' : 'earpiece');
      await AudioSession.selectAudioOutput(output);
    }
  },

  async setMicrophoneEnabled(enabled: boolean): Promise<void> {
    if (!activeHandle?.room?.localParticipant) throw new Error('Call is not connected.');
    await activeHandle.room.localParticipant.setMicrophoneEnabled(enabled, {
      echoCancellation: true,
      noiseSuppression: true,
      autoGainControl: true,
    });
  },

  async _performAgentRpc(method: string, payload: string, timeoutMs = 15000): Promise<AgentRpcResponse> {
    if (!activeHandle?.room?.localParticipant || !activeHandle.agentIdentity) {
      return { ok: false, status: 'error', reason: 'AI assistant is not connected yet.' };
    }
    try {
      const raw = (await activeHandle.room.localParticipant.performRpc({
        destinationIdentity: activeHandle.agentIdentity,
        method,
        payload,
        responseTimeout: timeoutMs,
      })) as string;
      return JSON.parse(raw) as AgentRpcResponse;
    } catch (err) {
      return {
        ok: false,
        status: 'error',
        reason: err instanceof Error ? err.message : 'RPC request failed.',
      };
    }
  },

  async sendSelectedReply(
    turnId: string,
    replyId: string,
    retryKey?: string,
  ): Promise<AgentRpcResponse> {
    const key = retryKey ?? `sel:${turnId}:${replyId}`;
    const requestId = getOrCreateRetryRequestId(key);
    const res = await liveKitAdapter._performAgentRpc(
      RPC_SELECTED_REPLY,
      buildSelectedReplyPayload(turnId, replyId, requestId),
    );
    if (res.status !== 'error' || res.request_id) {
      clearRetryRequestId(key);
    }
    return res;
  },

  async sendCustomReply(text: string, retryKey?: string): Promise<AgentRpcResponse> {
    const key = retryKey ?? `custom:${text.trim()}`;
    const requestId = getOrCreateRetryRequestId(key);
    const res = await liveKitAdapter._performAgentRpc(
      RPC_CUSTOM_REPLY,
      buildCustomReplyPayload(text, requestId),
    );
    if (res.status !== 'error' || res.request_id) {
      clearRetryRequestId(key);
    }
    return res;
  },

  async sendUpdateCallConfig(config: {
    goalText?: string;
    language?: string;
    constraints?: Record<string, unknown>;
  }): Promise<AgentRpcResponse> {
    const payload = JSON.stringify({
      request_id: createRequestId(),
      goal_text: config.goalText,
      language: config.language,
      constraints: config.constraints,
    });
    return liveKitAdapter._performAgentRpc(RPC_UPDATE_CALL_CONFIG, payload, 10000);
  },

  async sendEndCall(): Promise<AgentRpcResponse> {
    return liveKitAdapter._performAgentRpc(RPC_END_CALL, buildEndCallPayload(), 8000);
  },

  async disconnect(callbacks?: LiveCallCallbacks): Promise<void> {
    const handle = activeHandle;
    activeHandle = null;
    pendingRequestIds.clear();
    if (handle) {
      for (const el of handle.audioElements) {
        try {
          el.pause();
          el.srcObject = null;
          el.remove();
        } catch {
          // ignore DOM cleanup errors
        }
      }
      try {
        await handle.room?.disconnect?.();
      } catch {
        // Room may have already disconnected.
      }
      if (Platform.OS !== 'web') {
        const { AudioSession } = await import('@livekit/react-native');
        await AudioSession.stopAudioSession().catch(() => {});
      }
    }
    callbacks?.onStateChange('disconnected', 'Call ended.');
  },
};

export const AI_DISCLOSURE_PREFIX =
  'Hello, I am an AI assistant calling on behalf of';

export function buildAiDisclosure(callerName?: string | null): string {
  const name = callerName?.trim() || 'the caller';
  return `${AI_DISCLOSURE_PREFIX} ${name}. This conversation is AI-assisted.`;
}
