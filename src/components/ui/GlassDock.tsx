import { Home, Phone, User, Users } from 'lucide-react-native';
import React, { useEffect } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import Animated, {
  Easing,
  useAnimatedStyle,
  useSharedValue,
  withSpring,
  withTiming,
} from 'react-native-reanimated';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Colors, Shadows } from '@/constants/colors';

type DockRouteName = 'index' | 'calls' | 'contacts' | 'profile';

interface DockMeta {
  label: string;
  Icon: typeof Home;
}

const ROUTE_META: Record<DockRouteName, DockMeta> = {
  index: { label: 'Home', Icon: Home },
  calls: { label: 'Calls', Icon: Phone },
  contacts: { label: 'Contacts', Icon: Users },
  profile: { label: 'Profile', Icon: User },
};

const SLOT_W = 76;
const DOCK_PAD_X = 6;
const PILL_SPRING = { damping: 20, stiffness: 260, mass: 0.75 };
const ICON_SPRING = { damping: 16, stiffness: 300, mass: 0.6 };

interface TabBarProps {
  state: {
    index: number;
    routes: { key: string; name: string }[];
  };
  emitter: {
    emit: (event: { type: 'tabPress'; target?: string; canPreventDefault: true }) => {
      defaultPrevented: boolean;
    };
  };
  navigateToTab: (routeKey: string) => void;
}

function DockItem({
  label,
  Icon,
  active,
  onPress,
}: {
  label: string;
  Icon: typeof Home;
  active: boolean;
  onPress: () => void;
}) {
  const iconY = useSharedValue(active ? -3 : 0);
  const iconScale = useSharedValue(active ? 1.06 : 1);
  const labelOpacity = useSharedValue(active ? 1 : 0.6);
  const pressScale = useSharedValue(1);

  useEffect(() => {
    iconY.value = withSpring(active ? -2 : 0, ICON_SPRING);
    iconScale.value = withSpring(active ? 1.08 : 1, ICON_SPRING);
    labelOpacity.value = withTiming(active ? 1 : 0.62, {
      duration: 180,
      easing: Easing.out(Easing.cubic),
    });
  }, [active, iconY, iconScale, labelOpacity]);

  const itemStyle = useAnimatedStyle(() => ({
    transform: [{ scale: pressScale.value }],
  }));

  const iconStyle = useAnimatedStyle(() => ({
    transform: [{ translateY: iconY.value }, { scale: iconScale.value }],
  }));

  const labelStyle = useAnimatedStyle(() => ({
    opacity: labelOpacity.value,
  }));

  return (
    <Pressable
      onPress={onPress}
      onPressIn={() => {
        pressScale.value = withSpring(0.92, { damping: 18, stiffness: 420 });
      }}
      onPressOut={() => {
        pressScale.value = withSpring(1, ICON_SPRING);
      }}
      accessibilityRole="tab"
      accessibilityLabel={label}
      accessibilityState={{ selected: active }}
      style={styles.item}>
      <Animated.View style={[styles.itemInner, itemStyle]}>
        <Animated.View style={iconStyle}>
          <Icon
            size={20}
            strokeWidth={active ? 2.2 : 1.85}
            color={active ? Colors.olive : Colors.charcoalLight}
          />
        </Animated.View>
        <Animated.Text
          numberOfLines={1}
          style={[
            styles.label,
            active && styles.labelActive,
            labelStyle,
          ]}>
          {label}
        </Animated.Text>
      </Animated.View>
    </Pressable>
  );
}

export function GlassDock({ state, emitter, navigateToTab }: TabBarProps) {
  const insets = useSafeAreaInsets();
  const routes = state.routes.filter(
    (r): r is { key: string; name: DockRouteName } => r.name in ROUTE_META,
  );

  const activeRouteKey = state.routes[state.index]?.key;
  const activeIdx = Math.max(
    0,
    routes.findIndex((r) => r.key === activeRouteKey),
  );

  const indicatorX = useSharedValue(activeIdx * SLOT_W);
  const mountScale = useSharedValue(0.94);
  const mountOpacity = useSharedValue(0);

  useEffect(() => {
    mountScale.value = withSpring(1, PILL_SPRING);
    mountOpacity.value = withTiming(1, { duration: 220 });
  }, [mountScale, mountOpacity]);

  useEffect(() => {
    indicatorX.value = withSpring(activeIdx * SLOT_W, PILL_SPRING);
  }, [activeIdx, indicatorX]);

  const dockStyle = useAnimatedStyle(() => ({
    opacity: mountOpacity.value,
    transform: [{ scale: mountScale.value }],
  }));

  const pillStyle = useAnimatedStyle(() => ({
    transform: [{ translateX: indicatorX.value }],
  }));

  return (
    <View
      pointerEvents="box-none"
      style={[
        styles.outer,
        { paddingBottom: Math.max(insets.bottom, 12) },
      ]}>
      <Animated.View style={[styles.dock, dockStyle]}>
        {/* Single GPU-accelerated sliding pill indicator */}
        <Animated.View
          pointerEvents="none"
          style={[styles.activePill, pillStyle]}
        />

        {routes.map((route) => {
          const meta = ROUTE_META[route.name];
          const isFocused = route.key === activeRouteKey;

          const onPress = () => {
            const event = emitter.emit({
              type: 'tabPress',
              target: route.key,
              canPreventDefault: true,
            });
            if (!isFocused && !event.defaultPrevented) {
              navigateToTab(route.key);
            }
          };

          return (
            <DockItem
              key={route.key}
              label={meta.label}
              Icon={meta.Icon}
              active={isFocused}
              onPress={onPress}
            />
          );
        })}
      </Animated.View>
    </View>
  );
}

const styles = StyleSheet.create({
  outer: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    alignItems: 'center',
    justifyContent: 'center',
  },
  dock: {
    flexDirection: 'row',
    alignItems: 'center',
    height: 60,
    paddingHorizontal: DOCK_PAD_X,
    borderRadius: 999,
    backgroundColor: Colors.white,
    borderWidth: 1,
    borderColor: Colors.sageGreyLight,
    ...Shadows.elevated,
  },
  activePill: {
    position: 'absolute',
    left: DOCK_PAD_X,
    top: 6,
    bottom: 6,
    width: SLOT_W,
    borderRadius: 999,
    backgroundColor: Colors.oliveSoft,
  },
  item: {
    width: SLOT_W,
    height: 48,
    alignItems: 'center',
    justifyContent: 'center',
  },
  itemInner: {
    alignItems: 'center',
    justifyContent: 'center',
    gap: 2,
  },
  label: {
    fontSize: 10.5,
    fontWeight: '500',
    color: Colors.charcoalLight,
    letterSpacing: -0.1,
  },
  labelActive: {
    color: Colors.olive,
    fontWeight: '600',
  },
});
