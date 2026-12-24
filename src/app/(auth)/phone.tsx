import { router } from 'expo-router';
import { Check } from 'lucide-react-native';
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
  Button,
  COUNTRY_CODES,
  CountryCodePicker,
  LabelInput,
  ScreenHeader,
  type CountryCodeOption,
} from '@/components/ui';
import { Colors, Spacing, Typography } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';

export default function PhoneRegistrationScreen() {
  const { isLoading, keepSignedIn, setKeepSignedIn, requestOtp } = useAuth();
  const [country, setCountry] = useState<CountryCodeOption>(COUNTRY_CODES[0]);
  const [phone, setPhone] = useState('');
  const [error, setError] = useState<string | null>(null);

  const handleContinue = async () => {
    const raw = phone.trim();
    const digits = raw.replace(/\D/g, '');
    if (digits.length < 7) {
      setError('Enter a valid mobile number.');
      return;
    }

    // Avoid duplicating country code if user pasted a full E.164 number (e.g. +919523989528)
    const countryDigits = country.code.replace(/\D/g, '');
    const fullPhone = raw.startsWith('+')
      ? `+${digits}`
      : digits.length > 10 && digits.startsWith(countryDigits)
        ? `+${digits}`
        : `${country.code}${digits}`;

    setError(null);
    const result = await requestOtp(fullPhone);
    if (!result.ok) {
      setError(result.error.message);
      return;
    }
    router.push('/(auth)/otp');
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScreenHeader title="Sign in" showBack backFallback="/(auth)/welcome" />
      <KeyboardAvoidingView
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
        style={styles.flex}>
        <ScrollView
          contentContainerStyle={styles.content}
          keyboardShouldPersistTaps="handled">
          <View style={styles.headerBlock}>
            <Text style={styles.title}>Enter your mobile number</Text>
            <Text style={styles.subtitle}>
              We use your number solely to verify your account and help other
              registered users find you for in-app calls.
            </Text>
          </View>

          <View style={styles.formBlock}>
            <View style={styles.phoneRow}>
              <CountryCodePicker value={country} onChange={setCountry} />
              <View style={styles.phoneInputWrap}>
                <LabelInput
                  label="Mobile number"
                  corner={20}
                  value={phone}
                  onChangeText={(text) => {
                    setPhone(text);
                    if (error) setError(null);
                  }}
                  keyboardType="phone-pad"
                  autoComplete="tel"
                  textContentType="telephoneNumber"
                  error={error}
                />
              </View>
            </View>

            <Pressable
              onPress={() => setKeepSignedIn(!keepSignedIn)}
              accessibilityRole="checkbox"
              accessibilityState={{ checked: keepSignedIn }}
              style={styles.rememberRow}>
              <View style={[styles.checkbox, keepSignedIn && styles.checkboxChecked]}>
                {keepSignedIn ? (
                  <Check size={13} strokeWidth={2.8} color={Colors.white} />
                ) : null}
              </View>
              <Text style={styles.rememberText}>Keep me signed in</Text>
            </Pressable>
          </View>

          <View style={styles.footer}>
            <Button
              title="Send verification code"
              onPress={handleContinue}
              loading={isLoading}
              size="lg"
              fullWidth
            />
            <Text style={styles.legal}>
              Calls are placed exclusively in-app between registered accounts —
              never over your cellular carrier.
            </Text>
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
  },
  phoneRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: Spacing.sm,
  },
  phoneInputWrap: {
    flex: 1,
  },
  rememberRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
    marginTop: Spacing.lg,
    alignSelf: 'flex-start',
  },
  checkbox: {
    width: 20,
    height: 20,
    borderRadius: 6,
    borderWidth: 1.5,
    borderColor: Colors.sageGrey,
    backgroundColor: Colors.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkboxChecked: {
    backgroundColor: Colors.olive,
    borderColor: Colors.olive,
  },
  rememberText: {
    fontSize: 14,
    fontWeight: '500',
    color: Colors.charcoal,
  },
  footer: {
    marginTop: 'auto',
    gap: Spacing.md,
  },
  legal: {
    fontSize: 12,
    lineHeight: 17,
    color: Colors.charcoalLight,
    textAlign: 'center',
    paddingHorizontal: Spacing.md,
  },
});
