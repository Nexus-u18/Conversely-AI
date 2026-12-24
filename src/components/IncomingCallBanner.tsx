import { router, usePathname } from 'expo-router';
import { Phone, PhoneOff } from 'lucide-react-native';
import React, { useEffect, useState } from 'react';
import { AppState, Pressable, StyleSheet, Text, View } from 'react-native';

import { AiIcon, Avatar } from '@/components/ui';
import { Colors, Radius, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { callService, isBackendConfigured } from '@/services/api';
import type { CallRecord } from '@/types';

/**
 * Foreground-only incoming call banner.
 * Polls `/calls/incoming` softly every 5s only while the app is active.
 * Background / killed-app incoming call notifications require native push
 * (FCM / APNs / CallKit) and are NOT claimed here.
 */
export function IncomingCallBanner() {
  const { isAuthenticated, session } = useAuth();
  const pathname = usePathname();
  const [incoming, setIncoming] = useState<CallRecord | null>(null);
  const [appActive, setAppActive] = useState(AppState.currentState === 'active');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      setAppActive(state === 'active');
    });
    return () => sub.remove();
  }, []);

  useEffect(() => {
    if (!isAuthenticated || !session?.accessToken || !isBackendConfigured() || !appActive) {
      return;
    }
    if (pathname === '/call/live') {
      return;
    }

    let cancelled = false;
    const poll = async () => {
      const res = await callService.getIncoming(session.accessToken);
      if (cancelled) return;
      if (res.ok && res.data.length > 0) {
        setIncoming(res.data[0]);
      } else if (res.ok) {
        setIncoming(null);
      }
    };

    poll();
    const id = setInterval(poll, 5000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, [appActive, isAuthenticated, pathname, session?.accessToken]);

  if (!isAuthenticated || !incoming || incoming.recipient.id !== session?.user.id || pathname === '/call/live') return null;

  const callerName = incoming.caller.displayName || incoming.caller.phoneNumber;

  const handleReject = async () => {
    if (busy) return;
    setBusy(true);
    await callService.rejectCall(incoming.id, session?.accessToken);
    setIncoming(null);
    setBusy(false);
  };

  const handleAccept = () => {
    if (busy) return;
    const call = incoming;
    setIncoming(null);
    router.push({
      pathname: '/call/live',
      params: {
        callId: call.id,
        role: 'recipient',
        recipientId: call.caller.id,
        recipientName: callerName,
        recipientPhone: call.caller.phoneNumber,
        mode: call.mode,
      },
    });
  };

  return (
    <View style={styles.wrap}>
      <View style={styles.card}>
        <Avatar name={callerName} size={42} variant="olive" />
        <View style={styles.info}>
          <Text style={styles.name} numberOfLines={1}>
            {callerName}
          </Text>
          <View style={styles.subRow}>
            {incoming.mode === 'ai_assisted' ? (
              <AiIcon size={12} color={Colors.olive} />
            ) : null}
            <Text style={styles.sub}>
              {incoming.mode === 'ai_assisted'
                ? 'Incoming AI-assisted call'
                : 'Incoming voice call'}
            </Text>
          </View>
        </View>
        <Pressable
          onPress={handleReject}
          disabled={busy}
          accessibilityLabel="Reject call"
          style={[styles.btn, styles.reject]}>
          <PhoneOff size={18} color={Colors.offWhite} />
        </Pressable>
        <Pressable
          onPress={handleAccept}
          disabled={busy}
          accessibilityLabel="Accept call"
          style={[styles.btn, styles.accept]}>
          <Phone size={18} color={Colors.offWhite} />
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: {
    position: 'absolute',
    top: 48,
    left: Spacing.md,
    right: Spacing.md,
    zIndex: 999,
  },
  card: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
    backgroundColor: Colors.white,
    borderRadius: Radius.lg,
    padding: 12,
    borderWidth: 1,
    borderColor: Colors.stone,
    shadowColor: '#000',
    shadowOpacity: 0.14,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 6 },
    elevation: 6,
  },
  info: { flex: 1 },
  name: { fontSize: 15, fontWeight: '700', color: Colors.charcoal },
  subRow: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: 2 },
  sub: { fontSize: 12, color: Colors.charcoalLight },
  btn: {
    width: 40,
    height: 40,
    borderRadius: 20,
    alignItems: 'center',
    justifyContent: 'center',
  },
  reject: { backgroundColor: '#B3433B' },
  accept: { backgroundColor: Colors.olive },
});
