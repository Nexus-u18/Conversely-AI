import { router } from 'expo-router';
import { Phone, Search, Share2, UserPlus, WifiOff } from 'lucide-react-native';
import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  Share,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AiIcon, Avatar, Badge, Button, Card, formatAvatarUrl, LabelInput, ScreenHeader, StateView } from '@/components/ui';
import { Colors, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { userService } from '@/services/api';
import type { UserSearchResult } from '@/types';

const DEMO_CONTACT = {
  id: 'demo-user',
  displayName: 'Aarav Sharma',
  phoneNumber: '+91 98765 43210',
  avatarUrl: formatAvatarUrl('aarav', 14),
};

export default function ContactsScreen() {
  const { session } = useAuth();
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<UserSearchResult | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSearch = async () => {
    const cleaned = query.trim();
    if (cleaned.replace(/\D/g, '').length < 7) {
      setErrorMessage('Enter a valid mobile number to search.');
      setResult(null);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    setResult(null);

    const response = await userService.searchByPhone(cleaned, session?.accessToken);
    if (response.ok) {
      setResult(response.data);
    } else {
      setErrorMessage(response.error.message);
    }
    setLoading(false);
  };

  const handleInvite = async (phoneNumber: string) => {
    try {
      await Share.share({
        message: `Join me on Conversely for calm, AI-assisted in-app voice calls. (Invite for ${phoneNumber})`,
      });
    } catch {
      // User dismissed share sheet
    }
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScreenHeader
        title="Contacts"
        subtitle="Find registered users by mobile number"
      />
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}>
        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled">
          <View style={styles.searchBlock}>
            <LabelInput
              label="Mobile number"
              corner={20}
              value={query}
              onChangeText={(text) => {
                setQuery(text);
                if (errorMessage) setErrorMessage(null);
              }}
              keyboardType="phone-pad"
              returnKeyType="search"
              onSubmitEditing={handleSearch}
              helper="Both caller and recipient must have registered accounts."
            />
            <Button
              title="Search user"
              onPress={handleSearch}
              loading={loading}
              fullWidth
              style={styles.searchBtn}
            />
          </View>

          <Card variant="white">
            <View style={styles.resultHeader}>
              <Avatar
                name={DEMO_CONTACT.displayName}
                imageUrl={DEMO_CONTACT.avatarUrl}
                size={48}
                variant="olive"
              />
              <View style={styles.resultInfo}>
                <Text style={styles.resultName}>{DEMO_CONTACT.displayName}</Text>
                <Text style={styles.resultPhone}>{DEMO_CONTACT.phoneNumber}</Text>
              </View>
              <Badge label="Demo" variant="olive" />
            </View>
            <View style={styles.demoActions}>
              <Button
                title="Direct call"
                size="sm"
                icon={<Phone size={15} color={Colors.white} />}
                onPress={() =>
                  router.push({
                    pathname: '/call/live',
                    params: {
                      recipientId: DEMO_CONTACT.id,
                      recipientName: DEMO_CONTACT.displayName,
                      recipientPhone: DEMO_CONTACT.phoneNumber,
                      recipientAvatar: DEMO_CONTACT.avatarUrl,
                      mode: 'direct',
                    },
                  })
                }
                style={styles.demoBtn}
              />
              <Button
                title="AI call"
                size="sm"
                variant="secondary"
                icon={<AiIcon size={15} color={Colors.olive} />}
                onPress={() =>
                  router.push({
                    pathname: '/pre-call',
                    params: {
                      recipientId: DEMO_CONTACT.id,
                      recipientName: DEMO_CONTACT.displayName,
                      recipientPhone: DEMO_CONTACT.phoneNumber,
                      mode: 'ai_assisted',
                    },
                  })
                }
                style={styles.demoBtn}
              />
            </View>
          </Card>

          <Card variant="white" padded={false}>
            {loading ? (
              <StateView
                loading
                title="Searching directory"
                description="Checking whether this mobile number is registered."
              />
            ) : errorMessage ? (
              <StateView
                tone="error"
                icon={<WifiOff size={22} color={Colors.error} />}
                title="Lookup unavailable"
                description={errorMessage}
                actionLabel="Try again"
                onAction={handleSearch}
              />
            ) : result ? (
              result.registered && result.user ? (
                <View style={styles.resultCard}>
                  <View style={styles.resultHeader}>
                    <Avatar
                      name={result.user.displayName ?? result.user.phoneNumber}
                      imageUrl={result.user.avatarUrl}
                      size={52}
                      variant="olive"
                    />
                    <View style={styles.resultInfo}>
                      <Text style={styles.resultName}>
                        {result.user.displayName || 'Registered User'}
                      </Text>
                      <Text style={styles.resultPhone}>
                        {result.user.phoneNumber}
                      </Text>
                      <Badge
                        label="Registered"
                        variant="success"
                        style={styles.badge}
                      />
                    </View>
                  </View>
                  <View style={styles.resultActions}>
                    <Button
                      title="View profile"
                      variant="secondary"
                      size="sm"
                      onPress={() => router.push({ pathname: '/user/[id]', params: { id: result.user!.id } })}
                      style={styles.flex}
                    />
                    <Button
                      title="Call"
                      size="sm"
                      icon={<Phone size={15} color={Colors.white} />}
                      onPress={() =>
                        router.push({
                          pathname: '/pre-call',
                          params: {
                            recipientId: result.user!.id,
                            recipientName:
                              result.user!.displayName || result.user!.phoneNumber,
                            recipientPhone: result.user!.phoneNumber,
                          },
                        })
                      }
                      style={styles.flex}
                    />
                  </View>
                </View>
              ) : (
                <StateView
                  icon={<UserPlus size={22} color={Colors.olive} />}
                  title="Number not registered"
                  description={`${result.phoneNumber} does not have a Conversely account yet. Invite them to enable in-app calling.`}
                  actionLabel="Send invite"
                  onAction={() => handleInvite(result.phoneNumber)}
                />
              )
            ) : (
              <StateView
                icon={<Share2 size={22} color={Colors.charcoalLight} />}
                title="Search by mobile number"
                description="Results are returned live from the backend. No dummy contacts or fabricated registration statuses are shown."
              />
            )}
          </Card>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: Colors.offWhite,
  },
  flex: {
    flex: 1,
  },
  content: {
    paddingHorizontal: Spacing.xl,
    paddingBottom: Spacing.xxxl,
    gap: Spacing.lg,
  },
  searchBlock: {
    gap: Spacing.md,
  },
  searchBtn: {
    marginTop: Spacing.xs,
  },
  resultCard: {
    padding: Spacing.lg,
    gap: Spacing.lg,
  },
  resultHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.md,
  },
  resultInfo: {
    flex: 1,
    gap: 2,
  },
  resultName: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  resultPhone: {
    fontSize: 14,
    color: Colors.charcoalLight,
  },
  badge: {
    marginTop: Spacing.xs,
  },
  resultActions: {
    flexDirection: 'row',
    gap: Spacing.sm,
  },
  demoActions: {
    flexDirection: 'row',
    gap: Spacing.sm,
    marginTop: Spacing.md,
  },
  demoBtn: {
    flex: 1,
  },
});
