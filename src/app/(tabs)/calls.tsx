import { useFocusEffect, router } from 'expo-router';
import { Phone, PhoneIncoming, PhoneMissed, PhoneOutgoing, WifiOff } from 'lucide-react-native';
import React, { useCallback, useMemo, useState } from 'react';
import {
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AiIcon, Avatar, Badge, Card, ScreenHeader, StateView } from '@/components/ui';
import { Colors, Radius, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { callService, isBackendConfigured } from '@/services/api';
import type { CallRecord } from '@/types';

type FilterKey = 'all' | 'missed' | 'ai';

function formatDuration(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return '—';
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}:${secs.toString().padStart(2, '0')}`;
}

export default function CallsScreen() {
  const { session, isAuthenticated } = useAuth();
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [filter, setFilter] = useState<FilterKey>('all');
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const backendReady = isBackendConfigured();

  const loadCalls = useCallback(async () => {
    if (!backendReady || !session?.accessToken) {
      setCalls([]);
      setErrorMessage(null);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    const result = await callService.getHistory(session.accessToken);
    if (result.ok) {
      setCalls(result.data);
    } else {
      setErrorMessage(result.error.message);
    }
    setLoading(false);
  }, [backendReady, session]);

  useFocusEffect(useCallback(() => {
    void loadCalls();
  }, [loadCalls]));

  const filtered = useMemo(() => {
    if (filter === 'missed') return calls.filter((c) => c.status === 'missed');
    if (filter === 'ai') return calls.filter((c) => c.mode === 'ai_assisted');
    return calls;
  }, [calls, filter]);

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScreenHeader title="Calls" subtitle="In-app call history" />

      <View style={styles.filterRow}>
        {(
          [
            { key: 'all', label: 'All' },
            { key: 'missed', label: 'Missed' },
            { key: 'ai', label: 'AI-assisted' },
          ] as const
        ).map((item) => {
          const active = filter === item.key;
          return (
            <Pressable
              key={item.key}
              onPress={() => setFilter(item.key)}
              style={[styles.chip, active && styles.chipActive]}>
              <Text style={[styles.chipText, active && styles.chipTextActive]}>
                {item.label}
              </Text>
            </Pressable>
          );
        })}
      </View>

      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl
            refreshing={loading}
            onRefresh={loadCalls}
            tintColor={Colors.olive}
          />
        }>
        <Card variant="white" padded={false}>
          {loading ? (
            <StateView
              loading
              title="Loading call history"
              description="Retrieving records from the backend."
            />
          ) : errorMessage ? (
            <StateView
              tone="error"
              icon={<WifiOff size={22} color={Colors.error} />}
              title="Unable to load history"
              description={errorMessage}
              actionLabel="Retry"
              onAction={loadCalls}
            />
          ) : !backendReady ? (
            <StateView
              icon={<Phone size={22} color={Colors.charcoalLight} />}
              title="No call records"
              description="Connect your backend API to display real call history. Call records are never fabricated."
            />
          ) : !isAuthenticated ? (
            <StateView
              icon={<Phone size={22} color={Colors.charcoalLight} />}
              title="Sign in to view calls"
              description="Your personal call history is available once you verify your mobile number."
              actionLabel="Sign in"
              onAction={() => router.push('/(auth)/phone')}
            />
          ) : filtered.length === 0 ? (
            <StateView
              icon={<Phone size={22} color={Colors.charcoalLight} />}
              title="No matching calls"
              description={
                filter === 'all'
                  ? 'You have not placed or received any in-app calls yet.'
                  : 'No calls match this filter right now.'
              }
              actionLabel="Search users"
              onAction={() => router.push('/search')}
            />
          ) : (
            filtered.map((call, index) => {
              const peer =
                call.direction === 'outgoing' ? call.recipient : call.caller;
              const name = peer.displayName || peer.phoneNumber;
              const StatusIcon =
                call.status === 'missed'
                  ? PhoneMissed
                  : call.direction === 'outgoing'
                    ? PhoneOutgoing
                    : PhoneIncoming;

              return (
                <Pressable
                  key={call.id}
                  onPress={() => router.push({ pathname: '/user/[id]', params: { id: peer.id } })}
                  style={[
                    styles.row,
                    index < filtered.length - 1 && styles.rowBorder,
                  ]}>
                  <Avatar name={name} imageUrl={peer.avatarUrl} size={44} />
                  <View style={styles.rowBody}>
                    <View style={styles.nameRow}>
                      <Text style={styles.name} numberOfLines={1}>
                        {name}
                      </Text>
                      {call.mode === 'ai_assisted' ? (
                        <Badge
                          label="AI"
                          variant="olive"
                          icon={<AiIcon size={11} color={Colors.olive} />}
                        />
                      ) : null}
                    </View>
                    <View style={styles.metaRow}>
                      <StatusIcon
                        size={13}
                        color={
                          call.status === 'missed'
                            ? Colors.error
                            : Colors.charcoalLight
                        }
                      />
                      <Text style={styles.meta}>
                        {new Date(call.startedAt).toLocaleDateString()} ·{' '}
                        {formatDuration(call.durationSeconds)} · {call.status}
                      </Text>
                    </View>
                  </View>
                </Pressable>
              );
            })
          )}
        </Card>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: Colors.offWhite,
  },
  filterRow: {
    flexDirection: 'row',
    gap: Spacing.sm,
    paddingHorizontal: Spacing.xl,
    paddingBottom: Spacing.md,
  },
  chip: {
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.full,
    backgroundColor: Colors.stone,
  },
  chipActive: {
    backgroundColor: Colors.olive,
  },
  chipText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  chipTextActive: {
    color: Colors.white,
  },
  content: {
    paddingHorizontal: Spacing.xl,
    paddingBottom: Spacing.xxxl,
  },
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: Spacing.lg,
    gap: Spacing.md,
  },
  rowBorder: {
    borderBottomWidth: 1,
    borderBottomColor: Colors.stone,
  },
  rowBody: {
    flex: 1,
    gap: 4,
  },
  nameRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.sm,
  },
  name: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
    flex: 1,
  },
  metaRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
  },
  meta: {
    fontSize: 13,
    color: Colors.charcoalLight,
    textTransform: 'capitalize',
  },
});
