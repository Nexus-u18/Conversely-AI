import { Check } from 'lucide-react-native';
import React, { useEffect, useRef, useState } from 'react';
import {
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import Animated, {
  Easing,
  useAnimatedReaction,
  useAnimatedStyle,
  useDerivedValue,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';

import { Colors, Shadows } from '@/constants/colors';
import { playSound } from '@/utils/sounds';

const CELL_W = 48;
const CELL_H = 56;
const CELL_GAP = 10;
const CAPSULE_W = 148;

export type OtpPhase = 'type' | 'check' | 'ok' | 'no';

export interface OtpInputProps {
  length?: 4 | 6;
  value: string;
  onChangeText: (value: string) => void;
  phase?: OtpPhase;
  corner?: number;
  onPressVerified?: () => void;
  onComplete?: (code: string) => void;
}

function OtpCell({
  index,
  digit,
  total,
  corner,
  phase,
}: {
  index: number;
  digit?: string;
  total: number;
  corner: number;
  phase: OtpPhase;
}) {
  const rowW = total * CELL_W + (total - 1) * CELL_GAP;
  const homeX = index * (CELL_W + CELL_GAP);
  const midX = (rowW - CELL_W) / 2;

  const x = useSharedValue(homeX);
  const radius = useSharedValue(corner);
  const cellOpacity = useSharedValue(1);
  const digitY = useSharedValue(digit ? 0 : 10);
  const digitOpacity = useSharedValue(digit ? 1 : 0);
  const prevDigit = useRef(digit);

  // Digit rises cleanly into the stationary cell
  useEffect(() => {
    if (digit && digit !== prevDigit.current) {
      digitY.value = 10;
      digitOpacity.value = 0;
      digitY.value = withTiming(0, {
        duration: 240,
        easing: Easing.out(Easing.cubic),
      });
      digitOpacity.value = withTiming(1, { duration: 180 });
    } else if (!digit) {
      digitY.value = 10;
      digitOpacity.value = 0;
    }
    prevDigit.current = digit;
  }, [digit, digitY, digitOpacity]);

  // Phase animations: merge on ok, shake & drain on no, stay still on type/check
  useEffect(() => {
    if (phase === 'ok') {
      x.value = withSpring(midX, { damping: 14, stiffness: 120 });
      radius.value = withTiming(CELL_H / 2, { duration: 240 });
      cellOpacity.value = withDelay(80, withTiming(0, { duration: 180 }));
    } else if (phase === 'no') {
      x.value = withSequence(
        withTiming(homeX - 5, { duration: 50 }),
        withTiming(homeX + 5, { duration: 60 }),
        withTiming(homeX - 4, { duration: 60 }),
        withTiming(homeX + 4, { duration: 60 }),
        withTiming(homeX - 2, { duration: 55 }),
        withTiming(homeX, { duration: 55 }),
      );
      const drainDelay = 300 + (total - 1 - index) * 45;
      digitY.value = withDelay(drainDelay, withTiming(8, { duration: 220 }));
      digitOpacity.value = withDelay(drainDelay, withTiming(0, { duration: 220 }));
    } else {
      x.value = homeX;
      radius.value = corner;
      cellOpacity.value = 1;
    }
  }, [phase, homeX, midX, corner, index, total, x, radius, cellOpacity, digitY, digitOpacity]);

  const cellStyle = useAnimatedStyle(() => ({
    opacity: cellOpacity.value,
    borderRadius: radius.value,
    transform: [{ translateX: x.value }],
  }));

  const digitStyle = useAnimatedStyle(() => ({
    opacity: digitOpacity.value,
    transform: [{ translateY: digitY.value }],
  }));

  return (
    <Animated.View
      pointerEvents="none"
      style={[
        styles.cell,
        {
          width: CELL_W,
          height: CELL_H,
          borderColor:
            phase === 'no'
              ? Colors.error
              : digit
                ? Colors.olive
                : Colors.sageGreyLight,
        },
        cellStyle,
      ]}>
      <Animated.View style={digitStyle}>
        <Text style={[styles.digit, phase === 'no' && styles.digitError]}>
          {digit ?? ''}
        </Text>
      </Animated.View>
    </Animated.View>
  );
}

export function OtpInput({
  length = 6,
  value,
  onChangeText,
  phase = 'type',
  corner = 12,
  onPressVerified,
  onComplete,
}: OtpInputProps) {
  const inputRef = useRef<React.ComponentRef<typeof TextInput>>(null);
  const [focused, setFocused] = useState(false);

  const rowW = length * CELL_W + (length - 1) * CELL_GAP;
  const clampedCorner = Math.min(CELL_H / 2, Math.max(0, corner));

  const caretX = useSharedValue(CELL_W / 2 - 1);
  const prevCaretX = useSharedValue(CELL_W / 2 - 1);
  const caretStretch = useSharedValue(1);
  const caretOpacity = useSharedValue(0);

  const capsuleW = useSharedValue(CELL_W);
  const capsuleScaleY = useSharedValue(1);
  const capsuleOpacity = useSharedValue(0);

  // Move caret on a spring with velocity-based horizontal stretch
  useEffect(() => {
    const activeIndex = Math.min(value.length, length - 1);
    const target = activeIndex * (CELL_W + CELL_GAP) + CELL_W / 2 - 1;
    caretX.value = withSpring(target, {
      damping: 18,
      stiffness: 240,
      mass: 0.8,
    });
  }, [value.length, length, caretX]);

  useAnimatedReaction(
    () => caretX.value,
    (current) => {
      const velocity = Math.abs(current - prevCaretX.value);
      prevCaretX.value = current;
      const targetStretch = 1 + Math.min(4.5, velocity * 0.35);
      caretStretch.value = targetStretch;
    },
  );

  // Breathe caret while typing and focused
  useEffect(() => {
    if (phase === 'type' && focused && value.length < length) {
      caretOpacity.value = withRepeat(
        withSequence(
          withTiming(1, { duration: 550, easing: Easing.inOut(Easing.ease) }),
          withTiming(0.25, { duration: 550, easing: Easing.inOut(Easing.ease) }),
        ),
        -1,
        true,
      );
    } else {
      caretOpacity.value = withTiming(0, { duration: 120 });
    }
  }, [phase, focused, value.length, length, caretOpacity]);

  // Liquid capsule expands out of the center on verification
  useEffect(() => {
    if (phase === 'ok') {
      capsuleOpacity.value = withTiming(1, { duration: 120 });
      capsuleW.value = withSpring(CAPSULE_W, {
        damping: 11,
        stiffness: 120,
      });
      capsuleScaleY.value = withSequence(
        withTiming(0.92, { duration: 120 }),
        withSpring(1, { damping: 12, stiffness: 150 }),
      );
    } else {
      capsuleOpacity.value = withTiming(0, { duration: 140 });
      capsuleW.value = withTiming(CELL_W, { duration: 180 });
      capsuleScaleY.value = 1;
    }
  }, [phase, capsuleOpacity, capsuleW, capsuleScaleY]);

  const caretStyle = useAnimatedStyle(() => ({
    opacity: caretOpacity.value,
    transform: [
      { translateX: caretX.value },
      { scaleX: caretStretch.value },
    ],
  }));

  const capsuleLeft = useDerivedValue(() => (rowW - capsuleW.value) / 2);

  const capsuleStyle = useAnimatedStyle(() => ({
    opacity: capsuleOpacity.value,
    width: capsuleW.value,
    left: capsuleLeft.value,
    transform: [{ scaleY: capsuleScaleY.value }],
  }));

  const handleChange = (raw: string) => {
    if (phase !== 'type') return;
    const next = raw.replace(/\D/g, '').slice(0, length);
    if (next.length !== value.length) {
      playSound('key');
    }
    onChangeText(next);
    if (next.length === length) {
      onComplete?.(next);
    }
  };

  return (
    <View style={styles.root}>
      <Pressable
        onPress={() => {
          if (phase === 'ok') {
            onPressVerified?.();
            return;
          }
          inputRef.current?.focus();
        }}
        style={[styles.row, { width: rowW, height: CELL_H }]}>
        {Array.from({ length }, (_, i) => (
          <OtpCell
            key={i}
            index={i}
            digit={value[i]}
            total={length}
            corner={clampedCorner}
            phase={phase}
          />
        ))}

        <Animated.View
          pointerEvents="none"
          style={[styles.caret, caretStyle]}
        />

        <Animated.View
          pointerEvents="none"
          style={[
            styles.capsule,
            {
              height: CELL_H,
              borderRadius: CELL_H / 2,
            },
            capsuleStyle,
          ]}>
          <Check size={16} strokeWidth={2.2} color={Colors.white} />
          <Text style={styles.capsuleText}>Verified</Text>
        </Animated.View>

        <TextInput
          ref={inputRef}
          value={value}
          onChangeText={handleChange}
          onFocus={() => setFocused(true)}
          onBlur={() => setFocused(false)}
          keyboardType="number-pad"
          textContentType="oneTimeCode"
          autoComplete="one-time-code"
          maxLength={length}
          editable={phase === 'type'}
          caretHidden
          style={styles.hiddenInput}
          accessibilityLabel={
            phase === 'ok'
              ? 'Verified. Press to enter a new code'
              : `${length}-digit verification code`
          }
        />
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    alignItems: 'center',
    justifyContent: 'center',
  },
  row: {
    position: 'relative',
    justifyContent: 'center',
  },
  cell: {
    position: 'absolute',
    left: 0,
    top: 0,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: Colors.white,
    borderWidth: 1.5,
    ...Shadows.card,
  },
  digit: {
    fontSize: 22,
    fontWeight: '600',
    color: Colors.charcoal,
    fontVariant: ['tabular-nums'],
  },
  digitError: {
    color: Colors.error,
  },
  caret: {
    position: 'absolute',
    left: 0,
    top: (CELL_H - 20) / 2,
    width: 2,
    height: 20,
    borderRadius: 2,
    backgroundColor: Colors.olive,
  },
  capsule: {
    position: 'absolute',
    top: 0,
    backgroundColor: Colors.olive,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    overflow: 'hidden',
    ...Shadows.card,
  },
  capsuleText: {
    fontSize: 15,
    fontWeight: '600',
    color: Colors.white,
    letterSpacing: -0.2,
  },
  hiddenInput: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
    opacity: 0,
    fontSize: 16,
  },
});
