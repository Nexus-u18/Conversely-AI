/**
 * Typed protocol helpers for communicating with the deployed `conversely-agent`
 * over LiveKit Data Channels & RPC (zero external runtime dependencies).
 *
 * Matches docs/events-contract.md (schema_version: "1.0").
 */

export const PRIVATE_EVENTS_TOPIC = 'conversely.events';
export const PUBLIC_STATUS_TOPIC = 'conversely.status';

export const RPC_SELECTED_REPLY = 'selected_reply';
export const RPC_CUSTOM_REPLY = 'custom_reply';
export const RPC_UPDATE_CALL_CONFIG = 'update_call_config';
export const RPC_END_CALL = 'end_call';

export interface SuggestedReply {
  id: string;
  text: string;
  intent: string;
  requires_confirmation: boolean;
}

export interface ConflictInfo {
  detected: boolean;
  kind?: string | null;
  field?: string | null;
  reason?: string | null;
  expected_value?: unknown;
  proposed_value?: unknown;
  difference?: number | null;
  severity: 'info' | 'warning' | 'critical';
}

export interface GoalRequirementItem {
  key: string;
  label: string;
  status: string;
  value?: unknown;
  detail?: string | null;
}

export type AgentPrivateEvent =
  | { type: 'agent_ready'; call_id: string; language: string; goal_text: string; llm_primary: string; quick_replies: SuggestedReply[] }
  | { type: 'transcript'; call_id: string; turn_id: string; speaker: 'regular_user'; text: string; is_final: boolean; language?: string | null }
  | { type: 'suggestions'; call_id: string; turn_id: string; replies: SuggestedReply[]; conflict?: ConflictInfo | null; provider?: string | null; latency_ms?: number | null; degraded?: boolean }
  | { type: 'constraint_warning'; call_id: string; turn_id: string; warnings: ConflictInfo[] }
  | { type: 'goal_progress'; call_id: string; goal: string; overall_status: string; items: GoalRequirementItem[]; missing_information: string[] }
  | { type: 'agent_activity'; call_id: string; turn_id?: string | null; status: string; tool?: string | null }
  | { type: 'call_summary'; call_id: string; summary: Record<string, unknown> }
  | { type: 'agent_error'; call_id: string; code: string; message: string; recoverable: boolean; turn_id?: string | null };

export interface SpeakingStatusEvent {
  type: 'speaking_status';
  status: 'idle' | 'synthesizing' | 'speaking' | 'error';
  timestamp: string;
}

export interface AgentRpcResponse {
  ok: boolean;
  status: 'accepted' | 'duplicate' | 'rejected' | 'unauthorized' | 'stale' | 'busy' | 'error';
  request_id?: string | null;
  spoken_text?: string | null;
  reason?: string | null;
}

export function createRequestId(): string {
  if (typeof globalThis.crypto?.randomUUID === 'function') {
    return globalThis.crypto.randomUUID();
  }
  return `req_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

export function parsePrivateAgentEvent(raw: string): AgentPrivateEvent | null {
  try {
    const parsed = JSON.parse(raw) as { type?: string };
    return typeof parsed?.type === 'string' ? (parsed as AgentPrivateEvent) : null;
  } catch {
    return null;
  }
}

export function parsePublicStatusEvent(raw: string): SpeakingStatusEvent | null {
  try {
    const parsed = JSON.parse(raw) as SpeakingStatusEvent;
    return parsed?.type === 'speaking_status' ? parsed : null;
  } catch {
    return null;
  }
}

export function buildSelectedReplyPayload(turnId: string, replyId: string, requestId = createRequestId()): string {
  return JSON.stringify({ request_id: requestId, turn_id: turnId, reply_id: replyId });
}

export function buildCustomReplyPayload(text: string, requestId = createRequestId()): string {
  return JSON.stringify({ request_id: requestId, text: text.trim() });
}

export function buildEndCallPayload(requestId = createRequestId()): string {
  return JSON.stringify({ request_id: requestId });
}
