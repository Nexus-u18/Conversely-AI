import React, { createContext, useCallback, useContext, useMemo, useState } from 'react';

import { authService } from '@/services/api';
import type { ApiResult, AuthSession, UserProfile } from '@/types';

interface AuthContextValue {
  session: AuthSession | null;
  user: UserProfile | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  pendingPhone: string | null;
  pendingChallengeId: string | null;
  keepSignedIn: boolean;
  setKeepSignedIn: (value: boolean) => void;
  requestOtp: (phoneNumber: string) => Promise<ApiResult<{ challengeId: string }>>;
  verifyOtp: (code: string) => Promise<ApiResult<AuthSession>>;
  updateUser: (patch: Partial<UserProfile>) => void;
  logout: () => Promise<void>;
  clearPendingPhone: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<AuthSession | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [pendingPhone, setPendingPhone] = useState<string | null>(null);
  const [pendingChallengeId, setPendingChallengeId] = useState<string | null>(null);
  const [keepSignedIn, setKeepSignedIn] = useState(true);

  const requestOtp = useCallback(async (phoneNumber: string) => {
    setIsLoading(true);
    setPendingPhone(phoneNumber);
    try {
      const result = await authService.requestOtp(phoneNumber);
      if (result.ok) {
        setPendingChallengeId(result.data.challengeId);
      }
      return result;
    } finally {
      setIsLoading(false);
    }
  }, []);

  const verifyOtp = useCallback(
    async (code: string) => {
      if (!pendingPhone) {
        return {
          ok: false as const,
          error: {
            code: 'VALIDATION' as const,
            message: 'Please enter your mobile number first.',
          },
        };
      }
      setIsLoading(true);
      try {
        const result = await authService.verifyOtp(
          pendingPhone,
          code,
          pendingChallengeId ?? undefined,
        );
        if (result.ok) {
          setSession(result.data);
          setPendingChallengeId(null);
        }
        return result;
      } finally {
        setIsLoading(false);
      }
    },
    [pendingPhone, pendingChallengeId],
  );

  const logout = useCallback(async () => {
    setIsLoading(true);
    try {
      if (session?.accessToken) {
        await authService.logout(session.accessToken);
      }
    } finally {
      setSession(null);
      setPendingPhone(null);
      setPendingChallengeId(null);
      setIsLoading(false);
    }
  }, [session?.accessToken]);

  const updateUser = useCallback((patch: Partial<UserProfile>) => {
    setSession((prev) => {
      if (prev) {
        return { ...prev, user: { ...prev.user, ...patch } };
      }
      return {
        accessToken: 'local-preview',
        user: {
          id: 'local-user',
          phoneNumber: pendingPhone ?? '',
          isRegistered: true,
          ...patch,
        },
      };
    });
  }, [pendingPhone]);

  const clearPendingPhone = useCallback(() => {
    setPendingPhone(null);
    setPendingChallengeId(null);
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      session,
      user: session?.user ?? null,
      isAuthenticated: Boolean(session?.accessToken),
      isLoading,
      pendingPhone,
      pendingChallengeId,
      keepSignedIn,
      setKeepSignedIn,
      requestOtp,
      verifyOtp,
      updateUser,
      logout,
      clearPendingPhone,
    }),
    [session, isLoading, pendingPhone, pendingChallengeId, keepSignedIn, requestOtp, verifyOtp, updateUser, logout, clearPendingPhone],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return ctx;
}
