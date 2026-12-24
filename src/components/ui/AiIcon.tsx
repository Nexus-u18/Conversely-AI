import React from 'react';
import Svg, { Line } from 'react-native-svg';

import { Colors } from '@/constants/colors';

interface AiIconProps {
  size?: number;
  color?: string;
  strokeWidth?: number;
}

/**
 * 7-bar audio waveform icon used across the app for AI Voice Assistant.
 */
export function AiIcon({
  size = 20,
  color = Colors.olive,
  strokeWidth = 2.4,
}: AiIconProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
      <Line x1="3" y1="9.5" x2="3" y2="14.5" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" />
      <Line x1="6" y1="5" x2="6" y2="19" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" />
      <Line x1="9" y1="7.5" x2="9" y2="16.5" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" />
      <Line x1="12" y1="2.5" x2="12" y2="21.5" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" />
      <Line x1="15" y1="7.5" x2="15" y2="16.5" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" />
      <Line x1="18" y1="5" x2="18" y2="19" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" />
      <Line x1="21" y1="9.5" x2="21" y2="14.5" stroke={color} strokeWidth={strokeWidth} strokeLinecap="round" />
    </Svg>
  );
}
