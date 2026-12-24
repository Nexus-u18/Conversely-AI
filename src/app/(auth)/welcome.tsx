import { router } from 'expo-router';
import { PhoneCall, ShieldCheck } from 'lucide-react-native';
import React from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AiIcon, Button, Card } from '@/components/ui';
import { Colors, Radius, Spacing, Typography } from '@/constants/colors';

export default function WelcomeScreen() {
  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.container}>
        <View style={styles.heroSection}>
          <Image
            source={require('@/assets/images/icon.png')}
            style={styles.brandImage}
            resizeMode="contain"
          />
          <Text style={styles.kicker}>Conversely</Text>
          <Text style={styles.title}>Calm, intelligent voice calling.</Text>
          <Text style={styles.subtitle}>
            Find registered contacts by mobile number and place clear in-app voice
            calls—or delegate conversations to a transparent AI assistant.
          </Text>
        </View>

        <Card variant="white" style={styles.featuresCard}>
          <View style={styles.featureRow}>
            <View style={styles.featureIcon}>
              <PhoneCall size={18} color={Colors.olive} />
            </View>
            <View style={styles.featureText}>
              <Text style={styles.featureTitle}>App-to-app voice calls</Text>
              <Text style={styles.featureDesc}>
                High-clarity real-time audio between registered accounts.
              </Text>
            </View>
          </View>

          <View style={styles.divider} />

          <View style={styles.featureRow}>
            <View style={styles.featureIcon}>
              <AiIcon size={18} color={Colors.olive} />
            </View>
            <View style={styles.featureText}>
              <Text style={styles.featureTitle}>AI assistant on your behalf</Text>
              <Text style={styles.featureDesc}>
                Brief your assistant with clear instructions before it calls.
              </Text>
            </View>
          </View>

          <View style={styles.divider} />

          <View style={styles.featureRow}>
            <View style={styles.featureIcon}>
              <ShieldCheck size={18} color={Colors.olive} />
            </View>
            <View style={styles.featureText}>
              <Text style={styles.featureTitle}>Built-in transparency</Text>
              <Text style={styles.featureDesc}>
                Every AI-assisted call discloses itself immediately at the start.
              </Text>
            </View>
          </View>
        </Card>

        <View style={styles.actions}>
          <Button
            title="Get started with mobile number"
            onPress={() => router.push('/(auth)/phone')}
            size="lg"
            fullWidth
          />
          <Button
            title="Explore app first"
            onPress={() => router.replace('/' as any)}
            variant="ghost"
            size="md"
            fullWidth
          />
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: Colors.offWhite,
  },
  container: {
    flex: 1,
    paddingHorizontal: Spacing.xl,
    paddingTop: Spacing.xxl,
    paddingBottom: Spacing.xl,
    justifyContent: 'space-between',
  },
  heroSection: {
    marginTop: Spacing.lg,
  },
  brandImage: {
    width: 72,
    height: 72,
    borderRadius: Radius.xl,
    marginBottom: Spacing.xl,
  },
  kicker: {
    ...Typography.micro,
    color: Colors.olive,
    marginBottom: Spacing.sm,
  },
  title: {
    ...Typography.display,
    marginBottom: Spacing.md,
  },
  subtitle: {
    ...Typography.body,
    color: Colors.charcoalLight,
  },
  featuresCard: {
    paddingVertical: Spacing.lg,
    paddingHorizontal: Spacing.lg,
    marginVertical: Spacing.xl,
  },
  featureRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: Spacing.md,
    paddingVertical: Spacing.sm,
  },
  featureIcon: {
    width: 36,
    height: 36,
    borderRadius: Radius.full,
    backgroundColor: Colors.oliveSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  featureText: {
    flex: 1,
  },
  featureTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
    marginBottom: 2,
  },
  featureDesc: {
    fontSize: 13,
    lineHeight: 18,
    color: Colors.charcoalLight,
  },
  divider: {
    height: 1,
    backgroundColor: Colors.stone,
    marginVertical: Spacing.xs,
  },
  actions: {
    gap: Spacing.sm,
  },
});
