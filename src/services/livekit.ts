import type { CallMode, LiveConnectionState } from '@/types';
import { callService, isBackendConfigured } from './api';

/**
 * LiveKit integration adapter.
 *
 * This module defines the clean contract between the calling UI and the
 * real-time voice transport layer (`@livekit/react-native`).
 *
 * No simulated or fake connections are performed here: when no backend
 * token endpoint is configured, `prepareRoom` returns `unconfigured`.
 */

export interface LiveCallRoomSession {
  callId: string;
  roomName: string;
  livekitUrl: string;
  token: string;
  mode: CallMode;
}

export interface LiveCallCallbacks {
  onStateChange: (state: LiveConnectionState, message?: string) => void;
}

export const liveKitAdapter = {
  async prepareRoom(
    params: {
      recipientId: string;
      mode: CallMode;
      aiInstructions?: string;
      accessToken?: string | null;
    },
    callbacks: LiveCallCallbacks,
  ): Promise<LiveCallRoomSession | null> {
    if (!isBackendConfigured()) {
      callbacks.onStateChange(
        'unconfigured',
        'Real-time voice calling requires a configured backend and LiveKit server.',
      );
      return null;
    }

    callbacks.onStateChange('requesting_token', 'Requesting secure call room…');

    const result = await callService.createCallToken(
      {
        recipientId: params.recipientId,
        mode: params.mode,
        aiInstructions: params.aiInstructions,
      },
      params.accessToken,
    );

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
    };
  },

  async disconnect(callbacks?: LiveCallCallbacks): Promise<void> {
    callbacks?.onStateChange('disconnected', 'Call ended.');
  },
};

export const AI_DISCLOSURE_PREFIX =
  'Hello, I am an AI assistant calling on behalf of';

export function buildAiDisclosure(callerName?: string | null): string {
  const name = callerName?.trim() || 'the caller';
  return `${AI_DISCLOSURE_PREFIX} ${name}. This conversation is AI-assisted.`;
}
