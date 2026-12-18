import { baseApi } from '@/app/api';

export interface User {
  id: string;
  name: string;
  email: string;
  created_at: string;
}

export interface AuthResponse {
  token: string;
  user: User;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password: string;
}

export type LoginRequest = Pick<RegisterRequest, 'email' | 'password'>;

export const authApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    register: build.mutation<AuthResponse, RegisterRequest>({
      query: (data) => ({ url: '/auth/register', method: 'POST', data }),
    }),
    login: build.mutation<AuthResponse, LoginRequest>({
      query: (data) => ({ url: '/auth/login', method: 'POST', data }),
    }),
    getMe: build.query<User, void>({
      query: () => ({ url: '/auth/me' }),
      providesTags: ['Me'],
    }),
  }),
});

export const { useRegisterMutation, useLoginMutation, useGetMeQuery } = authApi;
