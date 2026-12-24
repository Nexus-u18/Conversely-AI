import { useLocalSearchParams } from 'expo-router';
import { Check, Info } from 'lucide-react-native';
import React, { useState } from 'react';
import { ScrollView, StyleSheet, Switch, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Button, Card, LabelInput, ScreenHeader } from '@/components/ui';
import { Colors, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { isBackendConfigured, settingsService, userService } from '@/services/api';

export default function SettingsDetailScreen() {
  const { section } = useLocalSearchParams<{ section: string }>();
  const { user, session } = useAuth();
  const backendReady = isBackendConfigured();

  const [displayName, setDisplayName] = useState(user?.displayName ?? '');
  const [bio, setBio] = useState(user?.bio ?? '');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  const [privacy, setPrivacy] = useState({
    discoverableByPhone: true,
    allowAiCalls: true,
    saveCallTranscripts: true,
  });

  const [notifications, setNotifications] = useState({
    incomingCalls: true,
    missedCalls: true,
    aiSummaries: true,
    productUpdates: false,
  });

  const title =
    section === 'privacy'
      ? 'Privacy settings'
      : section === 'notifications'
        ? 'Notifications'
        : 'Account settings';

  const handleSave = async () => {
    setSaving(true);
    setFeedback(null);

    if (section === 'privacy') {
      const res = await settingsService.updatePrivacy(privacy, session?.accessToken);
      setFeedback(res.ok ? 'Privacy settings saved.' : res.error.message);
    } else if (section === 'notifications') {
      const res = await settingsService.updateNotifications(
        notifications,
        session?.accessToken,
      );
      setFeedback(
        res.ok ? 'Notification preferences saved.' : res.error.message,
      );
    } else {
      const res = await userService.updateProfile(
        { displayName: displayName.trim(), bio: bio.trim() },
        session?.accessToken,
      );
      setFeedback(res.ok ? 'Profile updated.' : res.error.message);
    }
    setSaving(false);
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader title={title} showBack />
      <ScrollView contentContainerStyle={styles.content}>
        {!backendReady ? (
          <Card variant="stone" style={styles.banner}>
            <Info size={16} color={Colors.olive} />
            <Text style={styles.bannerText}>
              Backend not configured yet. Changes cannot be persisted until
              EXPO_PUBLIC_API_URL is connected.
            </Text>
          </Card>
        ) : null}

        {section === 'privacy' ? (
          <Card variant="white" padded={false}>
            <ToggleRow
              title="Discoverable by mobile number"
              description="Allow registered users to find you when searching your number."
              value={privacy.discoverableByPhone}
              onValueChange={(v) =>
                setPrivacy((p) => ({ ...p, discoverableByPhone: v }))
              }
            />
            <ToggleRow
              title="Allow AI-assisted calls"
              description="Let others reach you using an AI assistant that discloses itself."
              value={privacy.allowAiCalls}
              onValueChange={(v) =>
                setPrivacy((p) => ({ ...p, allowAiCalls: v }))
              }
            />
            <ToggleRow
              title="Save call transcripts"
              description="Store transcripts for AI-assisted conversations you participate in."
              value={privacy.saveCallTranscripts}
              onValueChange={(v) =>
                setPrivacy((p) => ({ ...p, saveCallTranscripts: v }))
              }
              last
            />
          </Card>
        ) : section === 'notifications' ? (
          <Card variant="white" padded={false}>
            <ToggleRow
              title="Incoming calls"
              description="Alert me immediately for incoming in-app calls."
              value={notifications.incomingCalls}
              onValueChange={(v) =>
                setNotifications((p) => ({ ...p, incomingCalls: v }))
              }
            />
            <ToggleRow
              title="Missed calls"
              description="Notify me when I miss a direct or AI-assisted call."
              value={notifications.missedCalls}
              onValueChange={(v) =>
                setNotifications((p) => ({ ...p, missedCalls: v }))
              }
            />
            <ToggleRow
              title="AI call summaries"
              description="Send a summary after an AI-assisted call ends."
              value={notifications.aiSummaries}
              onValueChange={(v) =>
                setNotifications((p) => ({ ...p, aiSummaries: v }))
              }
            />
            <ToggleRow
              title="Product updates"
              description="Occasional updates about new CallApp features."
              value={notifications.productUpdates}
              onValueChange={(v) =>
                setNotifications((p) => ({ ...p, productUpdates: v }))
              }
              last
            />
          </Card>
        ) : (
          <View style={styles.formBlock}>
            <LabelInput
              label="Display name"
              corner={20}
              value={displayName}
              onChangeText={setDisplayName}
            />
            <LabelInput
              label="Mobile number"
              corner={20}
              value={user?.phoneNumber ?? ''}
              editable={false}
              helper="Mobile numbers are linked to your verified account."
            />
            <LabelInput
              label="Bio (optional)"
              corner={20}
              value={bio}
              onChangeText={setBio}
            />
          </View>
        )}

        {feedback ? (
          <View style={styles.feedbackRow}>
            <Check size={15} color={Colors.olive} />
            <Text style={styles.feedbackText}>{feedback}</Text>
          </View>
        ) : null}

        <Button
          title="Save changes"
          onPress={handleSave}
          loading={saving}
          size="lg"
          fullWidth
        />
      </ScrollView>
    </SafeAreaView>
  );
}

function ToggleRow({
  title,
  description,
  value,
  onValueChange,
  last = false,
}: {
  title: string;
  description: string;
  value: boolean;
  onValueChange: (val: boolean) => void;
  last?: boolean;
}) {
  return (
    <View style={[styles.toggleRow, !last && styles.toggleBorder]}>
      <View style={styles.toggleText}>
        <Text style={styles.toggleTitle}>{title}</Text>
        <Text style={styles.toggleDesc}>{description}</Text>
      </View>
      <Switch
        value={value}
        onValueChange={onValueChange}
        trackColor={{ false: Colors.stone, true: Colors.olive }}
        thumbColor={Colors.white}
      />
    </View>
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
  banner: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
  },
  bannerText: {
    flex: 1,
    fontSize: 13,
    lineHeight: 18,
    color: Colors.charcoalLight,
  },
  formBlock: {
    gap: Spacing.lg,
  },
  toggleRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: Spacing.lg,
    gap: Spacing.md,
  },
  toggleBorder: {
    borderBottomWidth: 1,
    borderBottomColor: Colors.stone,
  },
  toggleText: {
    flex: 1,
  },
  toggleTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  toggleDesc: {
    fontSize: 12,
    lineHeight: 17,
    color: Colors.charcoalLight,
    marginTop: 2,
  },
  feedbackRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
    paddingHorizontal: Spacing.xs,
  },
  feedbackText: {
    fontSize: 13,
    color: Colors.oliveDark,
    flex: 1,
  },
});
