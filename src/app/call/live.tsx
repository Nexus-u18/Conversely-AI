import { router, useLocalSearchParams } from 'expo-router';
import {
  Mic,
  MicOff,
  PhoneOff,
  ShieldCheck,
  Volume2,
  VolumeX,
} from 'lucide-react-native';
import React, { useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AiIcon, Avatar, Badge, WaveformIndicator } from '@/components/ui';
import { Colors, Radius, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { liveKitAdapter } from '@/services/livekit';
import type { CallMode, LiveConnectionState } from '@/types';

function formatElapsed(seconds: number): string {
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins.toString().padStart(2, '0')}:${secs.toString().padStart(2, '0')}`;
}

export default function LiveCallScreen() {
  const params = useLocalSearchParams<{
    recipientId?: string;
    recipientName?: string;
    recipientPhone?: string;
    recipientAvatar?: string;
    mode?: CallMode;
    aiInstructions?: string;
  }>();

  const { session } = useAuth();
  const mode: CallMode = params.mode === 'ai_assisted' ? 'ai_assisted' : 'direct';
  const recipientName = params.recipientName || 'Recipient';
  const isDemoCall = params.recipientId === 'demo-user';

  const [connectionState, setConnectionState] =
    useState<LiveConnectionState>('idle');
  const [statusMessage, setStatusMessage] = useState('Initializing call…');
  const [muted, setMuted] = useState(false);
  const [speaker, setSpeaker] = useState(false);
  const [elapsedSeconds, setElapsedSeconds] = useState(0);

  useEffect(() => {
    let active = true;
    const timers: ReturnType<typeof setTimeout>[] = [];

    if (isDemoCall) {
      setConnectionState('requesting_token');
      setStatusMessage('Preparing demo call room…');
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

    liveKitAdapter.prepareRoom(
      {
        recipientId: params.recipientId ?? '',
        mode,
        aiInstructions: params.aiInstructions,
        accessToken: session?.accessToken,
      },
      {
        onStateChange: (state, msg) => {
          if (!active) return;
          setConnectionState(state);
          if (msg) setStatusMessage(msg);
        },
      },
    );

    return () => {
      active = false;
      liveKitAdapter.disconnect();
    };
  }, [isDemoCall, mode, params.aiInstructions, params.recipientId, recipientName, session?.accessToken]);

  useEffect(() => {
    if (connectionState !== 'connected') return;
    const timer = setInterval(() => {
      setElapsedSeconds((prev) => prev + 1);
    }, 1000);
    return () => clearInterval(timer);
  }, [connectionState]);

  const handleEndCall = async () => {
    await liveKitAdapter.disconnect({
      onStateChange: (state, msg) => {
        setConnectionState(state);
        if (msg) setStatusMessage(msg);
      },
    });
    if (router.canGoBack()) {
      router.back();
    } else {
      router.replace('/' as any);
    }
  };

  const stateLabel =
    connectionState === 'connected'
      ? formatElapsed(elapsedSeconds)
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

  const isWaveActive = connectionState === 'connected' && !muted;

  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.container}>
        <View style={styles.topRow}>
          {mode === 'ai_assisted' ? (
            <Badge
              label="AI-assisted call"
              variant="olive"
              icon={<AiIcon size={12} color={Colors.olive} />}
            />
          ) : (
            <Badge label="In-app voice call" variant="stone" />
          )}
        </View>

        <View style={styles.center}>
          <View style={styles.avatarRing}>
            <Avatar
              name={recipientName}
              imageUrl={params.recipientAvatar}
              size={112}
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
              height={40}
            />
          </View>

          {mode === 'ai_assisted' ? (
            <View style={styles.disclosurePill}>
              <ShieldCheck size={14} color={Colors.sageGrey} />
              <Text style={styles.disclosureText}>
                AI disclosure is announced at the start of every call.
              </Text>
            </View>
          ) : null}
        </View>

        <View style={styles.controls}>
          <Pressable
            onPress={() => setMuted((prev) => !prev)}
            accessibilityRole="button"
            accessibilityLabel={muted ? 'Unmute microphone' : 'Mute microphone'}
            style={[styles.controlBtn, muted && styles.controlBtnActive]}>
            {muted ? (
              <MicOff size={24} color={Colors.charcoal} />
            ) : (
              <Mic size={24} color={Colors.white} />
            )}
            <Text
              style={[
                styles.controlLabel,
                muted && styles.controlLabelActive,
              ]}>
              {muted ? 'Unmute' : 'Mute'}
            </Text>
          </Pressable>

          <Pressable
            onPress={handleEndCall}
            accessibilityRole="button"
            accessibilityLabel="End call"
            style={styles.endCallBtn}>
            <PhoneOff size={26} color={Colors.white} />
            <Text style={styles.endCallLabel}>End</Text>
          </Pressable>

          <Pressable
            onPress={() => setSpeaker((prev) => !prev)}
            accessibilityRole="button"
            accessibilityLabel={speaker ? 'Disable speaker' : 'Enable speaker'}
            style={[styles.controlBtn, speaker && styles.controlBtnActive]}>
            {speaker ? (
              <Volume2 size={24} color={Colors.charcoal} />
            ) : (
              <VolumeX size={24} color={Colors.white} />
            )}
            <Text
              style={[
                styles.controlLabel,
                speaker && styles.controlLabelActive,
              ]}>
              Speaker
            </Text>
          </Pressable>
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: Colors.charcoal,
  },
  container: {
    flex: 1,
    paddingHorizontal: Spacing.xxl,
    paddingTop: Spacing.lg,
    paddingBottom: Spacing.xxxl,
    justifyContent: 'space-between',
  },
  topRow: {
    alignItems: 'center',
  },
  center: {
    alignItems: 'center',
    gap: Spacing.sm,
  },
  avatarRing: {
    padding: 10,
    borderRadius: Radius.full,
    borderWidth: 1,
    borderColor: 'rgba(196,198,180,0.35)',
    marginBottom: Spacing.md,
  },
  name: {
    fontSize: 28,
    fontWeight: '600',
    color: Colors.white,
    letterSpacing: -0.4,
    textAlign: 'center',
  },
  timer: {
    fontSize: 16,
    fontWeight: '500',
    color: Colors.sageGrey,
  },
  statusDetail: {
    fontSize: 13,
    lineHeight: 19,
    color: 'rgba(232,229,217,0.78)',
    textAlign: 'center',
    maxWidth: 280,
    marginTop: 2,
  },
  waveWrap: {
    marginTop: Spacing.xl,
  },
  disclosurePill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
    backgroundColor: 'rgba(255,255,255,0.08)',
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.full,
    marginTop: Spacing.xl,
  },
  disclosureText: {
    fontSize: 12,
    color: Colors.stone,
  },
  controls: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-around',
  },
  controlBtn: {
    width: 68,
    height: 68,
    borderRadius: Radius.full,
    backgroundColor: 'rgba(255,255,255,0.12)',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
  },
  controlBtnActive: {
    backgroundColor: Colors.stone,
  },
  controlLabel: {
    fontSize: 11,
    fontWeight: '500',
    color: Colors.white,
    marginTop: 2,
  },
  controlLabelActive: {
    color: Colors.charcoal,
  },
  endCallBtn: {
    width: 76,
    height: 76,
    borderRadius: Radius.full,
    backgroundColor: Colors.error,
    alignItems: 'center',
    justifyContent: 'center',
  },
  endCallLabel: {
    fontSize: 11,
    fontWeight: '600',
    color: Colors.white,
    marginTop: 2,
  },
});
