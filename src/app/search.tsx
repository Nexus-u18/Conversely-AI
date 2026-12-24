import { router, useLocalSearchParams } from 'expo-router';
import { Phone, Search, UserPlus, WifiOff } from 'lucide-react-native';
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

import {
  AiIcon,
  Avatar,
  Badge,
  Button,
  Card,
  LabelInput,
  ScreenHeader,
  StateView,
} from '@/components/ui';
import { Colors, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { userService } from '@/services/api';
import type { UserSearchResult } from '@/types';

export default function SearchUsersScreen() {
  const { session } = useAuth();
  const params = useLocalSearchParams<{ phone?: string }>();
  const [phone, setPhone] = useState(params.phone ?? '');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<UserSearchResult | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const handleSearch = async () => {
    const cleaned = phone.trim();
    if (cleaned.replace(/\D/g, '').length < 7) {
      setErrorMessage('Enter a valid mobile number including country code.');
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

  const handleInvite = async (targetPhone: string) => {
    try {
      await Share.share({
        message: `Join me on Conversely for in-app voice calls and transparent AI assistance. (Invite for ${targetPhone})`,
      });
    } catch {
      // Dismissed
    }
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader title="Search users" showBack />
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
              value={phone}
              onChangeText={(text) => {
                setPhone(text);
                if (errorMessage) setErrorMessage(null);
              }}
              keyboardType="phone-pad"
              autoFocus
              returnKeyType="search"
              onSubmitEditing={handleSearch}
              helper="Mobile numbers locate registered accounts for app-to-app calls."
            />
            <Button
              title="Search"
              onPress={handleSearch}
              loading={loading}
              fullWidth
            />
          </View>

          <Card variant="white" padded={false}>
            {loading ? (
              <StateView
                loading
                title="Searching"
                description="Looking up this number in the registered user directory."
              />
            ) : errorMessage ? (
              <StateView
                tone="error"
                icon={<WifiOff size={22} color={Colors.error} />}
                title="Search unavailable"
                description={errorMessage}
                actionLabel="Retry"
                onAction={handleSearch}
              />
            ) : result ? (
              result.registered && result.user ? (
                <View style={styles.profileBlock}>
                  <View style={styles.profileRow}>
                    <Avatar
                      name={result.user.displayName ?? result.user.phoneNumber}
                      imageUrl={result.user.avatarUrl}
                      size={56}
                      variant="olive"
                    />
                    <View style={styles.profileMeta}>
                      <Text style={styles.name}>
                        {result.user.displayName || 'Registered User'}
                      </Text>
                      <Text style={styles.phone}>{result.user.phoneNumber}</Text>
                      <Badge label="Registered" variant="success" />
                    </View>
                  </View>

                  <View style={styles.actions}>
                    <Button
                      title="Call directly"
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
                            mode: 'direct',
                          },
                        })
                      }
                      style={styles.flex}
                    />
                    <Button
                      title="AI call"
                      variant="secondary"
                      size="sm"
                      icon={<AiIcon size={15} color={Colors.olive} />}
                      onPress={() =>
                        router.push({
                          pathname: '/pre-call',
                          params: {
                            recipientId: result.user!.id,
                            recipientName:
                              result.user!.displayName || result.user!.phoneNumber,
                            recipientPhone: result.user!.phoneNumber,
                            mode: 'ai_assisted',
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
                  title="Not registered on Conversely"
                  description={`${result.phoneNumber} is not associated with a registered account.`}
                  actionLabel="Invite to Conversely"
                  onAction={() => handleInvite(result.phoneNumber)}
                />
              )
            ) : (
              <StateView
                icon={<Search size={22} color={Colors.charcoalLight} />}
                title="Find someone to call"
                description="Enter a registered user's mobile number to view their profile and start a call."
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
  profileBlock: {
    padding: Spacing.lg,
    gap: Spacing.lg,
  },
  profileRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.md,
  },
  profileMeta: {
    flex: 1,
    gap: 4,
  },
  name: {
    fontSize: 17,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  phone: {
    fontSize: 14,
    color: Colors.charcoalLight,
  },
  actions: {
    flexDirection: 'row',
    gap: Spacing.sm,
  },
});
