import React, { useState } from 'react';
import { Platform, StyleSheet, View, type StyleProp, type ViewStyle } from 'react-native';

import { Colors, Radius, Shadows, Spacing } from '@/constants/colors';

type CardVariant = 'white' | 'stone' | 'olive' | 'outline';

interface CardProps {
  children: React.ReactNode;
  variant?: CardVariant;
  padded?: boolean;
  style?: StyleProp<ViewStyle>;
}

export function Card({
  children,
  variant = 'white',
  padded = true,
  style,
}: CardProps) {
  const [hovered, setHovered] = useState(false);

  const webHoverProps =
    Platform.OS === 'web'
      ? {
          onMouseEnter: () => setHovered(true),
          onMouseLeave: () => setHovered(false),
        }
      : undefined;

  return (
    <View
      {...(webHoverProps as object)}
      style={[
        styles.base,
        styles[variant],
        padded && styles.padded,
        variant === 'white' && (hovered ? Shadows.cardHover : Shadows.card),
        style,
      ]}>
      {children}
    </View>
  );
}

const styles = StyleSheet.create({
  base: {
    borderRadius: Radius.xl,
  },
  padded: {
    padding: Spacing.lg,
  },
  white: {
    backgroundColor: Colors.white,
    borderWidth: 1,
    borderColor: Colors.sageGreyLight,
  },
  stone: {
    backgroundColor: Colors.stone,
  },
  olive: {
    backgroundColor: Colors.olive,
  },
  outline: {
    backgroundColor: 'transparent',
    borderWidth: 1,
    borderColor: Colors.sageGrey,
  },
});
