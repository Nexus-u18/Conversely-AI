import { router } from 'expo-router';
import {
  Bell,
  ChevronRight,
  LogOut,
  Shield,
  UserCog,
} from 'lucide-react-native';
import React from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { AiIcon, Avatar, Badge, Button, Card, ScreenHeader } from '@/components/ui';
import { Colors, Radius, Spacing } from '@/constants/colors';
import { useAuth } from '@/contexts/AuthContext';

export default function ProfileScreen() {
  const { user, isAuthenticated, logout, isLoading } = useAuth();

  const handleLogout = async () => {
    await logout();
    router.replace('/(auth)/welcome');
  };

  const settingsItems = [
    {
      key: 'account',
      title: 'Account settings',
      subtitle: 'Display name, mobile number, and profile',
      icon: UserCog,
    },
    {
      key: 'privacy',
      title: 'Privacy & AI disclosure',
      subtitle: 'Discoverability, AI call permissions, transcripts',
      icon: Shield,
    },
    {
      key: 'notifications',
      title: 'Notification preferences',
      subtitle: 'Incoming calls, missed alerts, AI summaries',
      icon: Bell,
    },
  ] as const;

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScreenHeader title="Profile" />
      <ScrollView contentContainerStyle={styles.content}>
        <Card variant="white" style={styles.profileCard}>
          <Avatar
            name={user?.displayName ?? user?.phoneNumber}
            imageUrl={user?.avatarUrl}
            size={64}
            variant={isAuthenticated ? 'olive' : 'stone'}
          />
          <View style={styles.profileInfo}>
            <Text style={styles.profileName}>
              {user?.displayName || (isAuthenticated ? 'Registered User' : 'Not signed in')}
            </Text>
            <Text style={styles.profilePhone}>
              {user?.phoneNumber || 'Verify your mobile number to activate your profile.'}
            </Text>
            <Badge
              label={isAuthenticated ? 'Verified account' : 'Guest session'}
              variant={isAuthenticated ? 'olive' : 'stone'}
              style={styles.profileBadge}
            />
          </View>
        </Card>

        {!isAuthenticated ? (
          <Button
            title="Sign in with mobile number"
            onPress={() => router.push('/(auth)/phone')}
            fullWidth
          />
        ) : null}

        <Card variant="white" padded={false}>
          {settingsItems.map((item, index) => {
            const Icon = item.icon;
            return (
              <Pressable
                key={item.key}
                onPress={() => router.push({ pathname: '/settings/[section]', params: { section: item.key } })}
                style={({ pressed }) => [
                  styles.menuRow,
                  index < settingsItems.length - 1 && styles.menuBorder,
                  pressed && styles.pressed,
                ]}>
                <View style={styles.menuIcon}>
                  <Icon size={18} color={Colors.olive} />
                </View>
                <View style={styles.menuBody}>
                  <Text style={styles.menuTitle}>{item.title}</Text>
                  <Text style={styles.menuSubtitle}>{item.subtitle}</Text>
                </View>
                <ChevronRight size={18} color={Colors.sageGrey} />
              </Pressable>
            );
          })}
        </Card>

        <Card variant="stone" style={styles.transparencyCard}>
          <AiIcon size={18} color={Colors.olive} />
          <Text style={styles.transparencyText}>
            Conversely requires clear AI disclosure at the beginning of every
            AI-assisted call.
          </Text>
        </Card>

        {isAuthenticated ? (
          <Button
            title="Log out"
            onPress={handleLogout}
            variant="outline"
            loading={isLoading}
            icon={<LogOut size={16} color={Colors.olive} />}
            fullWidth
          />
        ) : null}
      </ScrollView>
    </SafeAreaView>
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
  profileCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.lg,
  },
  profileInfo: {
    flex: 1,
    gap: 3,
  },
  profileName: {
    fontSize: 18,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  profilePhone: {
    fontSize: 13,
    color: Colors.charcoalLight,
  },
  profileBadge: {
    marginTop: Spacing.xs,
  },
  menuRow: {
    flexDirection: 'row',
    alignItems: 'center',
    padding: Spacing.lg,
    gap: Spacing.md,
  },
  menuBorder: {
    borderBottomWidth: 1,
    borderBottomColor: Colors.stone,
  },
  menuIcon: {
    width: 38,
    height: 38,
    borderRadius: Radius.full,
    backgroundColor: Colors.oliveSoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  menuBody: {
    flex: 1,
  },
  menuTitle: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  menuSubtitle: {
    fontSize: 12,
    color: Colors.charcoalLight,
    marginTop: 2,
  },
  transparencyCard: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.md,
  },
  transparencyText: {
    flex: 1,
    fontSize: 13,
    lineHeight: 18,
    color: Colors.charcoalLight,
  },
  pressed: {
    opacity: 0.75,
  },
});
