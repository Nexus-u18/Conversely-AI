import type { CallTokenRequest } from '@/types';
import { createRequestId } from './converselyEvents';

// Never put goals or constraints in browser history, request URLs or deep links.
type Draft = { request: CallTokenRequest; privateNotes: string };
let pending: (Draft & { id: string }) | undefined;

export function prepareDraft(draft: Draft) {
  pending = { ...draft, id: createRequestId() };
  return pending.id;
}

export function readDraft(id?: string) {
  return pending?.id === id ? pending : undefined;
}

export function clearDraft(id?: string) {
  if (pending?.id === id) pending = undefined;
}
