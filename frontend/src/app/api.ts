import { createApi, type BaseQueryFn } from '@reduxjs/toolkit/query/react';
import type { AxiosRequestConfig } from 'axios';
import { toast } from 'sonner';
import { loggedOut } from '@/features/auth/authSlice';
import { api, getStoredToken, toApiError, type ApiError } from '@/lib/axios';

/**
 * Lets RTK Query send its requests through our axios instance
 * ("axiosBaseQuery" pattern from the Redux Toolkit docs).
 * A 401 while logged in means the token expired or the account is gone, so we log out
 * and say why. The toast id shows it once, even when several requests fail together.
 */
const axiosBaseQuery: BaseQueryFn<AxiosRequestConfig, unknown, ApiError> = async (
  config,
  { dispatch },
) => {
  try {
    const { data } = await api.request(config);
    return { data };
  } catch (error) {
    const apiError = toApiError(error);
    if (apiError.status === 401 && getStoredToken()) {
      dispatch(loggedOut());
      toast.error(apiError.message, { id: 'logged-out' });
    }
    return { error: apiError };
  }
};

/** The single RTK Query API. Each feature adds endpoints with `baseApi.injectEndpoints`. */
export const baseApi = createApi({
  reducerPath: 'api',
  baseQuery: axiosBaseQuery,
  // 'ChatList' = the sidebar list; 'Chat' (by id) = one chat page with its documents.
  tagTypes: ['Me', 'ChatList', 'Chat'],
  endpoints: () => ({}),
});
