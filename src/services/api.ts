import type {
  AcceptCallResponse,
  ApiResult,
  AuthSession,
  CallRecord,
  CallSummaryRecord,
  CallTokenRequest,
  CallTokenResponse,
  NotificationPreferences,
  PrivacySettings,
  UserProfile,
  UserSearchResult,
} from '@/types';

/**
 * Backend API base URL.
 * Configure via EXPO_PUBLIC_API_URL in your environment.
 * When unset, all service calls honestly report an UNCONFIGURED state
 * rather than fabricating mock data or fake connections.
 */
const API_BASE_URL = process.env.EXPO_PUBLIC_API_URL?.replace(/\/+$/, '') ?? '';

export function isBackendConfigured(): boolean {
  return API_BASE_URL.length > 0;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  accessToken?: string | null,
): Promise<ApiResult<T>> {
  if (!isBackendConfigured()) {
    return {
      ok: false,
      error: {
        code: 'UNCONFIGURED',
        message: 'Backend service is not configured yet. Connect EXPO_PUBLIC_API_URL to enable live data.',
      },
    };
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), path.startsWith('/calls/') && options.method === 'POST' ? 15000 : 5000);

  try {
    const headers: Record<string, string> = {
      'Content-Type': 'application/json',
      ...(options.headers as Record<string, string> | undefined),
    };

    if (accessToken) {
      headers.Authorization = `Bearer ${accessToken}`;
    }

    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      signal: controller.signal,
    });

    if (response.status === 401) {
      return {
        ok: false,
        error: { code: 'UNAUTHORIZED', message: 'Your session has expired. Please sign in again.' },
      };
    }

    if (response.status === 404) {
      return {
        ok: false,
        error: { code: 'NOT_FOUND', message: 'The requested resource was not found.' },
      };
    }

    if (!response.ok) {
      const text = await response.text().catch(() => '');
      return {
        ok: false,
        error: {
          code: 'SERVER',
          message: text || `Request failed with status ${response.status}.`,
        },
      };
    }

    const data = (await response.json()) as T;
    return { ok: true, data };
  } catch (err) {
    const isTimeout = err instanceof Error && err.name === 'AbortError';
    return {
      ok: false,
      error: {
        code: 'NETWORK',
        message: isTimeout
          ? `Server at ${API_BASE_URL} did not respond in time. Make sure the backend is running and reachable.`
          : 'Unable to reach the server. Check your internet connection and try again.',
      },
    };
  } finally {
    clearTimeout(timeoutId);
  }
}

export const authService = {
  async requestOtp(phoneNumber: string): Promise<ApiResult<{ challengeId: string }>> {
    return request<{ challengeId: string }>('/auth/otp/request', {
      method: 'POST',
      body: JSON.stringify({ phoneNumber }),
    });
  },

  async verifyOtp(
    phoneNumber: string,
    code: string,
    challengeId?: string,
  ): Promise<ApiResult<AuthSession>> {
    return request<AuthSession>('/auth/otp/verify', {
      method: 'POST',
      body: JSON.stringify({ phoneNumber, code, challengeId }),
    });
  },

  async logout(accessToken?: string | null): Promise<ApiResult<{ success: boolean }>> {
    return request<{ success: boolean }>('/auth/logout', { method: 'POST' }, accessToken);
  },
};

export const userService = {
  async searchByPhone(
    phoneNumber: string,
    accessToken?: string | null,
  ): Promise<ApiResult<UserSearchResult>> {
    const query = encodeURIComponent(phoneNumber.trim());
    return request<UserSearchResult>(`/users/search?phone=${query}`, {}, accessToken);
  },

  async getById(id: string, accessToken?: string | null): Promise<ApiResult<UserProfile>> {
    return request<UserProfile>(`/users/${encodeURIComponent(id)}`, {}, accessToken);
  },

  async updateProfile(
    payload: { displayName?: string; bio?: string },
    accessToken?: string | null,
  ): Promise<ApiResult<UserProfile>> {
    return request<UserProfile>(
      '/users/me',
      { method: 'PATCH', body: JSON.stringify(payload) },
      accessToken,
    );
  },
};

export const callService = {
  async getCall(callId: string, accessToken?: string | null): Promise<ApiResult<CallRecord>> {
    return request<CallRecord>(`/calls/${encodeURIComponent(callId)}`, {}, accessToken);
  },

  async getHistory(accessToken?: string | null): Promise<ApiResult<CallRecord[]>> {
    return request<CallRecord[]>('/calls', {}, accessToken);
  },

  async getIncoming(accessToken?: string | null): Promise<ApiResult<CallRecord[]>> {
    return request<CallRecord[]>('/calls/incoming', {}, accessToken);
  },

  async createCallToken(
    payload: CallTokenRequest,
    accessToken?: string | null,
  ): Promise<ApiResult<CallTokenResponse>> {
    return request<CallTokenResponse>(
      '/calls/token',
      { method: 'POST', body: JSON.stringify(payload) },
      accessToken,
    );
  },

  async acceptCall(
    callId: string,
    accessToken?: string | null,
  ): Promise<ApiResult<AcceptCallResponse>> {
    return request<AcceptCallResponse>(
      `/calls/${encodeURIComponent(callId)}/accept`,
      { method: 'POST' },
      accessToken,
    );
  },

  async rejectCall(
    callId: string,
    accessToken?: string | null,
  ): Promise<ApiResult<{ ok: boolean; callId: string; status: string }>> {
    return request(
      `/calls/${encodeURIComponent(callId)}/reject`,
      { method: 'POST' },
      accessToken,
    );
  },

  async cancelCall(
    callId: string,
    accessToken?: string | null,
  ): Promise<ApiResult<{ ok: boolean; callId: string; status: string }>> {
    return request(
      `/calls/${encodeURIComponent(callId)}/cancel`,
      { method: 'POST' },
      accessToken,
    );
  },

  async endCall(
    callId: string,
    accessToken?: string | null,
  ): Promise<ApiResult<{ ok: boolean; callId: string; status: string; durationSeconds?: number | null }>> {
    return request(
      `/calls/${encodeURIComponent(callId)}/end`,
      { method: 'POST' },
      accessToken,
    );
  },

  async getSummary(
    callId: string,
    accessToken?: string | null,
  ): Promise<ApiResult<CallSummaryRecord>> {
    return request<CallSummaryRecord>(
      `/calls/${encodeURIComponent(callId)}/summary`,
      {},
      accessToken,
    );
  },
};

export const settingsService = {
  async getNotifications(
    accessToken?: string | null,
  ): Promise<ApiResult<NotificationPreferences>> {
    return request<NotificationPreferences>('/settings/notifications', {}, accessToken);
  },

  async updateNotifications(
    prefs: Partial<NotificationPreferences>,
    accessToken?: string | null,
  ): Promise<ApiResult<NotificationPreferences>> {
    return request<NotificationPreferences>(
      '/settings/notifications',
      { method: 'PATCH', body: JSON.stringify(prefs) },
      accessToken,
    );
  },

  async getPrivacy(accessToken?: string | null): Promise<ApiResult<PrivacySettings>> {
    return request<PrivacySettings>('/settings/privacy', {}, accessToken);
  },

  async updatePrivacy(
    settings: Partial<PrivacySettings>,
    accessToken?: string | null,
  ): Promise<ApiResult<PrivacySettings>> {
    return request<PrivacySettings>(
      '/settings/privacy',
      { method: 'PATCH', body: JSON.stringify(settings) },
      accessToken,
    );
  },
};
