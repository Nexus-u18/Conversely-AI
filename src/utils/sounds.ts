import { createAudioPlayer, type AudioPlayer } from 'expo-audio';
import { Platform } from 'react-native';

export type SoundName = 'key' | 'tap' | 'snap' | 'success' | 'remove' | 'error';

type Tone = readonly [startHz: number, endHz: number, durationSec: number, volume: number, delaySec?: number];

// [start Hz, end Hz, seconds, volume, delay]
const SOUNDS: Record<SoundName, readonly Tone[]> = {
  key: [[1800, 900, 0.025, 0.08]],
  tap: [[660, 440, 0.05, 0.12]],
  snap: [[900, 700, 0.03, 0.1]],
  success: [
    [523, 523, 0.1, 0.14],
    [784, 784, 0.16, 0.14, 0.08],
  ],
  remove: [[330, 160, 0.16, 0.14]],
  error: [[180, 140, 0.18, 0.16]],
};

const SOUND_ASSETS: Record<SoundName, number> = {
  key: require('../../assets/sounds/key.wav'),
  tap: require('../../assets/sounds/tap.wav'),
  snap: require('../../assets/sounds/snap.wav'),
  success: require('../../assets/sounds/success.wav'),
  remove: require('../../assets/sounds/remove.wav'),
  error: require('../../assets/sounds/error.wav'),
};

let audioCtx: AudioContext | null = null;
const players: Partial<Record<SoundName, AudioPlayer>> = {};
let soundEnabled = true;

export function setSoundEnabled(enabled: boolean): void {
  soundEnabled = enabled;
}

function playWebSound(name: SoundName): void {
  const globalObj = globalThis as typeof globalThis & {
    AudioContext?: typeof AudioContext;
    webkitAudioContext?: typeof AudioContext;
  };
  const AudioCtor = globalObj.AudioContext || globalObj.webkitAudioContext;
  if (!AudioCtor) return;

  try {
    audioCtx ||= new AudioCtor();
    if (audioCtx.state === 'suspended') {
      void audioCtx.resume();
    }

    for (const [startHz, endHz, duration, volume, delay = 0] of SOUNDS[name]) {
      const t = audioCtx.currentTime + delay;
      const osc = audioCtx.createOscillator();
      const gain = audioCtx.createGain();
      osc.frequency.setValueAtTime(startHz, t);
      osc.frequency.exponentialRampToValueAtTime(endHz, t + duration);
      gain.gain.setValueAtTime(volume, t);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + duration);
      osc.connect(gain).connect(audioCtx.destination);
      osc.start(t);
      osc.stop(t + duration);
    }
  } catch {
    // Ignore audio errors when autoplay/audio context is blocked.
  }
}

function playNativeSound(name: SoundName): void {
  try {
    let player = players[name];
    if (!player) {
      player = createAudioPlayer(SOUND_ASSETS[name]);
      players[name] = player;
    }
    void player.seekTo(0);
    player.play();
  } catch {
    // Ignore playback errors on simulator/device without audio output.
  }
}

export function playSound(name: SoundName): void {
  if (!soundEnabled) return;
  if (Platform.OS === 'web') {
    playWebSound(name);
    return;
  }
  playNativeSound(name);
}
