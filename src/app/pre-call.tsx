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
  const [error, setError] = useState<string | null>(null);

  const recipientName = params.recipientName || 'Recipient';
  const recipientPhone = params.recipientPhone || '';
  const disclosure = buildAiDisclosure(user?.displayName ?? user?.phoneNumber);

  const handleStart = () => {
    if (mode === 'ai_assisted' && instructions.trim().length < 5) {
      setError('Tell the AI assistant what to communicate before starting the call.');
      return;
    }
    setError(null);
    router.push({
      pathname: '/call/live',
      params: {
        recipientId: params.recipientId ?? '',
        recipientName,
        recipientPhone,
        mode,
        aiInstructions: mode === 'ai_assisted' ? instructions.trim() : '',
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

              <Card variant="stone" style={styles.disclosureCard}>
                <View style={styles.disclosureHeader}>
                  <ShieldCheck size={16} color={Colors.olive} />
                  <Text style={styles.disclosureTitle}>
                    Automatic opening disclosure
                  </Text>
                </View>
                <Text style={styles.disclosureText}>&ldquo;{disclosure}&rdquo;</Text>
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
});
