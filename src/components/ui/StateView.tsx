import React from 'react';
import { ActivityIndicator, StyleSheet, Text, View } from 'react-native';

import { Colors, Radius, Spacing } from '@/constants/colors';
import { Button } from './Button';

interface StateViewProps {
  icon?: React.ReactNode;
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
  loading?: boolean;
  tone?: 'neutral' | 'error' | 'warning';
}

export function StateView({
  icon,
  title,
  description,
  actionLabel,
  onAction,
  loading = false,
  tone = 'neutral',
}: StateViewProps) {
  const circleBg =
    tone === 'error'
      ? Colors.errorSoft
      : tone === 'warning'
        ? Colors.warningSoft
        : Colors.stone;

  return (
    <View style={styles.container}>
      <View style={[styles.iconCircle, { backgroundColor: circleBg }]}>
        {loading ? (
          <ActivityIndicator size="small" color={Colors.olive} />
        ) : (
          icon
        )}
      </View>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.description}>{description}</Text>
      {actionLabel && onAction ? (
        <View style={styles.action}>
          <Button
            title={actionLabel}
            onPress={onAction}
            variant={tone === 'error' ? 'outline' : 'secondary'}
            size="sm"
          />
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: Spacing.xxxl,
    paddingHorizontal: Spacing.xxl,
  },
  iconCircle: {
    width: 56,
    height: 56,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: Spacing.lg,
  },
  title: {
    fontSize: 17,
    fontWeight: '600',
    color: Colors.charcoal,
    textAlign: 'center',
    marginBottom: Spacing.xs,
  },
  description: {
    fontSize: 14,
    lineHeight: 20,
    color: Colors.charcoalLight,
    textAlign: 'center',
    maxWidth: 300,
  },
  action: {
    marginTop: Spacing.lg,
  },
});
