import { router } from 'expo-router';
import {
  ShieldCheck,
} from 'lucide-react-native';
import React, { useState } from 'react';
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
  AiIcon,
  Badge,
  Button,
  Card,
  LabelInput,
  ScreenHeader,
} from '@/components/ui';
import { Colors, Spacing, Typography } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { prepareDraft } from '@/services/callDraft';
import { userService } from '@/services/api';
import { buildAiDisclosure } from '@/services/livekit';

type Stage = 'compose' | 'review';

export default function AiAssistantScreen() {
  const { user, session } = useAuth();
  const [stage, setStage] = useState<Stage>('compose');
  const [recipientPhone, setRecipientPhone] = useState('');
  const [instructions, setInstructions] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const disclosure = buildAiDisclosure(user?.displayName ?? user?.phoneNumber);


  const handleReview = () => {
    if (recipientPhone.replace(/\D/g, '').length < 7) {
      setError('Enter a registered mobile number including its country code.');
      return;
    }
    if (instructions.trim().length < 8) {
      setError('Describe clearly what you want the AI assistant to communicate.');
      return;
    }
    setError(null);
    setStage('review');
  };

  const handleStartSession = async () => {
    if (busy) return;
    setBusy(true);
    const result = await userService.searchByPhone(recipientPhone.trim(), session?.accessToken);
    setBusy(false);
    if (!result.ok || !result.data.user) {
      setError(result.ok ? 'No registered user found.' : result.error.message);
      setStage('compose');
      return;
    }
    const peer = result.data.user;
    const draftId = prepareDraft({
      request: { recipientId: peer.id, mode: 'ai_assisted', goalText: instructions.trim() },
      privateNotes: '',
    });
    router.push({ pathname: '/pre-call', params: {
      recipientId: peer.id, recipientName: peer.displayName || peer.phoneNumber,
      mode: 'ai_assisted', draftId,
    } });
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader
        title="AI Assistant"
        subtitle="Speaks on your behalf with full disclosure"
        showBack
      />
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}>
        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled">
          <Card variant="stone" style={styles.disclosureCard}>
            <View style={styles.disclosureHeader}>
              <ShieldCheck size={18} color={Colors.olive} />
              <Text style={styles.disclosureTitle}>
                Mandatory transparency disclosure
              </Text>
            </View>
            <Text style={styles.disclosureBody}>
              The recipient sees an AI disclosure. You can also choose to say
              &ldquo;{disclosure}&rdquo;
            </Text>
          </Card>

          {stage === 'compose' ? (
            <>
              <View style={styles.formBlock}>
                <LabelInput
                  label="Recipient number with country code"
                  corner={20}
                  value={recipientPhone}
                  onChangeText={setRecipientPhone}
                  keyboardType="phone-pad"
                />
                <LabelInput
                  label="AI instructions"
                  corner={20}
                  value={instructions}
                  onChangeText={(text) => {
                    setInstructions(text);
                    if (error) setError(null);
                  }}
                  error={error}
                />
              </View>

              <Button
                title="Review instructions"
                onPress={handleReview}
                size="lg"
                fullWidth
                icon={<AiIcon size={18} color={Colors.white} />}
              />
            </>
          ) : null}

          {stage === 'review' ? (
            <>
              <Card variant="white" style={styles.reviewCard}>
                <Badge label="Ready to review" variant="olive" />
                <Text style={styles.reviewLabel}>Recipient</Text>
                <Text style={styles.reviewValue}>
                  {recipientPhone.trim() || 'Not specified'}
                </Text>
                <Text style={styles.reviewLabel}>Instructions</Text>
                <Text style={styles.reviewValue}>{instructions.trim()}</Text>
              </Card>

              <View style={styles.reviewActions}>
                <Button
                  title="Edit"
                  variant="secondary"
                  onPress={() => setStage('compose')}
                  style={styles.flex}
                />
                <Button
                  title="Prepare call"
                  loading={busy}
                  onPress={handleStartSession}
                  icon={<AiIcon size={16} color={Colors.white} />}
                  style={styles.flex}
                />
              </View>
            </>
          ) : null}

            <Button
              title="Search registered users instead"
              onPress={() => router.push('/search')}
              variant="ghost"
              size="sm"
              fullWidth
            />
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
  disclosureCard: {
    gap: Spacing.xs,
  },
  disclosureHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
  },
  disclosureTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  disclosureBody: {
    fontSize: 13,
    lineHeight: 19,
    color: Colors.charcoalLight,
  },
  formBlock: {
    gap: Spacing.lg,
  },
  reviewCard: {
    gap: Spacing.sm,
  },
  reviewLabel: {
    ...Typography.micro,
    marginTop: Spacing.sm,
  },
  reviewValue: {
    fontSize: 15,
    lineHeight: 22,
    color: Colors.charcoal,
  },
  reviewActions: {
    flexDirection: 'row',
    gap: Spacing.md,
  },

});
