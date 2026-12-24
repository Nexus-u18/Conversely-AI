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
import { prepareDraft, readDraft } from '@/services/callDraft';
import type { CallMode, PreCallConstraints } from '@/types';

export default function PreCallScreen() {
  const params = useLocalSearchParams<{
    draftId?: string;
    recipientId?: string;
    recipientName?: string;
    recipientPhone?: string;
    mode?: CallMode;
  }>();

  const { user } = useAuth();
  const [mode, setMode] = useState<CallMode>(
    params.mode === 'ai_assisted' ? 'ai_assisted' : 'direct',
  );
  const [instructions, setInstructions] = useState(() => readDraft(params.draftId)?.request.goalText ?? '');
  const [showPrefs, setShowPrefs] = useState(false);
  const [language, setLanguage] = useState<'en-IN' | 'hi-IN' | 'hinglish'>('en-IN');
  const [purpose, setPurpose] = useState('');
  const [preferredDay, setPreferredDay] = useState('');
  const [alternativeDays, setAlternativeDays] = useState('');
  const [unavailableDays, setUnavailableDays] = useState('');
  const [availableBefore, setAvailableBefore] = useState('');
  const [privateNotes, setPrivateNotes] = useState('');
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
    const assisted = mode === 'ai_assisted';
    const amount = maxBudget.trim().replace(/^₹\s*/, '').replaceAll(',', '');
    if (assisted && maxBudget.trim() && (!/^\d+(\.\d{1,2})?$/.test(amount) || !Number.isFinite(Number(amount)))) {
      setError('Enter a non-negative budget in rupees.');
      return;
    }
    const after = availableAfter.trim();
    const before = availableBefore.trim();
    if (assisted && ([after, before].some(t => t && !/^([01]\d|2[0-3]):[0-5]\d$/.test(t)) || (after && before && before <= after))) {
      setError('Use 24-hour HH:MM times with the end later than the start.');
      return;
    }
    const days = (text: string) => text.split(',').map(day => day.trim()).filter(Boolean);
    const choices = [preferredDay.trim(), ...days(alternativeDays), ...days(unavailableDays)];
    if (assisted && choices.some(day => day && !/^(mon(day)?|tue(s(day)?)?|wed(nesday)?|thu(r(s(day)?)?)?|fri(day)?|sat(urday)?|sun(day)?)$/i.test(day))) {
      setError('Use weekday names in English, with one preferred day and commas between alternatives.');
      return;
    }
    const constraints: PreCallConstraints = {
      preferredDay: preferredDay.trim() || undefined,
      alternativeDays: days(alternativeDays),
      unavailableDays: days(unavailableDays),
      availableAfter: after || undefined,
      availableBefore: before || undefined,
      maxBudget: amount ? Number(amount) : undefined,
      advancePaymentAllowed: noAdvance ? false : undefined,
    };
    const recipientId = params.recipientId ?? '';
    const draftId = prepareDraft({
      request: assisted ? {
        recipientId, mode, goalText: instructions.trim(), language, purpose: purpose.trim(),
        tone: tone.trim(), openingMessage: openingMessage.trim(),
        additionalContext: additionalContext.trim(), constraints,
      } : { recipientId, mode },
      privateNotes: assisted ? privateNotes.trim() : '',
    });
    router.push({
      pathname: '/call/live',
      params: { role: 'caller', recipientId, recipientName, mode, draftId },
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
                  <LabelInput label="Call purpose" maxLength={120} corner={16} value={purpose} onChangeText={setPurpose} />
                  <LabelInput label="Preferred day" helper="Use English weekday names, e.g. Saturday." corner={16} value={preferredDay} onChangeText={setPreferredDay} />
                  <LabelInput label="Alternative days (comma-separated)" corner={16} value={alternativeDays} onChangeText={setAlternativeDays} />
                  <LabelInput label="Unavailable days (comma-separated)" corner={16} value={unavailableDays} onChangeText={setUnavailableDays} />
                  <LabelInput label="Available before (HH:MM)" corner={16} value={availableBefore} onChangeText={setAvailableBefore} />
                  <LabelInput label="Available after (HH:MM)" corner={16} value={availableAfter} onChangeText={setAvailableAfter} />
                  <LabelInput label="Max budget (INR)" corner={16} value={maxBudget} onChangeText={setMaxBudget} keyboardType="numeric" />
                  <Pressable
                    onPress={() => setNoAdvance((prev) => !prev)}
                    style={[styles.langChip, noAdvance && styles.langChipActive]}>
                    <Text style={[styles.langChipText, noAdvance && styles.langChipTextActive]}>
                      {noAdvance ? 'No advance payment: ON' : 'No advance payment: OFF'}
                    </Text>
                  </Pressable>
                  <LabelInput label="Conversation tone" maxLength={60} corner={16} value={tone} onChangeText={setTone} />
                  <LabelInput
                    label="Opening draft (tap to speak)" maxLength={500}
                    corner={16}
                    value={openingMessage}
                    onChangeText={setOpeningMessage}
                  />
                  <LabelInput
                    label="Private notes (only on this device)"
                    corner={16}
                    value={privateNotes}
                    onChangeText={setPrivateNotes}
                  />
                  <LabelInput
                    label="Additional context for AI" maxLength={1000}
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

          {error && mode === 'ai_assisted' ? <Text accessibilityRole="alert">{error}</Text> : null}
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
