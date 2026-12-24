/**
 * Native (Android/iOS) WebRTC polyfill initialization for LiveKit.
 * Wrapped defensively so standard Expo Go does not crash at import time
 * before a custom development build is compiled.
 */
let initialized = false;

export function ensureLiveKitGlobals(): void {
  if (initialized) return;
  try {
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    const livekitRN = require('@livekit/react-native');
    if (typeof livekitRN?.registerGlobals === 'function') {
      livekitRN.registerGlobals();
      initialized = true;
    }
  } catch {
    // Expected when opened inside Expo Go instead of an Expo development build.
  }
}

ensureLiveKitGlobals();
