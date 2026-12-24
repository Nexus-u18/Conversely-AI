import { useFocusEffect, router } from 'expo-router';
import {
  ArrowUpRight,
  Search,
  Phone,
  WifiOff,
} from 'lucide-react-native';
import React, { useCallback, useState } from 'react';
import {
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import {
  AiIcon,
  Avatar,
  Badge,
  Card,
  COUNTRY_CODES,
  CountryCodePicker,
  LabelInput,
  StateView,
  type CountryCodeOption,
} from '@/components/ui';
import { Colors, Radius, Spacing, Typography } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { callService, isBackendConfigured } from '@/services/api';
import type { CallRecord } from '@/types';

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return 'Good morning';
  if (hour < 17) return 'Good afternoon';
  return 'Good evening';
}

export default function HomeScreen() {
  const { user, session, isAuthenticated } = useAuth();
  const [country, setCountry] = useState<CountryCodeOption>(COUNTRY_CODES[0]);
  const [quickSearch, setQuickSearch] = useState('');
  const openSearch = () => {
    const value = quickSearch.trim();
    const phone = value && !value.startsWith('+') ? country.code + value : value;
    router.push({ pathname: '/search', params: { phone } });
  };
  const [recentCalls, setRecentCalls] = useState<CallRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const backendReady = isBackendConfigured();

  const loadRecentCalls = useCallback(async () => {
    if (!backendReady || !session?.accessToken) {
      setRecentCalls([]);
      setErrorMessage(null);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    const result = await callService.getHistory(session.accessToken);
    if (result.ok) {
      setRecentCalls(result.data.slice(0, 4));
    } else {
      setErrorMessage(result.error.message);
    }
    setLoading(false);
  }, [backendReady, session]);

  useFocusEffect(useCallback(() => {
    void loadRecentCalls();
  }, [loadRecentCalls]));

  const greetingName = user?.displayName?.trim().split(/\s+/)[0] || null;

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        showsVerticalScrollIndicator={false}
        refreshControl={
          <RefreshControl
            refreshing={loading}
            onRefresh={loadRecentCalls}
            tintColor={Colors.olive}
          />
        }>
        <View style={styles.headerRow}>
          <View>
            <Text style={styles.greeting}>
              {greetingName ? `${getGreeting()}, ${greetingName}` : getGreeting()}
            </Text>
            <Text style={styles.subtitle}>
              {isAuthenticated
                ? 'Ready for an in-app call'
                : 'Sign in to sync your calls and contacts'}
            </Text>
          </View>
          <Pressable
            onPress={() => router.push(isAuthenticated ? '/(tabs)/profile' : '/(auth)/welcome')}
            accessibilityRole="button">
            <Avatar
              name={user?.displayName ?? user?.phoneNumber}
              imageUrl={user?.avatarUrl}
              size={44}
              variant={isAuthenticated ? 'olive' : 'stone'}
            />
          </Pressable>
        </View>

        <View style={styles.searchWrap}>
          <CountryCodePicker value={country} onChange={setCountry} />
          <View style={styles.searchInputWrap}>
            <LabelInput
              label="Mobile number"
              corner={20}
              value={quickSearch}
              onChangeText={setQuickSearch}
              keyboardType="phone-pad"
              returnKeyType="search"
              onSubmitEditing={openSearch}
            />
          </View>
          <Pressable onPress={openSearch} accessibilityRole="button" accessibilityLabel="Find registered user" hitSlop={10} style={{ alignSelf: 'center' }}>
            <Search size={24} color={Colors.olive} />
          </Pressable>
        </View>

        <Pressable
          onPress={() => router.push('/ai-assistant')}
          style={({ pressed }) => [pressed && styles.pressed]}>
          <Card variant="olive" style={styles.aiCard}>
            <View style={styles.aiTopRow}>
              <View style={styles.aiIconBadge}>
                <AiIcon size={18} color={Colors.olive} />
              </View>
              <View style={styles.aiArrow}>
                <ArrowUpRight size={18} color={Colors.white} />
              </View>
            </View>
            <Text style={styles.aiTitle}>AI Voice Assistant</Text>
            <Text style={styles.aiDescription}>
              Brief your assistant to place an in-app call on your behalf. Every
              call begins with a clear AI disclosure.
            </Text>
          </Card>
        </Pressable>

        {!isAuthenticated ? (
          <Card variant="stone" style={styles.signInBanner}>
            <View style={styles.signInText}>
              <Text style={styles.signInTitle}>Connect your account</Text>
              <Text style={styles.signInDesc}>
                Verify your mobile number to search users and place calls.
              </Text>
            </View>
            <Pressable
              onPress={() => router.push('/(auth)/phone')}
              style={({ pressed }) => [styles.signInBtn, pressed && styles.pressed]}>
              <Text style={styles.signInBtnText}>Sign in</Text>
            </Pressable>
          </Card>
        ) : null}

        <View style={styles.sectionHeader}>
          <Text style={styles.sectionTitle}>Recent calls</Text>
          <Pressable onPress={() => router.push('/(tabs)/calls')}>
            <Text style={styles.seeAll}>See all</Text>
          </Pressable>
        </View>

        <Card variant="white" padded={false}>
          {loading ? (
            <StateView
              loading
              title="Loading recent calls"
              description="Fetching your latest call activity."
            />
          ) : errorMessage ? (
            <StateView
              tone="error"
              icon={<WifiOff size={22} color={Colors.error} />}
              title="Couldn't load calls"
              description={errorMessage}
              actionLabel="Retry"
              onAction={loadRecentCalls}
            />
          ) : !backendReady ? (
            <StateView
              icon={<Phone size={22} color={Colors.charcoalLight} />}
              title="No call history yet"
              description="Connect your backend API to retrieve real-time call records. No placeholder history is shown."
            />
          ) : recentCalls.length === 0 ? (
            <StateView
              icon={<Phone size={22} color={Colors.charcoalLight} />}
              title="No recent calls"
              description="Search for a registered user by mobile number to start your first in-app call."
              actionLabel="Find users"
              onAction={() => router.push('/search')}
            />
          ) : (
            recentCalls.map((call, index) => {
              const peer =
                call.direction === 'outgoing' ? call.recipient : call.caller;
              const name = peer.displayName || peer.phoneNumber;
              return (
                <Pressable
                  key={call.id}
                  onPress={() => router.push({ pathname: '/user/[id]', params: { id: peer.id } })}
                  style={[
                    styles.callRow,
                    index < recentCalls.length - 1 && styles.callRowBorder,
                  ]}>
                  <Avatar name={name} imageUrl={peer.avatarUrl} size={42} />
                  <View style={styles.callInfo}>
                    <Text style={styles.callName} numberOfLines={1}>
                      {name}
                    </Text>
                    <Text style={styles.callMeta}>
                      {call.direction === 'outgoing' ? 'Outgoing' : 'Incoming'} ·{' '}
                      {call.status}
                    </Text>
                  </View>
                  {call.mode === 'ai_assisted' ? (
                    <Badge label="AI" variant="olive" />
                  ) : null}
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
  content: {
    paddingHorizontal: Spacing.xl,
    paddingTop: Spacing.lg,
    paddingBottom: Spacing.xxxl,
    gap: Spacing.lg,
  },
  headerRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.md,
  },
  greeting: {
    ...Typography.title,
  },
  subtitle: {
    ...Typography.caption,
    marginTop: 2,
  },
  searchWrap: {
    width: '100%',
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: Spacing.sm,
  },
  searchInputWrap: {
    flex: 1,
  },
  aiCard: {
    padding: Spacing.xl,
  },
  aiTopRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginBottom: Spacing.lg,
  },
  aiIconBadge: {
    width: 38,
    height: 38,
    borderRadius: Radius.full,
    backgroundColor: Colors.offWhite,
    alignItems: 'center',
    justifyContent: 'center',
  },
  aiArrow: {
    width: 34,
    height: 34,
    borderRadius: Radius.full,
    backgroundColor: 'rgba(255,255,255,0.16)',
    alignItems: 'center',
    justifyContent: 'center',
  },
  aiTitle: {
    fontSize: 20,
    fontWeight: '600',
    color: Colors.white,
    marginBottom: Spacing.xs,
    letterSpacing: -0.3,
  },
  aiDescription: {
    fontSize: 14,
    lineHeight: 20,
    color: Colors.stone,
  },
  signInBanner: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.md,
  },
  signInText: {
    flex: 1,
  },
  signInTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  signInDesc: {
    fontSize: 13,
    color: Colors.charcoalLight,
    marginTop: 2,
  },
  signInBtn: {
    backgroundColor: Colors.charcoal,
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.sm,
    borderRadius: Radius.full,
  },
  signInBtnText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.white,
  },
  sectionHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    marginTop: Spacing.xs,
  },
  sectionTitle: {
    ...Typography.heading,
  },
  seeAll: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.olive,
  },
  callRow: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
    gap: Spacing.md,
  },
  callRowBorder: {
    borderBottomWidth: 1,
    borderBottomColor: Colors.stone,
  },
  callInfo: {
    flex: 1,
  },
  callName: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  callMeta: {
    fontSize: 13,
    color: Colors.charcoalLight,
    marginTop: 2,
    textTransform: 'capitalize',
  },
  pressed: {
    opacity: 0.85,
  },
});
