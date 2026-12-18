import { createSlice, type PayloadAction } from '@reduxjs/toolkit';
import { getStoredToken } from '@/lib/axios';

interface AuthState {
  /** The login token (JWT). null = logged out. */
  token: string | null;
}

const initialState: AuthState = { token: getStoredToken() };

/**
 * Only the token lives here. The user's details come from RTK Query (`useGetMeQuery`).
 * Saving to / clearing localStorage happens in store.ts when these actions run.
 */
const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    loggedIn(state, action: PayloadAction<string>) {
      state.token = action.payload;
    },
    loggedOut(state) {
      state.token = null;
    },
  },
});

export const { loggedIn, loggedOut } = authSlice.actions;
export const selectIsLoggedIn = (state: { auth: AuthState }) => state.auth.token !== null;
export default authSlice.reducer;
