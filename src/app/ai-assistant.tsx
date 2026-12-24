import { router } from 'expo-router';
import {
  MessageSquareText,
  PhoneOff,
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
  StateView,
  WaveformIndicator,
} from '@/components/ui';
import { Colors, Spacing, Typography } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { isBackendConfigured } from '@/services/api';
import { buildAiDisclosure } from '@/services/livekit';
import type { TranscriptEntry } from '@/types';

type Stage = 'compose' | 'review' | 'live';

export default function AiAssistantScreen() {
  const { user } = useAuth();
  const [stage, setStage] = useState<Stage>('compose');
  const [recipientPhone, setRecipientPhone] = useState('');
  const [instructions, setInstructions] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [transcript] = useState<TranscriptEntry[]>([]);

  const disclosure = buildAiDisclosure(user?.displayName ?? user?.phoneNumber);
  const backendReady = isBackendConfigured();

  const handleReview = () => {
    if (instructions.trim().length < 8) {
      setError('Describe clearly what you want the AI assistant to communicate.');
      return;
    }
    setError(null);
    setStage('review');
  };

  const handleStartSession = () => {
    setStage('live');
  };

  const handleEndSession = () => {
    setStage('compose');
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
              At the start of every AI-assisted call, the assistant announces:
              &ldquo;{disclosure}&rdquo;
            </Text>
          </Card>

          {stage === 'compose' ? (
            <>
              <View style={styles.formBlock}>
                <LabelInput
                  label="Recipient mobile number"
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
                  title="Start assistant"
                  onPress={handleStartSession}
                  icon={<AiIcon size={16} color={Colors.white} />}
                  style={styles.flex}
                />
              </View>
            </>
          ) : null}

          {stage === 'live' ? (
            <>
              <Card variant="white" style={styles.liveCard}>
                <Badge
                  label={backendReady ? 'Connecting' : 'Backend required'}
                  variant={backendReady ? 'olive' : 'warning'}
                />
                <Text style={styles.liveTitle}>
                  {backendReady
                    ? 'AI conversation session'
                    : 'Voice AI backend not connected'}
                </Text>
                <Text style={styles.liveSubtitle}>
                  {backendReady
                    ? 'Your AI assistant is prepared to speak on your behalf via LiveKit.'
                    : 'Configure EXPO_PUBLIC_API_URL and your LiveKit AI agent to start a real conversation. No simulated transcript is shown.'}
                </Text>
                <View style={styles.waveCenter}>
                  <WaveformIndicator
                    active={backendReady}
                    color={Colors.olive}
                    barCount={7}
                    height={32}
                  />
                </View>
              </Card>

              <Card variant="white" padded={false}>
                <View style={styles.transcriptHeader}>
                  <MessageSquareText size={16} color={Colors.charcoal} />
                  <Text style={styles.transcriptTitle}>Live transcript</Text>
                </View>
                {transcript.length === 0 ? (
                  <StateView
                    icon={<MessageSquareText size={20} color={Colors.charcoalLight} />}
                    title="No transcript entries yet"
                    description="Real-time utterances will appear here once an active AI call is connected."
                  />
                ) : (
                  transcript.map((entry) => (
                    <View key={entry.id} style={styles.transcriptRow}>
                      <Text style={styles.transcriptSpeaker}>
                        {entry.speaker === 'ai_assistant'
                          ? 'AI Assistant'
                          : entry.speaker}
                      </Text>
                      <Text style={styles.transcriptText}>{entry.text}</Text>
                    </View>
                  ))
                )}
              </Card>

              <Button
                title="End conversation"
                onPress={handleEndSession}
                variant="danger"
                size="lg"
                fullWidth
                icon={<PhoneOff size={18} color={Colors.white} />}
              />
            </>
          ) : null}

          {stage !== 'live' ? (
            <Button
              title="Search registered users instead"
              onPress={() => router.push('/search')}
              variant="ghost"
              size="sm"
              fullWidth
            />
          ) : null}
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
  liveCard: {
    alignItems: 'center',
    gap: Spacing.sm,
    paddingVertical: Spacing.xl,
  },
  liveTitle: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.charcoal,
    textAlign: 'center',
  },
  liveSubtitle: {
    fontSize: 13,
    lineHeight: 19,
    color: Colors.charcoalLight,
    textAlign: 'center',
    maxWidth: 300,
  },
  waveCenter: {
    marginTop: Spacing.md,
  },
  transcriptHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: Colors.stone,
  },
  transcriptTitle: {
    fontSize: 14,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  transcriptRow: {
    paddingHorizontal: Spacing.lg,
    paddingVertical: Spacing.md,
    borderBottomWidth: 1,
    borderBottomColor: Colors.stone,
  },
  transcriptSpeaker: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.olive,
    marginBottom: 2,
  },
  transcriptText: {
    fontSize: 14,
    lineHeight: 20,
    color: Colors.charcoal,
  },
});
