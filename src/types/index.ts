/**
 * Core domain types for CallApp.
 * No mock data — all instances originate from backend APIs.
 */

export type AsyncStatus = 'idle' | 'loading' | 'success' | 'error' | 'offline';

export interface ApiError {
  code: 'UNCONFIGURED' | 'NETWORK' | 'UNAUTHORIZED' | 'NOT_FOUND' | 'VALIDATION' | 'SERVER' | 'UNKNOWN';
  message: string;
}

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; error: ApiError };

export interface UserProfile {
  id: string;
  phoneNumber: string;
  displayName?: string | null;
  avatarUrl?: string | null;
  bio?: string | null;
  isRegistered: true;
  createdAt?: string;
}

export interface UserSearchResult {
  phoneNumber: string;
  registered: boolean;
  user: UserProfile | null;
}

export type CallDirection = 'incoming' | 'outgoing';

export type CallStatus =
  | 'completed'
  | 'missed'
  | 'declined'
  | 'cancelled'
  | 'failed'
  | 'no_answer';

export type CallMode = 'direct' | 'ai_assisted';

export interface CallRecord {
  id: string;
  caller: {
    id: string;
    phoneNumber: string;
    displayName?: string | null;
    avatarUrl?: string | null;
  };
  recipient: {
    id: string;
    phoneNumber: string;
    displayName?: string | null;
    avatarUrl?: string | null;
  };
  direction: CallDirection;
  mode: CallMode;
  status: CallStatus;
  startedAt: string;
  durationSeconds?: number | null;
  hasTranscript?: boolean;
}

export type LiveConnectionState =
  | 'idle'
  | 'requesting_token'
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'disconnected'
  | 'failed'
  | 'unconfigured';

export interface TranscriptEntry {
  id: string;
  speaker: 'ai_assistant' | 'recipient' | 'user' | 'system';
  text: string;
  timestamp: string;
}

export interface AIAssistantBrief {
  recipientId: string;
  recipientName: string;
  recipientPhone: string;
  instructions: string;
  disclosureText: string;
}

export interface NotificationPreferences {
  incomingCalls: boolean;
  missedCalls: boolean;
  aiSummaries: boolean;
  productUpdates: boolean;
}

export interface PrivacySettings {
  discoverableByPhone: boolean;
  allowAiCalls: boolean;
  saveCallTranscripts: boolean;
}

export interface AuthSession {
  accessToken: string;
  user: UserProfile;
}
