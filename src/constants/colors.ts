/**
 * Olive & Stone Design System Tokens
 *
 * Finalized palette:
 * - Olive:     #59634A (Primary accent, CTAs, active indicators)
 * - Charcoal:  #343A32 (Primary text, dark surfaces like live call)
 * - Sage Grey: #C4C6B4 (Borders, muted accents, inactive icons)
 * - Stone:     #E8E5D9 (Secondary surfaces, chips, subtle dividers)
 * - Off White: #F5F4EF (App canvas background)
 * - White:     #FFFFFF (Cards, elevated surfaces, input fields)
 */

export const Colors = {
  olive: '#59634A',
  oliveDark: '#47503A',
  oliveSoft: '#ECEEE8',
  charcoal: '#343A32',
  charcoalLight: '#5C6358',
  sageGrey: '#C4C6B4',
  sageGreyLight: '#DEDFD3',
  stone: '#E8E5D9',
  stoneDark: '#D8D4C4',
  offWhite: '#F5F4EF',
  white: '#FFFFFF',

  // Semantic muted tones aligned with Olive & Stone
  error: '#9E4A42',
  errorSoft: '#F6EAE8',
  warning: '#9A7B3C',
  warningSoft: '#F5EFE1',
  success: '#4E6B48',
  successSoft: '#E9F0E7',
  overlay: 'rgba(52, 58, 50, 0.45)',
} as const;

export const Spacing = {
  xs: 4,
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  xxxl: 32,
} as const;

export const Radius = {
  sm: 8,
  md: 12,
  lg: 16,
  xl: 20,
  xxl: 24,
  full: 9999,
} as const;

export const Shadows = {
  card: {
    shadowColor: '#000000',
    shadowOffset: { width: 2, height: 4 },
    shadowOpacity: 0.08,
    shadowRadius: 12,
    elevation: 3,
    boxShadow: '2px 4px 12px rgba(0, 0, 0, 0.08)',
  },
  cardHover: {
    shadowColor: '#000000',
    shadowOffset: { width: 2, height: 4 },
    shadowOpacity: 0.08,
    shadowRadius: 16,
    elevation: 4,
    boxShadow: '2px 4px 16px rgba(0, 0, 0, 0.08)',
  },
  elevated: {
    shadowColor: '#000000',
    shadowOffset: { width: 2, height: 4 },
    shadowOpacity: 0.1,
    shadowRadius: 16,
    elevation: 4,
    boxShadow: '2px 4px 16px rgba(0, 0, 0, 0.1)',
  },
} as const;

export const Typography = {
  display: {
    fontSize: 30,
    lineHeight: 36,
    fontWeight: '700' as const,
    letterSpacing: -0.6,
    color: Colors.charcoal,
  },
  title: {
    fontSize: 22,
    lineHeight: 28,
    fontWeight: '600' as const,
    letterSpacing: -0.3,
    color: Colors.charcoal,
  },
  heading: {
    fontSize: 18,
    lineHeight: 24,
    fontWeight: '600' as const,
    letterSpacing: -0.2,
    color: Colors.charcoal,
  },
  body: {
    fontSize: 15,
    lineHeight: 22,
    fontWeight: '400' as const,
    color: Colors.charcoal,
  },
  bodyMedium: {
    fontSize: 15,
    lineHeight: 22,
    fontWeight: '500' as const,
    color: Colors.charcoal,
  },
  caption: {
    fontSize: 13,
    lineHeight: 18,
    fontWeight: '400' as const,
    color: Colors.charcoalLight,
  },
  micro: {
    fontSize: 11,
    lineHeight: 14,
    fontWeight: '600' as const,
    letterSpacing: 0.4,
    textTransform: 'uppercase' as const,
    color: Colors.charcoalLight,
  },
} as const;
