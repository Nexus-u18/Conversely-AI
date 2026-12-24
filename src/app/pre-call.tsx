import { router, useLocalSearchParams } from 'expo-router';
import { Phone, ShieldCheck } from 'lucide-react-native';
import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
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
  Button,
  Card,
  LabelInput,
  ScreenHeader,
} from '@/components/ui';
import { Colors, Radius, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { buildAiDisclosure } from '@/services/livekit';
import type { CallMode } from '@/types';

export default function PreCallScreen() {
  const params = useLocalSearchParams<{
    recipientId?: string;
    recipientName?: string;
    recipientPhone?: string;
    mode?: CallMode;
  }>();

  const { user } = useAuth();
  const [mode, setMode] = useState<CallMode>(
    params.mode === 'ai_assisted' ? 'ai_assisted' : 'direct',
  );
  const [instructions, setInstructions] = useState('');
  const [showPrefs, setShowPrefs] = useState(false);
  const [language, setLanguage] = useState<'en-IN' | 'hi-IN' | 'hinglish'>('en-IN');
  const [purpose, setPurpose] = useState('');
  const [preferredDay, setPreferredDay] = useState('');
  const [availableAfter, setAvailableAfter] = useState('');
  const [maxBudget, setMaxBudget] = useState('');
  const [noAdvance, setNoAdvance] = useState(false);
  const [tone, setTone] = useState('');
  const [openingMessage, setOpeningMessage] = useState('');
  const [additionalContext, setAdditionalContext] = useState('');
  const [error, setError] = useState<string | null>(null);

  const recipientName = params.recipientName || 'Recipient';
  const recipientPhone = params.recipientPhone || '';
  const disclosure = buildAiDisclosure(user?.displayName ?? user?.phoneNumber);

  const handleStart = () => {
    if (mode === 'ai_assisted' && instructions.trim().length < 5) {
      setError('Tell the AI assistant your conversation goal before starting the call.');
      return;
    }
    setError(null);
    const parsedBudget = maxBudget.trim() !== '' ? Number(maxBudget.trim()) : undefined;
    const constraints: Record<string, unknown> = {};
    if (preferredDay.trim()) constraints.preferredDay = preferredDay.trim();
    if (availableAfter.trim()) constraints.availableAfter = availableAfter.trim();
    if (parsedBudget !== undefined && Number.isFinite(parsedBudget) && parsedBudget >= 0) {
      constraints.maxBudget = parsedBudget;
      constraints.currency = 'INR';
    }
    if (noAdvance) constraints.advancePaymentAllowed = false;

    router.push({
      pathname: '/call/live',
      params: {
        role: 'caller',
        recipientId: params.recipientId ?? '',
        recipientName,
        recipientPhone,
        mode,
        aiInstructions: mode === 'ai_assisted' ? instructions.trim() : '',
        language,
        purpose: purpose.trim(),
        tone: tone.trim(),
        openingMessage: openingMessage.trim(),
        additionalContext: additionalContext.trim(),
        constraintsJson: Object.keys(constraints).length > 0 ? JSON.stringify(constraints) : '',
      },
    });
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader title="Prepare call" showBack />
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}>
        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled">
          <Card variant="white" style={styles.recipientCard}>
            <Avatar name={recipientName} size={56} variant="olive" />
            <View style={styles.recipientInfo}>
              <Text style={styles.recipientName}>{recipientName}</Text>
              {recipientPhone ? (
                <Text style={styles.recipientPhone}>{recipientPhone}</Text>
              ) : null}
              <Badge label="In-app voice call" variant="stone" style={styles.badge} />
            </View>
          </Card>

          <Text style={styles.sectionLabel}>Choose how to call</Text>
          <View style={styles.modeGrid}>
            <Pressable
              onPress={() => {
                setMode('direct');
                setError(null);
              }}
              style={[
                styles.modeCard,
                mode === 'direct' && styles.modeCardActive,
              ]}>
              <Phone
                size={20}
                color={mode === 'direct' ? Colors.olive : Colors.charcoalLight}
              />
              <Text
                style={[
                  styles.modeTitle,
                  mode === 'direct' && styles.modeTitleActive,
                ]}>
                Call directly
              </Text>
              <Text style={styles.modeDesc}>Speak yourself via LiveKit audio.</Text>
            </Pressable>

            <Pressable
              onPress={() => setMode('ai_assisted')}
              style={[
                styles.modeCard,
                mode === 'ai_assisted' && styles.modeCardActive,
              ]}>
              <AiIcon
                size={20}
                color={mode === 'ai_assisted' ? Colors.olive : Colors.charcoalLight}
              />
              <Text
                style={[
                  styles.modeTitle,
                  mode === 'ai_assisted' && styles.modeTitleActive,
                ]}>
                AI assistant
              </Text>
              <Text style={styles.modeDesc}>Assistant speaks on your behalf.</Text>
            </Pressable>
          </View>

          {mode === 'ai_assisted' ? (
            <View style={styles.aiSection}>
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

              <Pressable
                onPress={() => setShowPrefs((prev) => !prev)}
                style={styles.prefsToggle}>
                <Text style={styles.prefsToggleText}>
                  {showPrefs ? 'Hide preferences' : 'More preferences (optional)'}
                </Text>
              </Pressable>

              {showPrefs ? (
                <Card variant="white" style={styles.prefsCard}>
                  <Text style={styles.prefLabel}>Language</Text>
                  <View style={styles.langRow}>
                    {(
                      [
                        { key: 'en-IN', label: 'English' },
                        { key: 'hi-IN', label: 'Hindi' },
                        { key: 'hinglish', label: 'Hinglish' },
                      ] as const
                    ).map((opt) => (
                      <Pressable
                        key={opt.key}
                        onPress={() => setLanguage(opt.key)}
                        style={[
                          styles.langChip,
                          language === opt.key && styles.langChipActive,
                        ]}>
                        <Text
                          style={[
                            styles.langChipText,
                            language === opt.key && styles.langChipTextActive,
                          ]}>
                          {opt.label}
                        </Text>
                      </Pressable>
                    ))}
                  </View>
                  <LabelInput label="Call purpose" corner={16} value={purpose} onChangeText={setPurpose} />
                  <LabelInput label="Preferred day" corner={16} value={preferredDay} onChangeText={setPreferredDay} />
                  <LabelInput label="Available after (HH:MM)" corner={16} value={availableAfter} onChangeText={setAvailableAfter} />
                  <LabelInput label="Max budget (INR)" corner={16} value={maxBudget} onChangeText={setMaxBudget} keyboardType="numeric" />
                  <Pressable
                    onPress={() => setNoAdvance((prev) => !prev)}
                    style={[styles.langChip, noAdvance && styles.langChipActive]}>
                    <Text style={[styles.langChipText, noAdvance && styles.langChipTextActive]}>
                      {noAdvance ? 'No advance payment: ON' : 'No advance payment: OFF'}
                    </Text>
                  </Pressable>
                  <LabelInput label="Conversation tone" corner={16} value={tone} onChangeText={setTone} />
                  <LabelInput
                    label="Opening message draft (never auto-spoken)"
                    corner={16}
                    value={openingMessage}
                    onChangeText={setOpeningMessage}
                  />
                  <LabelInput
                    label="Additional context"
                    corner={16}
                    value={additionalContext}
                    onChangeText={setAdditionalContext}
                  />
                </Card>
              ) : null}

              <Card variant="stone" style={styles.disclosureCard}>
                <View style={styles.disclosureHeader}>
                  <ShieldCheck size={16} color={Colors.olive} />
                  <Text style={styles.disclosureTitle}>
                    Human-controlled speech & disclosure
                  </Text>
                </View>
                <Text style={styles.disclosureText}>
                  Nothing is spoken automatically—you approve every reply before it plays. &ldquo;{disclosure}&rdquo;
                </Text>
              </Card>
            </View>
          ) : null}

          <View style={styles.footer}>
            <Button
              title={
                mode === 'ai_assisted' ? 'Start AI-assisted call' : 'Start call'
              }
              onPress={handleStart}
              size="lg"
              fullWidth
              icon={
                mode === 'ai_assisted' ? (
                  <AiIcon size={18} color={Colors.white} />
                ) : (
                  <Phone size={18} color={Colors.white} />
                )
              }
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
    paddingBottom: Spacing.xxl,
    gap: Spacing.lg,
  },
  recipientCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.md,
  },
  recipientInfo: {
    flex: 1,
    gap: 2,
  },
  recipientName: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  recipientPhone: {
    fontSize: 14,
    color: Colors.charcoalLight,
  },
  badge: {
    marginTop: Spacing.xs,
  },
  sectionLabel: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.charcoalLight,
    textTransform: 'uppercase',
    letterSpacing: 0.5,
  },
  modeGrid: {
    flexDirection: 'row',
    gap: Spacing.md,
  },
  modeCard: {
    flex: 1,
    backgroundColor: Colors.white,
    borderRadius: Radius.xl,
    padding: Spacing.lg,
    borderWidth: 1.5,
    borderColor: Colors.sageGreyLight,
    gap: Spacing.sm,
  },
  modeCardActive: {
    borderColor: Colors.olive,
    backgroundColor: Colors.oliveSoft,
  },
  modeTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  modeTitleActive: {
    color: Colors.oliveDark,
  },
  modeDesc: {
    fontSize: 12,
    lineHeight: 17,
    color: Colors.charcoalLight,
  },
  aiSection: {
    gap: Spacing.md,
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
    fontSize: 13,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  disclosureText: {
    fontSize: 13,
    lineHeight: 19,
    color: Colors.charcoalLight,
    fontStyle: 'italic',
  },
  footer: {
    marginTop: 'auto',
    paddingTop: Spacing.md,
  },
  prefsToggle: {
    alignSelf: 'flex-start',
    paddingVertical: Spacing.xs,
  },
  prefsToggleText: {
    fontSize: 13,
    fontWeight: '600',
    color: Colors.oliveDark,
  },
  prefsCard: {
    gap: Spacing.sm,
  },
  prefLabel: {
    fontSize: 12,
    fontWeight: '600',
    color: Colors.charcoalLight,
  },
  langRow: {
    flexDirection: 'row',
    gap: Spacing.sm,
    flexWrap: 'wrap',
  },
  langChip: {
    paddingHorizontal: Spacing.md,
    paddingVertical: 6,
    borderRadius: Radius.full,
    borderWidth: 1,
    borderColor: Colors.sageGreyLight,
    backgroundColor: Colors.offWhite,
    alignSelf: 'flex-start',
  },
  langChipActive: {
    borderColor: Colors.olive,
    backgroundColor: Colors.oliveSoft,
  },
  langChipText: {
    fontSize: 12,
    color: Colors.charcoalLight,
    fontWeight: '500',
  },
  langChipTextActive: {
    color: Colors.oliveDark,
  },
});
