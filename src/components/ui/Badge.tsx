import React from 'react';
import { StyleSheet, Text, View, type StyleProp, type ViewStyle } from 'react-native';

import { Colors, Radius, Spacing } from '@/constants/colors';

type BadgeVariant = 'olive' | 'stone' | 'warning' | 'error' | 'success';

interface BadgeProps {
  label: string;
  variant?: BadgeVariant;
  icon?: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}

export function Badge({ label, variant = 'stone', icon, style }: BadgeProps) {
  const palette = {
    olive: { bg: Colors.oliveSoft, fg: Colors.olive },
    stone: { bg: Colors.stone, fg: Colors.charcoalLight },
    warning: { bg: Colors.warningSoft, fg: Colors.warning },
    error: { bg: Colors.errorSoft, fg: Colors.error },
    success: { bg: Colors.successSoft, fg: Colors.success },
  }[variant];

  return (
    <View style={[styles.badge, { backgroundColor: palette.bg }, style]}>
      {icon ? <View style={styles.icon}>{icon}</View> : null}
      <Text style={[styles.label, { color: palette.fg }]}>{label}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  badge: {
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    paddingHorizontal: Spacing.md,
    paddingVertical: 5,
    borderRadius: Radius.full,
  },
  icon: {
    marginRight: 5,
  },
  label: {
    fontSize: 12,
    fontWeight: '600',
  },
});
