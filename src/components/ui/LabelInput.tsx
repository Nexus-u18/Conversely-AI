import React, { useEffect, useRef, useState } from 'react';
import {
  LayoutChangeEvent,
  Pressable,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextInputProps,
} from 'react-native';
import Animated, {
  Easing,
  useAnimatedProps,
  useAnimatedStyle,
  useSharedValue,
  withDelay,
  withRepeat,
  withSequence,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Path } from 'react-native-svg';

import { Colors, Radius } from '@/constants/colors';

const AnimatedPath = Animated.createAnimatedComponent(Path);

const H = 54;
const S = 0.78;
const IN = 0.75;
const SMOOTH_EASE = Easing.bezier(0.22, 1, 0.36, 1);

interface LabelInputProps extends Omit<TextInputProps, 'placeholder'> {
  label: string;
  corner?: number;
  error?: string | null;
  helper?: string;
}

function HopLetter({
  char,
  index,
  focused,
  color,
}: {
  char: string;
  index: number;
  focused: boolean;
  color: string;
}) {
  const ty = useSharedValue(0);

  useEffect(() => {
    if (focused) {
      ty.value = withDelay(
        index * 24,
        withSequence(
          withTiming(-3, { duration: 175, easing: Easing.out(Easing.quad) }),
          withTiming(0, { duration: 285, easing: Easing.inOut(Easing.quad) }),
        ),
      );
    } else {
      ty.value = 0;
    }
  }, [focused, index, ty]);

  const style = useAnimatedStyle(() => ({
    transform: [{ translateY: ty.value }],
  }));

  return (
    <Animated.Text style={[styles.letter, { color }, style]}>
      {char}
    </Animated.Text>
  );
}

export function LabelInput({
  label,
  corner = 20,
  value = '',
  onChangeText,
  error,
  helper,
  style,
  ...props
}: LabelInputProps) {
  const inputRef = useRef<React.ComponentRef<typeof TextInput>>(null);
  const [focused, setFocused] = useState(false);
  const [boxWidth, setBoxWidth] = useState(300);
  const [labelWidth, setLabelWidth] = useState(80);
  const [textWidth, setTextWidth] = useState(0);

  const r = Math.min(H / 2, Math.max(0, corner));
  const up = focused || value.length > 0;

  const lx = Math.max(14, r + 4);
  const x0 = Math.max(r * 0.6, lx - 5);
  const x1 = lx + labelWidth * S + 5;
  const a = r - IN;
  const R = boxWidth - IN;
  const B = H - IN;
  const mid = boxWidth / 2;
  const nm = (x0 + x1) / 2;

  const gapL = `M${nm},${IN} L${x0},${IN}`;
  const gapR = `M${nm},${IN} L${x1},${IN}`;
  const halfGapLen = Math.max(1, (x1 - x0) / 2);

  const right =
    r > 0
      ? `M${x1},${IN} L${boxWidth - r},${IN} A${a},${a} 0 0 1 ${R},${r} L${R},${H - r} A${a},${a} 0 0 1 ${boxWidth - r},${B} L${mid},${B}`
      : `M${x1},${IN} L${R},${IN} L${R},${B} L${mid},${B}`;

  const left =
    r > 0
      ? `M${x0},${IN} L${r},${IN} A${a},${a} 0 0 0 ${IN},${r} L${IN},${H - r} A${a},${a} 0 0 0 ${r},${B} L${mid},${B}`
      : `M${x0},${IN} L${IN},${IN} L${IN},${B} L${mid},${B}`;

  // Gap animation (0 = closed, -halfGapLen = parted from middle outward)
  const gapOffset = useSharedValue(up ? -halfGapLen : 0);
  const labelProgress = useSharedValue(up ? 1 : 0);

  // Smooth Monkeytype-style Olive caret
  const caretX = useSharedValue(0);
  const caretOpacity = useSharedValue(0);

  useEffect(() => {
    gapOffset.value = withTiming(up ? -halfGapLen : 0, {
      duration: 420,
      easing: SMOOTH_EASE,
    });
    labelProgress.value = withTiming(up ? 1 : 0, {
      duration: 420,
      easing: SMOOTH_EASE,
    });
  }, [up, halfGapLen, gapOffset, labelProgress]);

  useEffect(() => {
    caretX.value = withTiming(textWidth, {
      duration: 95,
      easing: Easing.out(Easing.cubic),
    });
  }, [textWidth, caretX]);

  useEffect(() => {
    if (focused) {
      caretOpacity.value = withRepeat(
        withSequence(
          withTiming(1, { duration: 120 }),
          withTiming(1, { duration: 400 }),
          withTiming(0.15, { duration: 380 }),
        ),
        -1,
        true,
      );
    } else {
      caretOpacity.value = withTiming(0, { duration: 140 });
    }
  }, [focused, caretOpacity]);

  const gapAnimatedProps = useAnimatedProps(() => ({
    strokeDashoffset: gapOffset.value,
  }));

  const labelAnimatedStyle = useAnimatedStyle(() => {
    const ty = -26 * labelProgress.value;
    const sc = 1 - (1 - S) * labelProgress.value;
    return {
      transform: [{ translateY: ty }, { scale: sc }],
    };
  });

  const caretStyle = useAnimatedStyle(() => ({
    opacity: caretOpacity.value,
    transform: [{ translateX: caretX.value }],
  }));

  const strokeColor = error
    ? Colors.error
    : focused
      ? Colors.olive
      : Colors.sageGrey;
  const strokeWidth = focused ? 1.6 : 1.1;
  const labelColor = error
    ? Colors.error
    : focused
      ? Colors.olive
      : Colors.charcoalLight;

  const handleBoxLayout = (e: LayoutChangeEvent) => {
    const w = e.nativeEvent.layout.width;
    if (w > 0 && Math.abs(w - boxWidth) > 1) {
      setBoxWidth(w);
    }
  };

  return (
    <View style={styles.root}>
      <Pressable
        onPress={() => inputRef.current?.focus()}
        onLayout={handleBoxLayout}
        style={[styles.box, { height: H, borderRadius: r }]}>
        <Svg
          width={boxWidth}
          height={H}
          viewBox={`0 0 ${boxWidth} ${H}`}
          style={styles.svg}
          pointerEvents="none">
          <Path
            d={right}
            fill="none"
            stroke={strokeColor}
            strokeWidth={strokeWidth}
            strokeLinecap="butt"
          />
          <Path
            d={left}
            fill="none"
            stroke={strokeColor}
            strokeWidth={strokeWidth}
            strokeLinecap="butt"
          />
          <AnimatedPath
            d={gapL}
            fill="none"
            stroke={strokeColor}
            strokeWidth={strokeWidth}
            strokeLinecap="butt"
            strokeDasharray={`${halfGapLen} ${halfGapLen * 2}`}
            animatedProps={gapAnimatedProps}
          />
          <AnimatedPath
            d={gapR}
            fill="none"
            stroke={strokeColor}
            strokeWidth={strokeWidth}
            strokeLinecap="butt"
            strokeDasharray={`${halfGapLen} ${halfGapLen * 2}`}
            animatedProps={gapAnimatedProps}
          />
        </Svg>

        {/* Floating notched label */}
        <Animated.View
          pointerEvents="none"
          onLayout={(e) => {
            const w = e.nativeEvent.layout.width;
            if (w > 0) setLabelWidth(w);
          }}
          style={[styles.labelWrap, { left: lx }, labelAnimatedStyle]}>
          {[...label].map((ch, i) => (
            <HopLetter
              key={`${ch}-${i}`}
              char={ch}
              index={i}
              focused={focused}
              color={labelColor}
            />
          ))}
        </Animated.View>

        {/* Hidden text measurer for smooth Monkeytype-style caret */}
        <Text
          pointerEvents="none"
          onLayout={(e) => setTextWidth(e.nativeEvent.layout.width)}
          style={[styles.measureText, { left: lx }]}>
          {value}
        </Text>

        {/* Smooth Olive Caret */}
        <Animated.View
          pointerEvents="none"
          style={[styles.caret, { left: lx }, caretStyle]}
        />

        <TextInput
          accessibilityLabel={label}
          ref={inputRef}
          value={value}
          onChangeText={onChangeText}
          onFocus={(e) => {
            setFocused(true);
            props.onFocus?.(e);
          }}
          onBlur={(e) => {
            setFocused(false);
            props.onBlur?.(e);
          }}
          caretHidden
          selectionColor={Colors.olive}
          style={[
            styles.input,
            { paddingLeft: lx, paddingRight: lx },
            style,
          ]}
          {...props}
        />
      </Pressable>

      {error ? (
        <Text style={styles.errorText}>{error}</Text>
      ) : helper ? (
        <Text style={styles.helperText}>{helper}</Text>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    width: '100%',
    paddingTop: 12,
  },
  box: {
    width: '100%',
    backgroundColor: 'transparent',
    justifyContent: 'center',
    position: 'relative',
  },
  svg: {
    position: 'absolute',
    top: 0,
    left: 0,
    overflow: 'visible',
  },
  labelWrap: {
    position: 'absolute',
    top: H / 2 - 9,
    flexDirection: 'row',
    alignItems: 'center',
    transformOrigin: 'left center',
  },
  letter: {
    fontSize: 16,
    lineHeight: 18,
    letterSpacing: -0.15,
    fontWeight: '400',
  },
  measureText: {
    position: 'absolute',
    opacity: 0,
    fontSize: 16,
    letterSpacing: -0.15,
    fontWeight: '400',
  },
  caret: {
    position: 'absolute',
    top: (H - 22) / 2,
    width: 2.2,
    height: 22,
    borderRadius: Radius.full,
    backgroundColor: Colors.olive,
  },
  input: {
    width: '100%',
    height: '100%',
    fontSize: 16,
    letterSpacing: -0.15,
    color: Colors.charcoal,
    backgroundColor: 'transparent',
  },
  errorText: {
    fontSize: 12,
    color: Colors.error,
    marginTop: 6,
    paddingLeft: 4,
  },
  helperText: {
    fontSize: 12,
    color: Colors.charcoalLight,
    marginTop: 6,
    paddingLeft: 4,
  },
});
