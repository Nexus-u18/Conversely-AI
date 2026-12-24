import React from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';

import { Colors, Radius } from '@/constants/colors';

import { extractAvatarSeed, FaceAvatar, isAvatarSeedUrl } from './AvatarPicker';

interface AvatarProps {
  name?: string | null;
  imageUrl?: string | null;
  seed?: string | null;
  size?: number;
  variant?: 'olive' | 'stone' | 'charcoal';
}

function getInitials(name?: string | null): string {
  if (!name?.trim()) return '?';
  const parts = name.trim().split(/\s+/);
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

export function Avatar({
  name,
  imageUrl,
  seed,
  size = 48,
  variant = 'stone',
}: AvatarProps) {
  const backgroundColor =
    variant === 'olive'
      ? Colors.olive
      : variant === 'charcoal'
        ? Colors.charcoal
        : Colors.stone;
  const textColor = variant === 'stone' ? Colors.charcoal : Colors.white;

  if (seed) {
    return (
      <View style={[styles.avatarClip, { width: size, height: size, borderRadius: Radius.full }]}>
        <FaceAvatar seed={seed} size={size} />
      </View>
    );
  }

  if (imageUrl && isAvatarSeedUrl(imageUrl)) {
    return (
      <View style={[styles.avatarClip, { width: size, height: size, borderRadius: Radius.full }]}>
        <FaceAvatar seed={extractAvatarSeed(imageUrl)} size={size} />
      </View>
    );
  }

  if (imageUrl) {
    return (
      <Image
        source={{ uri: imageUrl }}
        style={{
          width: size,
          height: size,
          borderRadius: Radius.full,
          backgroundColor: Colors.stone,
        }}
      />
    );
  }

  return (
    <View
      style={[
        styles.fallback,
        {
          width: size,
          height: size,
          borderRadius: Radius.full,
          backgroundColor,
        },
      ]}>
      <Text
        style={[
          styles.initials,
          { color: textColor, fontSize: Math.round(size * 0.36) },
        ]}>
        {getInitials(name)}
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  avatarClip: {
    overflow: 'hidden',
    backgroundColor: Colors.stone,
  },
  fallback: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  initials: {
    fontWeight: '600',
    letterSpacing: 0.4,
  },
});
