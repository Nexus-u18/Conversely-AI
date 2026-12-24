import { router, useLocalSearchParams } from 'expo-router';
import {
  AlertTriangle,
  Mic,
  MicOff,
  PhoneOff,
  Send,
  ShieldCheck,
  Volume2,
  VolumeX,
} from 'lucide-react-native';
import React, { useEffect, useRef, useState } from 'react';
import {
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AiIcon, Avatar, Badge, WaveformIndicator } from '@/components/ui';
import { Colors, Radius, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { readDraft, clearDraft } from '@/services/callDraft';
import { callService } from '@/services/api';
import type {
  AgentPrivateEvent,
  ConflictInfo,
  SpeakingStatusEvent,
  SuggestedReply,
} from '@/services/converselyEvents';
import { liveKitAdapter } from '@/services/livekit';
import type { CallMode, CallSummaryRecord, LiveConnectionState } from '@/types';

function formatElapsed(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
}

export default function LiveCallScreen() {
  const params = useLocalSearchParams<{
    callId?: string;
    role?: 'caller' | 'recipient';
    recipientId?: string;
    recipientName?: string;
    recipientPhone?: string;
    recipientAvatar?: string;
    mode?: CallMode;
    draftId?: string;
  }>();

  const { session } = useAuth();
  const mode: CallMode = params.mode === 'ai_assisted' ? 'ai_assisted' : 'direct';
  const role: 'caller' | 'recipient' = params.role === 'recipient' ? 'recipient' : 'caller';
  const isAssistedUser = mode === 'ai_assisted' && role === 'caller';
  const recipientName = params.recipientName || 'Recipient';
  const isDemoCall = params.recipientId === 'demo-user';

  const [draft] = useState(() => readDraft(params.draftId));
  const [audioBlocked, setAudioBlocked] = useState(false);
  const [peerJoined, setPeerJoined] = useState(false);
  const [ending, setEnding] = useState(false);
  const summaryRef = useRef<CallSummaryRecord | null>(null);
  const latestTurn = useRef('');
  const activeCallIdRef = useRef<string | null>(null);

  const [connectionState, setConnectionState] = useState<LiveConnectionState>(isDemoCall ? 'requesting_token' : 'idle');
  const [statusMessage, setStatusMessage] = useState(isDemoCall ? 'Preparing demo call room…' : 'Initializing call…');
  // Assisted user mic starts OFF by default; Regular user speaks normally.
  const [muted, setMuted] = useState(isAssistedUser);
  const [speaker, setSpeaker] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  // Live agent state (assisted user ONLY — never populated for regular user)
  const [speakingStatus, setSpeakingStatus] = useState<SpeakingStatusEvent['status']>('idle');
  const [agentReady, setAgentReady] = useState(false);
  const [transcript, setTranscript] = useState('');
  const [currentTurnId, setCurrentTurnId] = useState<string>('quick');
  const [suggestions, setSuggestions] = useState<SuggestedReply[]>([]);
  const [quickReplies, setQuickReplies] = useState<SuggestedReply[]>([]);
  const [warnings, setWarnings] = useState<ConflictInfo[]>([]);
  const [goalStatus, setGoalStatus] = useState<string | null>(null);
  const [activityText, setActivityText] = useState<string | null>(null);
  const [agentError, setAgentError] = useState<string | null>(null);
  const [budget, setBudget] = useState(() => String(draft?.request.constraints?.maxBudget ?? ''));
  const [savingBudget, setSavingBudget] = useState(false);
  const [customText, setCustomText] = useState('');
  const [sendingReply, setSendingReply] = useState(false);
  const [summary, setSummary] = useState<CallSummaryRecord | null>(null);
  const [callEnded, setCallEnded] = useState(false);

  const handlePrivateEvent = (event: AgentPrivateEvent) => {
    if (!isAssistedUser) return;
    switch (event.type) {
      case 'agent_ready':
        setAgentReady(true);
        setQuickReplies(event.quick_replies ?? []);
        setStatusMessage('AI copilot ready — approve every reply before speaking');
        break;
      case 'transcript':
        if (Number(event.turn_id.slice(5)) < Number(latestTurn.current.slice(5))) return;
        setTranscript(event.text);
        if (event.turn_id !== latestTurn.current) {
          latestTurn.current = event.turn_id;
          setCurrentTurnId(event.turn_id);
          setSuggestions([]);
          setWarnings([]);
          setActivityText(null);
        }
        break;
      case 'suggestions':
        if (latestTurn.current !== event.turn_id) return;
        setSuggestions(event.replies ?? []);
        setAgentError(null);
        break;
      case 'constraint_warning':
        if (latestTurn.current !== event.turn_id) return;
        setWarnings(event.warnings ?? []);
        break;
      case 'goal_progress':
        setGoalStatus(event.overall_status);
        break;
      case 'agent_activity':
        if (event.turn_id && latestTurn.current !== event.turn_id) return;
        setActivityText(event.status);
        break;
      case 'agent_error':
        if (event.turn_id && latestTurn.current !== event.turn_id) return;
        setAgentError(event.message);
        break;
      case 'call_summary': {
        const s = event.summary as Record<string, any>;
        summaryRef.current = {
          callId: event.call_id,
          goal: String(s.goal ?? ''),
          goalStatus: (s.goal_status ?? 'incomplete') as CallSummaryRecord['goalStatus'],
          confirmedDetails: (s.confirmed_details ?? {}) as Record<string, unknown>,
          tentativeOffers: (s.tentative_offers ?? []) as Record<string, unknown>[],
          rejectedOffers: (s.rejected_offers ?? []) as Record<string, unknown>[],
          disputedItems: (s.disputed_items ?? []) as Record<string, unknown>[],
          unresolvedItems: (s.unresolved_items ?? []) as string[],
          nextSteps: (s.next_steps ?? []) as string[],
          receivedAt: new Date().toISOString(),
        };
        setSummary(summaryRef.current);
        break;
      }
      default:
        break;
    }
  };

  useEffect(() => {
    let active = true;
    const timers: ReturnType<typeof setTimeout>[] = [];

    if (isDemoCall) {
      timers.push(
        setTimeout(() => {
          if (!active) return;
          setConnectionState('connecting');
          setStatusMessage(`Ringing ${recipientName}…`);
        }, 700),
      );
      timers.push(
        setTimeout(() => {
          if (!active) return;
          setConnectionState('connected');
          setStatusMessage(
            mode === 'ai_assisted' ? 'AI assistant connected (demo)' : 'Connected (demo call)',
          );
        }, 2100),
      );
      return () => {
        active = false;
        timers.forEach(clearTimeout);
      };
    }

    const callbacks = {
      onStateChange: (state: LiveConnectionState, msg?: string) => {
        if (!active) return;
        if (state === 'disconnected') setAgentReady(false);
        if (state === 'disconnected' && summaryRef.current) setCallEnded(true);
        setConnectionState(state);
        if (msg) setStatusMessage(msg);
      },
      onPrivateEvent: (event: AgentPrivateEvent) => {
        if (active) handlePrivateEvent(event);
      },
      onPeerJoined: () => {
        if (active) setPeerJoined(true);
      },
      onAudioBlocked: setAudioBlocked,
      onSpeakingStatus: (st: SpeakingStatusEvent) => {
        if (!active) return;
        setSpeakingStatus(st.status);
      },
    };

    const start = async () => {
      if (role === 'recipient' && !params.callId) {
        callbacks.onStateChange('failed', 'Missing incoming call.');
        return;
      }
      if (role === 'caller' && (!draft || draft.request.mode !== mode || draft.request.recipientId !== params.recipientId)) {
        callbacks.onStateChange('failed', 'Please prepare the call again.');
        return;
      }
      const roomSession =
        role === 'recipient' && params.callId
          ? await liveKitAdapter.acceptRoom(params.callId, session?.accessToken, callbacks)
          : await liveKitAdapter.prepareRoom(
              {
                ...draft!.request,
                accessToken: session?.accessToken,
              },
              callbacks,
            );

      if (!roomSession) {
        if (role === 'recipient') activeCallIdRef.current = null;
        return;
      }
      if (!active) {
        await callService.endCall(roomSession.callId, session?.accessToken);
        return;
      }
      activeCallIdRef.current = roomSession.callId;
      const joined = await liveKitAdapter.connectSession(roomSession, callbacks);
      if (!joined) {
        activeCallIdRef.current = null;
        await callService.endCall(roomSession.callId, session?.accessToken);
        return;
      }
      if (!active) await liveKitAdapter.disconnect();
    };

    void Promise.resolve().then(() => active ? start() : undefined);

    return () => {
      active = false;
      clearDraft(params.draftId);
      if (activeCallIdRef.current) void callService.endCall(activeCallIdRef.current, session?.accessToken);
      void liveKitAdapter.disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isDemoCall, mode, role, params.callId, params.recipientId, session?.accessToken]);

  useEffect(() => {
    if (connectionState !== 'connected' || (!isDemoCall && !peerJoined)) return;
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [connectionState, peerJoined, isDemoCall]);

  useEffect(() => {
    const callId = activeCallIdRef.current;
    if (!callId || role !== 'caller' || peerJoined || connectionState !== 'connected') return;
    const started = Date.now();
    let cancelled = false;
    const timer = setInterval(async () => {
      const result = await callService.getCall(callId, session?.accessToken);
      if (!result.ok || cancelled || activeCallIdRef.current !== callId) return;
      if (result.data.status === 'ringing' && Date.now() - started > 90000) {
        const stopped = await callService.cancelCall(callId, session?.accessToken);
        if (cancelled || !stopped.ok) return;
      } else if (['ringing', 'active'].includes(result.data.status)) return;
      clearInterval(timer);
      await liveKitAdapter.disconnect();
      setStatusMessage(result.data.status === 'declined' ? 'Call declined.' : 'Call ended or unanswered.');
    }, 2500);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [connectionState, peerJoined, role, session]);

  const handleToggleMute = async () => {
    const nextMuted = !muted;
    try {
      await liveKitAdapter.setMicrophoneEnabled(!nextMuted);
      setMuted(nextMuted);
    } catch {
      setStatusMessage('Check microphone permission and try again.');
    }
  };

  const handleApproveReply = async (turnId: string, replyId: string) => {
    if (sendingReply || !isAssistedUser) return;
    setSendingReply(true);
    setAgentError(null);
    const res = await liveKitAdapter.sendSelectedReply(turnId, replyId);
    setSendingReply(false);
    if (!res.ok) {
      setAgentError(res.reason || 'Could not play reply. Tap again to retry.');
    }
  };

  const handleSendCustom = async () => {
    const text = customText.trim();
    if (!text || sendingReply || !isAssistedUser) return;
    setSendingReply(true);
    setAgentError(null);
    const res = await liveKitAdapter.sendCustomReply(text);
    setSendingReply(false);
    if (res.ok) {
      setCustomText(current => current.trim() === text ? '' : current);
    } else {
      setAgentError(res.reason || 'Could not play custom reply. Tap Send to retry.');
    }
  };

  const updateBudget = async () => {
    if (!agentReady || savingBudget) return;
    if (!/^\d+(\.\d{1,2})?$/.test(budget.trim()) || !Number.isFinite(Number(budget))) {
      setAgentError('Enter a non-negative budget in rupees.');
      return;
    }
    setSavingBudget(true);
    // Send all explicit constraints for compatibility with the deployed worker.
    const c = draft?.request.constraints;
    const result = await liveKitAdapter.sendUpdateCallConfig({ constraints: {
      preferred_day: c?.preferredDay, alternative_days: c?.alternativeDays,
      unavailable_days: c?.unavailableDays, available_after: c?.availableAfter,
      available_before: c?.availableBefore, advance_payment_allowed: c?.advancePaymentAllowed,
      max_budget: Number(budget),
    } });
    setSavingBudget(false);
    if (!result.ok) {
      setAgentError(result.reason ?? 'Budget update failed.');
      return;
    }
    setAgentError(null);
    setSuggestions([]);
    setWarnings(current => current.filter(w => w.kind !== 'budget_conflict' || Number(w.proposed_value) > Number(budget)));
    setActivityText('Budget updated. New replies will use this limit.');
  };

  const handleEndCall = async () => {
    if (ending) return;
    setEnding(true);
    const callId = activeCallIdRef.current;
    activeCallIdRef.current = null;
    if (isAssistedUser && agentReady && !summaryRef.current) {
      await liveKitAdapter.sendEndCall();
      // The final data packet can arrive just after the RPC response.
      for (let i = 0; i < 15 && !summaryRef.current; i++) {
        await new Promise(resolve => setTimeout(resolve, 80));
      }
    }
    await liveKitAdapter.disconnect({
      onStateChange: (state, msg) => {
        setConnectionState(state);
        if (msg) setStatusMessage(msg);
      },
    });
    let finalSummary = summaryRef.current;
    if (callId && session?.accessToken && !isDemoCall) {
      if (role === 'caller' && !peerJoined && !agentReady && connectionState !== 'disconnected') {
        const cancelled = await callService.cancelCall(callId, session.accessToken);
        if (!cancelled.ok) await callService.endCall(callId, session.accessToken);
      } else {
        await callService.endCall(callId, session.accessToken);
      }
      if (isAssistedUser && !finalSummary) {
        const fetched = await callService.getSummary(callId, session.accessToken);
        if (fetched.ok) {
          finalSummary = fetched.data;
          setSummary(fetched.data);
        }
      }
    }
    if (isAssistedUser && finalSummary) {
      setCallEnded(true);
      return;
    }
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace('/' as any);
    }
  };

  const closeAfterSummary = () => {
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace('/' as any);
    }
  };

  const stateLabel =
    connectionState === 'connected'
      ? peerJoined || isDemoCall ? formatElapsed(elapsedSeconds) : 'Ringing…'
      : connectionState === 'reconnecting'
        ? 'Reconnecting…'
        : connectionState === 'unconfigured'
          ? 'Not connected'
          : connectionState === 'failed'
            ? 'Connection failed'
            : connectionState === 'connecting'
              ? 'Connecting…'
              : connectionState === 'requesting_token'
                ? 'Preparing secure room…'
                : 'Ended';

  const isWaveActive = connectionState === 'connected' && (!muted || speakingStatus === 'speaking');

  if (callEnded && summary) {
    return (
      <SafeAreaView style={styles.safeArea}>
        <ScrollView contentContainerStyle={styles.summaryWrap}>
          <Badge label={`Summary · ${summary.goalStatus.replace('_', ' ')}`} variant="olive" />
          <Text style={styles.name}>{summary.goal || 'Call Summary'}</Text>
          <View style={styles.panelCard}>
            <Text style={styles.panelLabel}>Confirmed details</Text>
            <Text style={styles.panelBody}>
              {Object.keys(summary.confirmedDetails).length > 0
                ? Object.entries(summary.confirmedDetails)
                    .map(([k, v]) => `${k}: ${String(v)}`)
                    .join('\n')
                : 'No details were confirmed.'}
            </Text>
          </View>
          {summary.unresolvedItems.length > 0 ? (
            <View style={[styles.panelCard, styles.warnCard]}>
              <Text style={styles.panelLabel}>Unresolved / disputed</Text>
              {summary.unresolvedItems.map((item, idx) => (
                <Text key={idx} style={styles.panelBody}>
                  • {item}
                </Text>
              ))}
            </View>
          ) : null}
          {summary.nextSteps.length > 0 ? (
            <View style={styles.panelCard}>
              <Text style={styles.panelLabel}>Next steps</Text>
              {summary.nextSteps.map((step, idx) => (
                <Text key={idx} style={styles.panelBody}>
                  • {step}
                </Text>
              ))}
            </View>
          ) : null}
          <Pressable onPress={closeAfterSummary} style={styles.doneBtn}>
            <Text style={styles.doneBtnText}>Done</Text>
          </Pressable>
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.container}>
        <View style={styles.topRow}>
          {mode === 'ai_assisted' ? (
            <Badge
              label={
                speakingStatus === 'speaking'
                  ? 'Assistant speaking'
                  : speakingStatus === 'synthesizing'
                    ? 'Preparing speech…'
                    : 'AI-assisted call'
              }
              variant="olive"
              icon={<AiIcon size={12} color={Colors.olive} />}
            />
          ) : (
            <Badge label="In-app voice call" variant="stone" />
          )}
        </View>

        <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={styles.center}>
          <View style={styles.avatarRing}>
            <Avatar
              name={recipientName}
              imageUrl={params.recipientAvatar}
              size={isAssistedUser ? 72 : 112}
              variant="olive"
            />
          </View>
          <Text style={styles.name}>{recipientName}</Text>
          <Text style={styles.timer}>{stateLabel}</Text>
          <Text style={styles.statusDetail}>{statusMessage}</Text>

          <View style={styles.waveWrap}>
            <WaveformIndicator
              active={isWaveActive}
              color={isWaveActive ? Colors.sageGrey : 'rgba(196,198,180,0.4)'}
              barCount={9}
              height={isAssistedUser ? 26 : 40}
            />
          </View>

          {mode === 'ai_assisted' ? (
            <View style={styles.disclosurePill}>
              <ShieldCheck size={14} color={Colors.sageGrey} />
              <Text style={styles.disclosureText}>
                {isAssistedUser
                  ? 'Private copilot · nothing is spoken without your tap.'
                  : 'Assisted call — live transcription & synthesized voice active.'}
              </Text>
            </View>
          ) : null}

          {isAssistedUser ? (
            <View style={styles.copilotSection}>
              {draft?.privateNotes ? <Text style={styles.metaText}>Private notes · {draft.privateNotes}</Text> : null}
              {goalStatus ? (
                <Text style={styles.metaText}>Goal status: {goalStatus.replace('_', ' ')}</Text>
              ) : null}
              {activityText ? <Text style={styles.metaText}>{activityText}</Text> : null}

              {warnings.length > 0 ? (
                <View style={[styles.panelCard, styles.warnCard]}>
                  <View style={styles.warnHeader}>
                    <AlertTriangle size={14} color="#F2C14E" />
                    <Text style={styles.warnTitle}>Warning</Text>
                  </View>
                  {warnings.map((w, idx) => (
                    <Text key={idx} style={styles.panelBody}>
                      {w.reason}
                    </Text>
                  ))}
                </View>
              ) : null}

              {transcript ? (
                <View style={styles.panelCard}>
                  <Text style={styles.panelLabel}>Live transcript</Text>
                  <Text style={styles.panelBody}>{transcript}</Text>
                </View>
              ) : null}

              {agentError ? <Text style={styles.errorText}>{agentError}</Text> : null}

              {suggestions.length > 0 ? (
                <View style={styles.repliesWrap}>
                  <Text style={styles.panelLabel}>Suggested replies (tap to speak)</Text>
                  {suggestions.map((reply) => (
                    <Pressable
                      key={`${currentTurnId}:${reply.id}`}
                      accessibilityRole="button"
                      disabled={!agentReady || sendingReply || savingBudget || ending}
                      onPress={() => handleApproveReply(currentTurnId, reply.id)}
                      style={[styles.replyBtn, sendingReply && styles.replyBtnDisabled]}>
                      <Text style={styles.replyText}>{reply.text}</Text>
                    </Pressable>
                  ))}
                </View>
              ) : null}

              {quickReplies.length > 0 ? (
                <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.quickScroll}>
                  {quickReplies.map((qr) => (
                    <Pressable
                      key={qr.id}
                      accessibilityRole="button"
                      disabled={!agentReady || sendingReply || ending}
                      onPress={() => handleApproveReply('quick', qr.id)}
                      style={styles.quickChip}>
                      <Text style={styles.quickText}>{qr.text}</Text>
                    </Pressable>
                  ))}
                </ScrollView>
              ) : null}

              <View style={styles.customRow}>
                <TextInput
                  style={styles.customInput}
                  value={customText}
                  onChangeText={setCustomText}
                  placeholder="Type a custom reply…"
                  placeholderTextColor="rgba(232,229,217,0.5)"
                  maxLength={500}
                />
                <Pressable
                  accessibilityLabel="Speak custom reply"
                  accessibilityRole="button"
                  onPress={handleSendCustom}
                  disabled={sendingReply || ending || !agentReady || !customText.trim()}
                  style={styles.sendBtn}>
                  <Send size={16} color={Colors.charcoal} />
                </Pressable>
              </View>
              {agentReady ? (
                <View style={styles.customRow}>
                  <TextInput
                    style={styles.customInput}
                    accessibilityLabel="Maximum budget in rupees"
                    placeholder="Maximum budget (INR)"
                    placeholderTextColor="rgba(232,229,217,0.7)"
                    keyboardType="numeric"
                    editable={!savingBudget}
                    value={budget}
                    onChangeText={setBudget}
                  />
                  <Pressable accessibilityRole="button" style={styles.replyBtn}
                    disabled={savingBudget || sendingReply} onPress={updateBudget}>
                    <Text style={styles.replyText}>{savingBudget ? 'Saving…' : 'Update budget'}</Text>
                  </Pressable>
                </View>
              ) : null}
            </View>
          ) : null}
        </ScrollView>

        <View style={styles.controls}>
          <Pressable
            onPress={handleToggleMute}
            accessibilityRole="button"
            accessibilityLabel={muted ? 'Unmute microphone' : 'Mute microphone'}
            style={[styles.controlBtn, muted && styles.controlBtnActive]}>
            {muted ? (
              <MicOff size={24} color={Colors.charcoal} />
            ) : (
              <Mic size={24} color={Colors.white} />
            )}
            <Text style={[styles.controlLabel, muted && styles.controlLabelActive]}>
              {muted ? 'Unmute' : 'Mute'}
            </Text>
          </Pressable>

          <Pressable
            disabled={ending}
            onPress={handleEndCall}
            accessibilityRole="button"
            accessibilityLabel="End call"
            style={styles.endCallBtn}>
            <PhoneOff size={26} color={Colors.white} />
            <Text style={styles.endCallLabel}>End</Text>
          </Pressable>

          <Pressable
            onPress={async () => {
              try {
                await liveKitAdapter.enablePlayback(!speaker);
                setAudioBlocked(false);
                setSpeaker(!speaker);
              } catch {
                setStatusMessage('Audio unavailable. Check device permissions and try again.');
              }
            }}
            accessibilityRole="button"
            accessibilityLabel={Platform.OS === 'web' ? 'Enable audio playback' : speaker ? 'Disable speaker' : 'Enable speaker'}
            style={[styles.controlBtn, speaker && styles.controlBtnActive]}>
            {speaker ? (
              <Volume2 size={24} color={Colors.charcoal} />
            ) : (
              <VolumeX size={24} color={Colors.white} />
            )}
            <Text style={[styles.controlLabel, speaker && styles.controlLabelActive]}>
              {Platform.OS === 'web' ? audioBlocked ? 'Enable audio' : 'Play audio' : 'Speaker'}
            </Text>
          </Pressable>
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: Colors.charcoal },
  container: {
    flex: 1,
    paddingHorizontal: Spacing.xl,
    paddingTop: Spacing.md,
    paddingBottom: Spacing.xl,
    justifyContent: 'space-between',
  },
  topRow: { alignItems: 'center', marginBottom: Spacing.sm },
  center: { alignItems: 'center', gap: Spacing.xs, paddingBottom: Spacing.lg },
  avatarRing: {
    padding: 8,
    borderRadius: Radius.full,
    borderWidth: 1,
    borderColor: 'rgba(196,198,180,0.35)',
    marginBottom: Spacing.xs,
  },
  name: {
    fontSize: 24,
    fontWeight: '600',
    color: Colors.white,
    letterSpacing: -0.3,
    textAlign: 'center',
  },
  timer: { fontSize: 15, fontWeight: '500', color: Colors.sageGrey },
  statusDetail: {
    fontSize: 12,
    lineHeight: 17,
    color: 'rgba(232,229,217,0.78)',
    textAlign: 'center',
    maxWidth: 300,
  },
  waveWrap: { marginTop: Spacing.sm },
  disclosurePill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.xs,
    backgroundColor: 'rgba(255,255,255,0.08)',
    paddingHorizontal: Spacing.md,
    paddingVertical: 6,
    borderRadius: Radius.full,
    marginTop: Spacing.sm,
  },
  disclosureText: { fontSize: 11, color: Colors.stone },
  copilotSection: { width: '100%', gap: Spacing.sm, marginTop: Spacing.md },
  metaText: { fontSize: 12, color: Colors.sageGrey, textAlign: 'center' },
  panelCard: {
    width: '100%',
    backgroundColor: 'rgba(255,255,255,0.08)',
    borderRadius: Radius.lg,
    padding: Spacing.md,
    gap: 4,
  },
  warnCard: {
    borderWidth: 1,
    borderColor: 'rgba(242,193,78,0.55)',
    backgroundColor: 'rgba(242,193,78,0.12)',
  },
  warnHeader: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  warnTitle: { fontSize: 12, fontWeight: '700', color: '#F2C14E' },
  panelLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.sageGrey,
    textTransform: 'uppercase',
    letterSpacing: 0.4,
  },
  panelBody: { fontSize: 13, lineHeight: 18, color: Colors.white },
  errorText: { fontSize: 12, color: '#F5A39E', textAlign: 'center' },
  repliesWrap: { gap: Spacing.xs },
  replyBtn: {
    backgroundColor: Colors.olive,
    borderRadius: Radius.lg,
    paddingVertical: 10,
    paddingHorizontal: Spacing.md,
  },
  replyBtnDisabled: { opacity: 0.6 },
  replyText: { fontSize: 13, fontWeight: '500', color: Colors.white },
  quickScroll: { height: 44, flexGrow: 0 },
  quickChip: {
    backgroundColor: 'rgba(255,255,255,0.12)',
    borderRadius: Radius.full,
    paddingHorizontal: Spacing.md,
    paddingVertical: 7,
    marginRight: Spacing.xs,
  },
  quickText: { fontSize: 12, color: Colors.stone },
  customRow: { flexDirection: 'row', gap: Spacing.xs, alignItems: 'center' },
  customInput: {
    flex: 1,
    backgroundColor: 'rgba(255,255,255,0.1)',
    borderRadius: Radius.full,
    paddingHorizontal: Spacing.md,
    paddingVertical: 10,
    color: Colors.white,
    fontSize: 13,
  },
  sendBtn: {
    width: 44,
    height: 44,
    borderRadius: 20,
    backgroundColor: Colors.stone,
    alignItems: 'center',
    justifyContent: 'center',
  },
  summaryWrap: { padding: Spacing.xl, gap: Spacing.md },
  doneBtn: {
    backgroundColor: Colors.olive,
    borderRadius: Radius.full,
    paddingVertical: 14,
    alignItems: 'center',
    marginTop: Spacing.md,
  },
  doneBtnText: { fontSize: 15, fontWeight: '600', color: Colors.white },
  controls: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-around' },
  controlBtn: {
    width: 68,
    height: 68,
    borderRadius: Radius.full,
    backgroundColor: 'rgba(255,255,255,0.12)',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
  },
  controlBtnActive: { backgroundColor: Colors.stone },
  controlLabel: { fontSize: 11, fontWeight: '500', color: Colors.white, marginTop: 2 },
  controlLabelActive: { color: Colors.charcoal },
  endCallBtn: {
    width: 76,
    height: 76,
    borderRadius: Radius.full,
    backgroundColor: Colors.error,
    alignItems: 'center',
    justifyContent: 'center',
  },
  endCallLabel: { fontSize: 11, fontWeight: '600', color: Colors.white, marginTop: 2 },
});
