import { router, useLocalSearchParams } from 'expo-router';
import { Phone, User, WifiOff } from 'lucide-react-native';
import React, { useCallback, useEffect, useState } from 'react';
import { ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import {
  AiIcon,
  Avatar,
  Badge,
  Button,
  Card,
  ScreenHeader,
  StateView,
} from '@/components/ui';
import { Colors, Spacing, Typography } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { userService } from '@/services/api';
import type { UserProfile } from '@/types';

export default function UserProfileScreen() {
  const { id } = useLocalSearchParams<{ id: string }>();
  const { session } = useAuth();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const loadProfile = useCallback(async () => {
    if (!id) {
      setErrorMessage('Missing user identifier.');
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorMessage(null);
    const result = await userService.getById(id, session?.accessToken);
    if (result.ok) {
      setProfile(result.data);
    } else {
      setErrorMessage(result.error.message);
    }
    setLoading(false);
  }, [id, session?.accessToken]);

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  const openPreCall = (mode: 'direct' | 'ai_assisted') => {
    if (!profile) return;
    router.push({
      pathname: '/pre-call',
      params: {
        recipientId: profile.id,
        recipientName: profile.displayName || profile.phoneNumber,
        recipientPhone: profile.phoneNumber,
        mode,
      },
    });
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader title="Profile" showBack />
      <ScrollView contentContainerStyle={styles.content}>
        {loading ? (
          <Card variant="white">
            <StateView
              loading
              title="Loading profile"
              description="Fetching user information from the backend."
            />
          </Card>
        ) : errorMessage ? (
          <Card variant="white">
            <StateView
              tone="error"
              icon={<WifiOff size={22} color={Colors.error} />}
              title="Profile unavailable"
              description={errorMessage}
              actionLabel="Retry"
              onAction={loadProfile}
            />
          </Card>
        ) : !profile ? (
          <Card variant="white">
            <StateView
              icon={<User size={22} color={Colors.charcoalLight} />}
              title="User not found"
              description="This profile could not be loaded."
            />
          </Card>
        ) : (
          <>
            <Card variant="white" style={styles.heroCard}>
              <Avatar
                name={profile.displayName ?? profile.phoneNumber}
                imageUrl={profile.avatarUrl}
                size={88}
                variant="olive"
              />
              <Text style={styles.name}>
                {profile.displayName || 'Registered User'}
              </Text>
              <Text style={styles.phone}>{profile.phoneNumber}</Text>
              <Badge label="Registered account" variant="success" />
              {profile.bio ? <Text style={styles.bio}>{profile.bio}</Text> : null}
            </Card>

            <View style={styles.actions}>
              <Button
                title="Call directly"
                onPress={() => openPreCall('direct')}
                size="lg"
                icon={<Phone size={18} color={Colors.white} />}
                fullWidth
              />
              <Button
                title="Call with AI assistant"
                onPress={() => openPreCall('ai_assisted')}
                variant="secondary"
                size="lg"
                icon={<AiIcon size={18} color={Colors.olive} />}
                fullWidth
              />
            </View>

            <Card variant="stone">
              <Text style={styles.noteTitle}>AI transparency guarantee</Text>
              <Text style={styles.noteText}>
                If you choose an AI-assisted call, the assistant will clearly
                state that it is an AI calling on your behalf at the very
                beginning of the conversation.
              </Text>
            </Card>
          </>
        )}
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
    paddingBottom: Spacing.xxxl,
    gap: Spacing.lg,
  },
  heroCard: {
    alignItems: 'center',
    paddingVertical: Spacing.xxl,
    gap: Spacing.sm,
  },
  name: {
    ...Typography.title,
    marginTop: Spacing.sm,
    textAlign: 'center',
  },
  phone: {
    fontSize: 15,
    color: Colors.charcoalLight,
  },
  bio: {
    fontSize: 14,
    lineHeight: 20,
    color: Colors.charcoalLight,
    textAlign: 'center',
    marginTop: Spacing.sm,
    paddingHorizontal: Spacing.lg,
  },
  actions: {
    gap: Spacing.sm,
  },
  noteTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.charcoal,
    marginBottom: 4,
  },
  noteText: {
    fontSize: 13,
    lineHeight: 19,
    color: Colors.charcoalLight,
  },
});
