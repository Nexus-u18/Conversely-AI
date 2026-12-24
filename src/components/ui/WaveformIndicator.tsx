import React, { useEffect } from 'react';
import { StyleSheet, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withSequence,
  withTiming,
} from 'react-native-reanimated';

import { Colors, Radius } from '@/constants/colors';

interface WaveformIndicatorProps {
  active: boolean;
  color?: string;
  barCount?: number;
  height?: number;
}

function WaveBar({
  active,
  color,
  maxHeight,
  delay,
}: {
  active: boolean;
  color: string;
  maxHeight: number;
  delay: number;
}) {
  const scale = useSharedValue(0.28);

  useEffect(() => {
    if (active) {
      scale.value = withRepeat(
        withSequence(
          withTiming(1, {
            duration: 420 + (delay % 3) * 110,
            easing: Easing.inOut(Easing.ease),
          }),
          withTiming(0.25, {
            duration: 420 + (delay % 2) * 140,
            easing: Easing.inOut(Easing.ease),
          }),
        ),
        -1,
        true,
      );
    } else {
      scale.value = withTiming(0.22, { duration: 250 });
    }
  }, [active, delay, scale]);

  const animatedStyle = useAnimatedStyle(() => ({
    height: maxHeight * scale.value,
  }));

  return (
    <Animated.View
      style={[
        styles.bar,
        { backgroundColor: color },
        animatedStyle,
      ]}
    />
  );
}

export function WaveformIndicator({
  active,
  color = Colors.sageGrey,
  barCount = 7,
  height = 36,
}: WaveformIndicatorProps) {
  return (
    <View style={[styles.row, { height }]}>
      {Array.from({ length: barCount }).map((_, index) => (
        <WaveBar
          key={index}
          active={active}
          color={color}
          maxHeight={height}
          delay={index}
        />
      ))}
    </View>
  );
}

const styles = StyleSheet.create({
  row: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 5,
  },
  bar: {
    width: 4,
    borderRadius: Radius.full,
  },
});
