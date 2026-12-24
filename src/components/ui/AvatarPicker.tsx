import { Dices } from 'lucide-react-native';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withSequence,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import Svg, { Circle, Ellipse, G, Line, Path, Rect } from 'react-native-svg';

import { Colors, Radius, Shadows, Spacing } from '@/constants/colors';
import { playSound } from '@/utils/sounds';

type RGB = readonly [number, number, number];

const BACKGROUNDS: readonly { name: string; rgb: RGB }[] = [
  { name: 'stone', rgb: [232, 229, 217] },
  { name: 'oliveSoft', rgb: [236, 238, 232] },
  { name: 'sage', rgb: [217, 225, 213] },
  { name: 'sand', rgb: [233, 226, 214] },
  { name: 'slate', rgb: [218, 225, 233] },
  { name: 'mist', rgb: [226, 223, 233] },
];

const SKINS: readonly RGB[] = [
  [246, 233, 222],
  [236, 210, 187],
  [214, 176, 142],
  [176, 128, 96],
  [128, 88, 66],
];

const HAIRS: readonly RGB[] = [
  [52, 58, 50],
  [63, 45, 36],
  [113, 84, 62],
  [140, 142, 130],
  [82, 82, 91],
];

const SHIRTS: readonly RGB[] = [
  [89, 99, 74],
  [52, 58, 50],
  [113, 113, 122],
  [232, 229, 217],
];

const INK = '#343A32';

const SHAPE_KEYS = [
  'headW',
  'headH',
  'headSquare',
  'chin',
  'hairVolume',
  'hairFringe',
  'hairPart',
  'hairLength',
  'eyeGap',
  'eyeY',
  'eyeRx',
  'eyeRy',
  'browTilt',
  'browLift',
  'browWeight',
  'mouthW',
  'mouthCurve',
  'mouthOpen',
  'nose',
  'glasses',
  'cheeks',
  'shoulders',
] as const;

type ShapeKey = (typeof SHAPE_KEYS)[number];

export interface Face {
  shape: Record<ShapeKey, number>;
  bg: RGB;
  skin: RGB;
  hair: RGB;
  shirt: RGB;
  description: string;
}

export interface AvatarValue {
  displayName: string;
  variant: number;
}

export const AVATAR_SEED_PREFIX = 'avatar:';

export function avatarSeed(displayName: string, variant: number): string {
  return `${displayName.trim().toLowerCase()}:${variant}`;
}

export function formatAvatarUrl(displayName: string, variant: number): string {
  return `${AVATAR_SEED_PREFIX}${avatarSeed(displayName, variant)}`;
}

export function isAvatarSeedUrl(value?: string | null): value is string {
  return typeof value === 'string' && value.startsWith(AVATAR_SEED_PREFIX);
}

export function extractAvatarSeed(value: string): string {
  return value.startsWith(AVATAR_SEED_PREFIX)
    ? value.slice(AVATAR_SEED_PREFIX.length)
    : value;
}

function hashString(input: string): number {
  let h = 2_166_136_261;
  for (let i = 0; i < input.length; i++) {
    h ^= input.charCodeAt(i);
    h = Math.imul(h, 16_777_619);
  }
  return h >>> 0;
}

function mulberry32(seed: number) {
  let a = seed;
  return () => {
    a = (a + 0x6d_2b_79_f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t ^= t + Math.imul(t ^ (t >>> 7), 61 | t);
    return ((t ^ (t >>> 14)) >>> 0) / 4_294_967_296;
  };
}

const round2 = (v: number) => Math.round(v * 100) / 100;
const n = round2;

function pick<T>(list: readonly T[], r: number): T {
  return list[Math.min(list.length - 1, Math.floor(r * list.length))] as T;
}

function describe(shape: Face['shape'], bgName: string): string {
  let hair = 'short hair';
  if (shape.hairLength > 0.62) {
    hair = 'long hair';
  } else if (shape.hairVolume < 0.22) {
    hair = 'cropped hair';
  }
  let mouth = 'a slight smile';
  if (shape.mouthOpen > 0.5) {
    mouth = 'an open smile';
  } else if (shape.mouthCurve > 3.2) {
    mouth = 'a wide smile';
  } else if (shape.mouthCurve < 1) {
    mouth = 'a calm expression';
  }
  const face = shape.headSquare > 0.55 ? 'Square face' : 'Round face';
  const glasses = shape.glasses > 0.5 ? ', glasses' : '';
  return `${face}, ${hair}${glasses}, ${mouth}, on ${bgName}`;
}

export function createFace(seed: string): Face {
  const r = mulberry32(hashString(seed));
  const bg = pick(BACKGROUNDS, r());
  const shape: Face['shape'] = {
    headW: 18 + r() * 5,
    headH: 22 + r() * 4,
    headSquare: r(),
    chin: 0.75 + r() * 0.25,
    hairVolume: r(),
    hairFringe: r(),
    hairPart: r() * 2 - 1,
    hairLength: r() ** 1.6,
    eyeGap: 7.5 + r() * 3,
    eyeY: -2 + r() * 4,
    eyeRx: 1.7 + r() * 0.9,
    eyeRy: 1.9 + r() * 1.4,
    browTilt: -2 + r() * 4,
    browLift: 4.2 + r() * 2,
    browWeight: r() < 0.65 ? 1.3 + r() * 0.8 : 0,
    mouthW: 3.5 + r() * 3,
    mouthCurve: r() * 4.5,
    mouthOpen: r() < 0.3 ? 0.6 + r() * 0.4 : 0,
    nose: r(),
    glasses: r() < 0.25 ? 1 : 0,
    cheeks: r(),
    shoulders: r(),
  };
  for (const key of SHAPE_KEYS) {
    shape[key] = round2(shape[key]);
  }
  return {
    shape,
    bg: bg.rgb,
    skin: pick(SKINS, r()),
    hair: pick(HAIRS, r()),
    shirt: pick(SHIRTS, r()),
    description: describe(shape, bg.name),
  };
}

const rgb = (c: RGB, k = 1) =>
  `rgb(${Math.round(c[0] * k)}, ${Math.round(c[1] * k)}, ${Math.round(c[2] * k)})`;

function blobPath(
  cx: number,
  cy: number,
  w: number,
  top: number,
  bottom: number,
  square: number,
  chin = 1,
) {
  const k = 0.552 + square * 0.28;
  const kb = k * chin;
  return [
    `M${n(cx)} ${n(cy - top)}`,
    `C${n(cx + k * w)} ${n(cy - top)} ${n(cx + w)} ${n(cy - k * top)} ${n(cx + w)} ${n(cy)}`,
    `C${n(cx + w)} ${n(cy + kb * bottom)} ${n(cx + kb * w)} ${n(cy + bottom)} ${n(cx)} ${n(cy + bottom)}`,
    `C${n(cx - kb * w)} ${n(cy + bottom)} ${n(cx - w)} ${n(cy + kb * bottom)} ${n(cx - w)} ${n(cy)}`,
    `C${n(cx - w)} ${n(cy - k * top)} ${n(cx - k * w)} ${n(cy - top)} ${n(cx)} ${n(cy - top)}Z`,
  ].join('');
}

function hairFrontPath(s: Face['shape'], cx: number, cy: number) {
  const w = s.headW;
  const h = s.headH;
  const v = s.hairVolume;
  const temple = cy - h * 0.12;
  const crown = cy - h - 1.5 - v * 4;
  const side = w + 1.5 + v * 2.5;
  const k = 0.552 + s.headSquare * 0.28;
  const fringeY = cy - h * (0.66 - s.hairFringe * 0.36);
  const partX = cx + s.hairPart * w * 0.55;
  return [
    `M${n(cx - side)} ${n(temple)}`,
    `C${n(cx - side)} ${n(cy - h * k - v * 3)} ${n(cx - k * side)} ${n(crown)} ${n(cx)} ${n(crown)}`,
    `C${n(cx + k * side)} ${n(crown)} ${n(cx + side)} ${n(cy - h * k - v * 3)} ${n(cx + side)} ${n(temple)}`,
    `L${n(cx + w - 1)} ${n(temple)}`,
    `Q${n(cx + w * 0.75)} ${n(fringeY + 1 - s.hairPart * 5)} ${n(partX)} ${n(fringeY - 2.5)}`,
    `Q${n(cx - w * 0.75)} ${n(fringeY + 1 + s.hairPart * 5)} ${n(cx - w + 1)} ${n(temple)}Z`,
  ].join('');
}

function mouthPath(s: Face['shape'], cx: number, y: number) {
  const curve = s.mouthCurve * 2;
  const open = s.mouthOpen * 5;
  return [
    `M${n(cx - s.mouthW)} ${n(y)}`,
    `Q${n(cx)} ${n(y + curve)} ${n(cx + s.mouthW)} ${n(y)}`,
    `Q${n(cx)} ${n(y + curve + open)} ${n(cx - s.mouthW)} ${n(y)}Z`,
  ].join('');
}

export function FaceAvatar({ seed, size = 48 }: { seed: string; size?: number }) {
  const face = useMemo(() => createFace(seed), [seed]);
  const s = face.shape;
  const cx = 50;
  const cy = 50;
  const eyeY = cy + s.eyeY;
  const mouthY = cy + s.headH * 0.5;
  const glassR = Math.max(s.eyeRx, s.eyeRy) + 3.2;
  const neckTop = cy + s.headH - 6;
  const shoulderTop = cy + s.headH + 3;
  const sw = 30 + s.shoulders * 8;

  return (
    <Svg width={size} height={size} viewBox="12 14 76 76">
      <Rect fill={rgb(face.bg)} height={100} width={100} x={0} y={0} />
      <Path
        d={blobPath(
          cx,
          cy - s.headH * 0.15,
          s.headW + 1 + s.hairVolume * 2.5,
          s.headH * 0.85 + s.hairVolume * 4,
          s.headH * 0.15 + s.hairLength * (s.headH + 14),
          s.headSquare * 0.6,
        )}
        fill={rgb(face.hair, 0.9)}
      />
      <Path
        d={`M${n(cx - sw)} 100C${n(cx - sw)} ${n(shoulderTop + 6)} ${n(cx - sw * 0.55)} ${n(shoulderTop)} ${cx} ${n(shoulderTop)}C${n(cx + sw * 0.55)} ${n(shoulderTop)} ${n(cx + sw)} ${n(shoulderTop + 6)} ${n(cx + sw)} 100Z`}
        fill={rgb(face.shirt)}
      />
      <Rect
        fill={rgb(face.skin, 0.9)}
        height={n(shoulderTop - neckTop + 3)}
        rx={3}
        width={12}
        x={cx - 6}
        y={n(neckTop)}
      />
      <Ellipse cx={n(cx - s.headW)} cy={n(cy + 2)} fill={rgb(face.skin, 0.95)} rx={3} ry={4.5} />
      <Ellipse cx={n(cx + s.headW)} cy={n(cy + 2)} fill={rgb(face.skin, 0.95)} rx={3} ry={4.5} />
      <Path
        d={blobPath(cx, cy, s.headW, s.headH, s.headH, s.headSquare, s.chin)}
        fill={rgb(face.skin)}
      />
      <Path d={hairFrontPath(s, cx, cy)} fill={rgb(face.hair)} />
      <G fill={INK} opacity={n(0.045 * s.cheeks)}>
        <Circle cx={n(cx - s.eyeGap - 3)} cy={n(eyeY + 7)} r={3.4} />
        <Circle cx={n(cx + s.eyeGap + 3)} cy={n(eyeY + 7)} r={3.4} />
      </G>
      {s.browWeight > 0 ? (
        <G
          stroke={INK}
          strokeLinecap="round"
          strokeOpacity={0.85}
          strokeWidth={n(s.browWeight)}>
          <Path
            d={`M${n(cx - s.eyeGap - 3.2)} ${n(eyeY - s.browLift + s.browTilt)}L${n(cx - s.eyeGap + 3.2)} ${n(eyeY - s.browLift - s.browTilt)}`}
          />
          <Path
            d={`M${n(cx + s.eyeGap - 3.2)} ${n(eyeY - s.browLift - s.browTilt)}L${n(cx + s.eyeGap + 3.2)} ${n(eyeY - s.browLift + s.browTilt)}`}
          />
        </G>
      ) : null}
      <Ellipse cx={n(cx - s.eyeGap)} cy={n(eyeY)} fill={INK} rx={n(s.eyeRx)} ry={n(s.eyeRy)} />
      <Ellipse cx={n(cx + s.eyeGap)} cy={n(eyeY)} fill={INK} rx={n(s.eyeRx)} ry={n(s.eyeRy)} />
      <Path
        d={`M${n(cx - 1.5 - s.nose)} ${n(eyeY + 8 + s.nose * 1.5)}Q${cx} ${n(eyeY + 9.5 + s.nose * 1.5)} ${n(cx + 1.5 + s.nose)} ${n(eyeY + 8 + s.nose * 1.5)}`}
        fill="none"
        stroke={INK}
        strokeLinecap="round"
        strokeOpacity={0.35}
        strokeWidth={1.2}
      />
      <Path
        d={mouthPath(s, cx, mouthY)}
        fill={INK}
        stroke={INK}
        strokeLinecap="round"
        strokeLinejoin="round"
        strokeWidth={1.6}
      />
      {s.glasses > 0 ? (
        <G
          fill="none"
          opacity={n(Math.max(0, Math.min(1, s.glasses)))}
          stroke={INK}
          strokeWidth={1.2}>
          <Circle cx={n(cx - s.eyeGap)} cy={n(eyeY)} r={n(glassR)} />
          <Circle cx={n(cx + s.eyeGap)} cy={n(eyeY)} r={n(glassR)} />
          <Path
            d={`M${n(cx - s.eyeGap + glassR)} ${n(eyeY)}Q${cx} ${n(eyeY - 2)} ${n(cx + s.eyeGap - glassR)} ${n(eyeY)}`}
          />
        </G>
      ) : null}
    </Svg>
  );
}

const SLOT_COUNT = 5;
const COIN = 120;
const BEZEL = 164;
const TICKS = 60;

const TICK_LINES = Array.from({ length: TICKS }, (_, i) => {
  const a = (i / TICKS) * Math.PI * 2;
  const long = i % 5 === 0;
  const r1 = BEZEL / 2 - 3;
  const r0 = r1 - (long ? 7 : 4);
  const c = BEZEL / 2;
  return {
    key: i,
    long,
    x1: round2(c + Math.sin(a) * r0),
    y1: round2(c - Math.cos(a) * r0),
    x2: round2(c + Math.sin(a) * r1),
    y2: round2(c - Math.cos(a) * r1),
  };
});

const pad3 = (v: number) => String(((v % 1000) + 1000) % 1000).padStart(3, '0');

export interface AvatarPickerProps {
  initialVariant?: number;
  onChange?: (value: { variant: number; seed: string; avatarUrl: string; description: string }) => void;
}

const AVATAR_BASE_NAME = 'conversely';

export const AvatarPicker = React.memo(function AvatarPicker({
  initialVariant = 0,
  onChange,
}: AvatarPickerProps) {
  const [slots, setSlots] = useState(() =>
    Array.from({ length: SLOT_COUNT }, (_, i) => initialVariant + i * 7),
  );
  const [selected, setSelected] = useState(0);
  const coinRotate = useSharedValue(0);
  const bezelRotate = useSharedValue(0);
  const diceRotate = useSharedValue(0);

  const variant = slots[selected] ?? 0;
  const seed = avatarSeed(AVATAR_BASE_NAME, variant);
  const face = useMemo(() => createFace(seed), [seed]);

  useEffect(() => {
    onChange?.({
      variant,
      seed,
      avatarUrl: formatAvatarUrl(AVATAR_BASE_NAME, variant),
      description: face.description,
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [variant, seed]);

  const animateSpin = (degrees: number) => {
    coinRotate.value = withSequence(
      withTiming(90, { duration: 110, easing: Easing.in(Easing.cubic) }),
      withTiming(-90, { duration: 0 }),
      withSpring(0, { damping: 14, stiffness: 160 }),
    );
    bezelRotate.value = withSpring(bezelRotate.value + degrees / 10, {
      damping: 16,
      stiffness: 120,
    });
    diceRotate.value = withSpring(diceRotate.value + 90, {
      damping: 14,
      stiffness: 140,
    });
  };

  const handleShuffle = () => {
    const step = 3 + Math.floor(Math.random() * 5);
    const nextVariant = variant + step;
    playSound('snap');
    animateSpin(180);
    setSlots((prev) => prev.map((v, i) => (i === selected ? nextVariant : v)));
  };

  const handleTapCoin = () => {
    const nextVariant = variant + 1;
    playSound('snap');
    animateSpin(120);
    setSlots((prev) => prev.map((v, i) => (i === selected ? nextVariant : v)));
  };

  const handleSelectSlot = (index: number) => {
    if (index === selected) return;
    playSound('snap');
    animateSpin(90);
    setSelected(index);
  };

  const coinAnimatedStyle = useAnimatedStyle(() => ({
    transform: [{ perspective: 600 }, { rotateY: `${coinRotate.value}deg` }],
  }));

  const bezelAnimatedStyle = useAnimatedStyle(() => ({
    transform: [{ rotate: `${bezelRotate.value}deg` }],
  }));

  const diceAnimatedStyle = useAnimatedStyle(() => ({
    transform: [{ rotate: `${diceRotate.value}deg` }],
  }));

  return (
    <View style={styles.card}>
      <View style={styles.header}>
        <Text style={styles.title}>Pick your avatar</Text>
        <Text style={styles.description}>
          Tap the avatar to spin, shuffle, or choose one below.
        </Text>
      </View>

      <View style={styles.stage}>
        <View style={styles.bezelWrap}>
          <Animated.View style={[styles.bezelSvgWrap, bezelAnimatedStyle]}>
            <Svg width={BEZEL} height={BEZEL} viewBox={`0 0 ${BEZEL} ${BEZEL}`}>
              {TICK_LINES.map((t) => (
                <Line
                  key={t.key}
                  stroke={Colors.sageGrey}
                  strokeLinecap="round"
                  strokeOpacity={t.long ? 1 : 0.6}
                  strokeWidth={t.long ? 1.5 : 1}
                  x1={t.x1}
                  x2={t.x2}
                  y1={t.y1}
                  y2={t.y2}
                />
              ))}
            </Svg>
          </Animated.View>

          <View style={styles.indexMark} />

          <Pressable onPress={handleTapCoin} accessibilityRole="button" accessibilityLabel={`Selected avatar: ${face.description}. Tap to spin.`}>
            <Animated.View style={[styles.coin, coinAnimatedStyle]}>
              <FaceAvatar seed={seed} size={COIN} />
            </Animated.View>
          </Pressable>
        </View>
      </View>

      <View style={styles.toolbar}>
        <View style={styles.slotRow}>
          {slots.map((slotVariant, i) => {
            const isSelected = i === selected;
            const slotSeed = avatarSeed(AVATAR_BASE_NAME, slotVariant);
            return (
              <Pressable
                key={i}
                onPress={() => handleSelectSlot(i)}
                accessibilityRole="button"
                accessibilityState={{ selected: isSelected }}
                accessibilityLabel={`Avatar option ${i + 1}`}
                style={[styles.slot, isSelected && styles.slotSelected]}>
                {isSelected ? (
                  <View style={styles.slotDot} />
                ) : (
                  <View style={styles.slotAvatarWrap}>
                    <FaceAvatar seed={slotSeed} size={40} />
                  </View>
                )}
              </Pressable>
            );
          })}
        </View>

        <Pressable
          onPress={handleShuffle}
          accessibilityRole="button"
          accessibilityLabel="Shuffle avatar"
          style={({ pressed }) => [styles.shuffleBtn, pressed && styles.shufflePressed]}>
          <Animated.View style={diceAnimatedStyle}>
            <Dices size={18} color={Colors.olive} />
          </Animated.View>
        </Pressable>
      </View>
    </View>
  );
});

const styles = StyleSheet.create({
  card: {
    width: '100%',
    borderRadius: Radius.xl,
    borderWidth: 1,
    borderColor: Colors.sageGreyLight,
    backgroundColor: Colors.white,
    padding: Spacing.lg,
    ...Shadows.card,
  },
  header: {
    gap: 2,
  },
  title: {
    fontSize: 16,
    fontWeight: '600',
    color: Colors.charcoal,
    letterSpacing: -0.2,
  },
  description: {
    fontSize: 13,
    color: Colors.charcoalLight,
  },
  stage: {
    alignItems: 'center',
    marginTop: Spacing.md,
  },
  bezelWrap: {
    width: BEZEL,
    height: BEZEL,
    alignItems: 'center',
    justifyContent: 'center',
  },
  bezelSvgWrap: {
    position: 'absolute',
    top: 0,
    right: 0,
    bottom: 0,
    left: 0,
  },
  indexMark: {
    position: 'absolute',
    top: 0,
    width: 2.5,
    height: 12,
    borderRadius: Radius.full,
    backgroundColor: Colors.olive,
  },
  coin: {
    width: COIN,
    height: COIN,
    borderRadius: Radius.full,
    overflow: 'hidden',
    borderWidth: 2,
    borderColor: Colors.stone,
    backgroundColor: Colors.stone,
  },
  metaRow: {
    marginTop: Spacing.xs,
    flexDirection: 'row',
    alignItems: 'baseline',
    gap: Spacing.sm,
  },
  metaName: {
    maxWidth: 180,
    fontSize: 13,
    fontWeight: '600',
    color: Colors.charcoal,
  },
  metaNo: {
    fontSize: 12,
    fontVariant: ['tabular-nums'],
    color: Colors.charcoalLight,
  },
  toolbar: {
    marginTop: Spacing.lg,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: Spacing.sm,
  },
  slotRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: Spacing.sm,
  },
  slot: {
    width: 40,
    height: 40,
    borderRadius: Radius.full,
    alignItems: 'center',
    justifyContent: 'center',
    overflow: 'hidden',
  },
  slotSelected: {
    borderWidth: 1.5,
    borderStyle: 'dashed',
    borderColor: Colors.olive,
    backgroundColor: Colors.oliveSoft,
  },
  slotDot: {
    width: 7,
    height: 7,
    borderRadius: Radius.full,
    backgroundColor: Colors.olive,
  },
  slotAvatarWrap: {
    width: 40,
    height: 40,
    borderRadius: Radius.full,
    overflow: 'hidden',
    borderWidth: 1,
    borderColor: Colors.sageGreyLight,
  },
  shuffleBtn: {
    width: 40,
    height: 40,
    borderRadius: Radius.full,
    borderWidth: 1,
    borderColor: Colors.sageGrey,
    backgroundColor: Colors.offWhite,
    alignItems: 'center',
    justifyContent: 'center',
  },
  shufflePressed: {
    opacity: 0.75,
    backgroundColor: Colors.oliveSoft,
  },
});
