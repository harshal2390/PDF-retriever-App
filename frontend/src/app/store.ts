import { configureStore, createListenerMiddleware } from '@reduxjs/toolkit';
import { useDispatch, useSelector } from 'react-redux';
import authReducer, { loggedIn, loggedOut } from '@/features/auth/authSlice';
import { clearToken, saveToken } from '@/lib/axios';
import { baseApi } from './api';

// Side effects of login/logout: keep localStorage in sync and clear cached data on logout.
const authListener = createListenerMiddleware();
authListener.startListening({
  actionCreator: loggedIn,
  effect: (action) => saveToken(action.payload),
});
authListener.startListening({
  actionCreator: loggedOut,
  effect: (_action, { dispatch }) => {
    clearToken();
    dispatch(baseApi.util.resetApiState());
  },
});

export const store = configureStore({
  reducer: {
    auth: authReducer,
    [baseApi.reducerPath]: baseApi.reducer,
  },
  middleware: (getDefaultMiddleware) =>
    getDefaultMiddleware().prepend(authListener.middleware).concat(baseApi.middleware),
});

export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;

/** Typed hooks: use these instead of plain useDispatch / useSelector. */
export const useAppDispatch = useDispatch.withTypes<AppDispatch>();
export const useAppSelector = useSelector.withTypes<RootState>();
