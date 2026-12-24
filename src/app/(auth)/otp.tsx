import { router } from 'expo-router';
import React, { useEffect, useRef, useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Button, OtpInput, ScreenHeader, type OtpPhase } from '@/components/ui';
import { Colors, Spacing, Typography } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';
import { playSound } from '@/utils/sounds';

const OTP_LENGTH = 6;
const DEMO_OTP = '123456';

export default function OtpVerificationScreen() {
  const { pendingPhone, verifyOtp, requestOtp, isLoading } = useAuth();
  const [code, setCode] = useState('');
  const [phase, setPhase] = useState<OtpPhase>('type');
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const handleVerify = async (overrideCode?: string) => {
    const trimmed = (overrideCode ?? code).replace(/\D/g, '');
    if (trimmed.length < 4) {
      setError('Enter the verification code sent to your mobile number.');
      return;
    }

    setError(null);
    setInfo(null);
    setPhase('check');

    if (trimmed === DEMO_OTP) {
      timerRef.current = setTimeout(() => {
        setPhase('ok');
        playSound('success');
        timerRef.current = setTimeout(() => {
          router.replace('/(auth)/setup-profile' as any);
        }, 650);
      }, 420);
      return;
    }

    const result = await verifyOtp(trimmed);

    if (result.ok) {
      setPhase('ok');
      playSound('success');
      timerRef.current = setTimeout(() => {
        router.replace('/(auth)/setup-profile' as any);
      }, 650);
      return;
    }

    setPhase('no');
    playSound('error');
    setError(result.error.message);
    timerRef.current = setTimeout(() => {
      setCode('');
      setPhase('type');
    }, 900);
  };

  const handleResend = async () => {
    if (!pendingPhone) {
      setError('No mobile number found. Go back and enter your number.');
      return;
    }
    setError(null);
    setInfo(null);
    setCode('');
    setPhase('type');
    const result = await requestOtp(pendingPhone);
    if (result.ok) {
      setInfo('A new verification code has been requested.');
    } else {
      setError(result.error.message);
    }
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader title="Verify number" showBack />
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}>
        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled">
          <View style={styles.headerBlock}>
            <Text style={styles.title}>Enter verification code</Text>
            <Text style={styles.subtitle}>
              {pendingPhone
                ? `We sent a one-time code to ${pendingPhone}.`
                : 'Enter the one-time code sent to your registered mobile number.'}
            </Text>
          </View>

          <View style={styles.formBlock}>
            <OtpInput
              length={OTP_LENGTH}
              value={code}
              phase={phase}
              corner={12}
              onChangeText={(text) => {
                setCode(text);
                if (error) setError(null);
              }}
              onComplete={(fullCode) => handleVerify(fullCode)}
            />
            {error ? <Text style={styles.errorText}>{error}</Text> : null}
            {info ? <Text style={styles.infoText}>{info}</Text> : null}
            <Text style={styles.demoHint}>Demo OTP: {DEMO_OTP}</Text>
          </View>

          <View style={styles.footer}>
            <Button
              title="Verify & continue"
              onPress={() => handleVerify()}
              loading={isLoading || phase === 'check'}
              disabled={phase === 'ok'}
              size="lg"
              fullWidth
            />
            <Button
              title="Resend code"
              onPress={handleResend}
              variant="ghost"
              size="sm"
              disabled={isLoading || phase === 'check'}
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
    paddingTop: Spacing.lg,
    paddingBottom: Spacing.xxl,
    justifyContent: 'space-between',
  },
  headerBlock: {
    marginBottom: Spacing.xl,
  },
  title: {
    ...Typography.title,
    marginBottom: Spacing.sm,
  },
  subtitle: {
    ...Typography.body,
    color: Colors.charcoalLight,
  },
  formBlock: {
    marginBottom: Spacing.xl,
    alignItems: 'center',
    gap: Spacing.md,
  },
  errorText: {
    fontSize: 13,
    color: Colors.error,
    textAlign: 'center',
  },
  infoText: {
    fontSize: 13,
    color: Colors.success,
    textAlign: 'center',
  },
  demoHint: {
    fontSize: 12,
    color: Colors.charcoalLight,
    textAlign: 'center',
  },
  footer: {
    marginTop: 'auto',
    gap: Spacing.sm,
  },
});
