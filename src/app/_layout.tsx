import '@/utils/registerLiveKit';
import { router, Stack, usePathname } from 'expo-router';
import * as SplashScreen from 'expo-splash-screen';
import { StatusBar } from 'expo-status-bar';
import React, { useEffect, useRef } from 'react';
import { GestureHandlerRootView } from 'react-native-gesture-handler';
import { SafeAreaProvider } from 'react-native-safe-area-context';

import { IncomingCallBanner } from '@/components/IncomingCallBanner';
import { Colors } from '@/constants/colors';
import { AuthProvider, useAuth } from '@/contexts/AuthContext';

SplashScreen.preventAutoHideAsync();

function RootNavigator() {
  const { isAuthenticated, isLoading } = useAuth();
  const pathname = usePathname();
  const hasRedirectedRef = useRef(false);

  useEffect(() => {
    if (isLoading) return;
    const onWelcome = pathname === '/welcome' || pathname === '/(auth)/welcome';
    if (isAuthenticated) {
      hasRedirectedRef.current = true;
      if (onWelcome) {
        router.replace('/(tabs)');
      }
      return;
    }
    // Redirect unauthenticated users from root (/) to Welcome ONCE on initial mount
    // so "Get started" (/phone), "Explore app first" (/), and direct deep links
    // (/contacts, /setup-profile, /settings/*, etc.) all load without bouncing back.
    if (!hasRedirectedRef.current) {
      hasRedirectedRef.current = true;
      if (pathname === '/') {
        router.replace('/(auth)/welcome');
      }
    }
  }, [isAuthenticated, isLoading, pathname]);

  return (
    <Stack
      screenOptions={{
        headerShown: false,
        contentStyle: { backgroundColor: Colors.offWhite },
        animation: 'slide_from_right',
      }}>
      <Stack.Screen name="(auth)" options={{ animation: 'fade' }} />
      <Stack.Screen name="(tabs)" />
      <Stack.Screen name="search" />
      <Stack.Screen name="user/[id]" />
      <Stack.Screen name="pre-call" />
      <Stack.Screen
        name="call/live"
        options={{
          presentation: 'fullScreenModal',
          animation: 'fade',
        }}
      />
      <Stack.Screen name="ai-assistant" />
      <Stack.Screen name="settings/[section]" />
    </Stack>
  );
}

export default function RootLayout() {
  useEffect(() => {
    SplashScreen.hideAsync().catch(() => {});
  }, []);

  return (
    <GestureHandlerRootView style={{ flex: 1 }}>
      <SafeAreaProvider>
        <AuthProvider>
          <StatusBar style="dark" />
          <RootNavigator />
          <IncomingCallBanner />
        </AuthProvider>
      </SafeAreaProvider>
    </GestureHandlerRootView>
  );
}
