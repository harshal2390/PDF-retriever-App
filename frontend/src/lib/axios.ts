import axios, { isAxiosError } from 'axios';

const TOKEN_STORAGE_KEY = 'documind.accessToken';

export const getStoredToken = () => localStorage.getItem(TOKEN_STORAGE_KEY);
export const saveToken = (token: string) => localStorage.setItem(TOKEN_STORAGE_KEY, token);
export const clearToken = () => localStorage.removeItem(TOKEN_STORAGE_KEY);

/**
 * The one axios instance for every backend call.
 * The browser calls the API's full address directly; the backend's CORS setting
 * allows only our frontend's address (FRONTEND_URL in backend/.env).
 */
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api',
  timeout: 30_000,
});

// Attach the login token to every request.
api.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

/** A backend error in one simple shape: status, a readable message and per-field messages. */
export interface ApiError {
  status?: number;
  message: string;
  fieldErrors: Record<string, string>;
}

/** The backend's error body (D-014): {"detail": "...", "fields"?: {"email": "..."}} */
interface ErrorBody {
  detail?: string;
  fields?: Record<string, string>;
}

/** Converts anything a request throws into an ApiError. */
export function toApiError(error: unknown): ApiError {
  // RTK Query's errors were already converted in app/api.ts. Converting them again would
  // replace the backend's message with the general one below.
  if (typeof error === 'object' && error !== null && 'fieldErrors' in error) {
    return error as ApiError;
  }
  if (!isAxiosError<ErrorBody>(error)) {
    return { message: 'Something went wrong. Please try again.', fieldErrors: {} };
  }
  if (!error.response) {
    return {
      message: 'Cannot reach the server. Check your connection and try again.',
      fieldErrors: {},
    };
  }

  return {
    status: error.response.status,
    message: error.response.data?.detail ?? 'Something went wrong. Please try again.',
    fieldErrors: error.response.data?.fields ?? {},
  };
}
