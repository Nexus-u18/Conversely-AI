import { router } from 'expo-router';
import React, { useCallback, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import {
  AvatarPicker,
  Button,
  formatAvatarUrl,
  LabelInput,
  ScreenHeader,
} from '@/components/ui';
import { Colors, Spacing, Typography } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { playSound } from '@/utils/sounds';
import { userService } from '@/services/api';

export default function SetupProfileScreen() {
  const { user, session, updateUser } = useAuth();
  const [displayName, setDisplayName] = useState(user?.displayName ?? '');
  const [bio, setBio] = useState(user?.bio ?? '');
  const [avatarUrl, setAvatarUrl] = useState(
    user?.avatarUrl ?? formatAvatarUrl(user?.displayName || 'conversely', 0),
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleAvatarChange = useCallback((picked: { avatarUrl: string }) => {
    setAvatarUrl(picked.avatarUrl);
  }, []);

  const handleComplete = async () => {
    const trimmedName = displayName.trim();
    if (trimmedName.length < 2) {
      setError('Please enter your name so others can recognize you.');
      return;
    }

    setSaving(true);
    setError(null);

    updateUser({
      displayName: trimmedName,
      bio: bio.trim() || undefined,
      avatarUrl,
    });

    playSound('success');
    setSaving(false);
    router.replace('/' as any);
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader title="Set up profile" showBack />
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}>
        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled">
          <View style={styles.headerBlock}>
            <Text style={styles.subtitle}>
              Pick an avatar and add your name so registered contacts know who is calling.
            </Text>
          </View>

          <AvatarPicker onChange={handleAvatarChange} />

          <View style={styles.formBlock}>
            <LabelInput
              label="Full name"
              corner={20}
              value={displayName}
              onChangeText={(text) => {
                setDisplayName(text);
                if (error) setError(null);
              }}
              autoCapitalize="words"
              error={error}
            />
            <LabelInput
              label="Bio (optional)"
              corner={20}
              value={bio}
              onChangeText={setBio}
            />
          </View>

          <View style={styles.footer}>
            <Button
              title="Continue to Conversely"
              onPress={handleComplete}
              loading={saving}
              size="lg"
              fullWidth
            />
            <Button
              title="Skip for now"
              onPress={() => router.replace('/' as any)}
              variant="ghost"
              size="sm"
              fullWidth
            />
          </View>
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
    flexGrow: 1,
    paddingHorizontal: Spacing.xl,
    paddingTop: Spacing.sm,
    paddingBottom: Spacing.xxl,
    gap: Spacing.lg,
  },
  headerBlock: {
    alignItems: 'center',
  },
  title: {
    ...Typography.title,
    textAlign: 'center',
    marginBottom: Spacing.xs,
  },
  subtitle: {
    ...Typography.body,
    color: Colors.charcoalLight,
    textAlign: 'center',
  },
  formBlock: {
    gap: Spacing.lg,
  },
  footer: {
    marginTop: 'auto',
    gap: Spacing.sm,
  },
});
