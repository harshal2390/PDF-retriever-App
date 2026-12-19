import { Loader2Icon } from 'lucide-react';
import { createBrowserRouter, Link, Navigate, Outlet, useLocation } from 'react-router';
import AppLayout from '@/components/AppLayout';
import { Button } from '@/components/ui/button';
import { useGetMeQuery } from '@/features/auth/authApi';
import AuthLayout from '@/features/auth/AuthLayout';
import { selectIsLoggedIn } from '@/features/auth/authSlice';
import LoginPage from '@/features/auth/LoginPage';
import RegisterPage from '@/features/auth/RegisterPage';
import ChatPage from '@/features/chats/ChatPage';
import DashboardPage from '@/features/dashboard/DashboardPage';
import LandingPage from '@/features/landing/LandingPage';
import SettingsPage from '@/features/settings/SettingsPage';
import { useAppSelector } from './store';

/**
 * Only for logged-in users. Without a token: go to /login (and come back here after).
 * With a token: load the user once before showing the page. If the token is expired,
 * the API answers 401, we log out, and this redirects to /login.
 */
function ProtectedRoute() {
  const isLoggedIn = useAppSelector(selectIsLoggedIn);
  const location = useLocation();
  const { isLoading, isError, refetch } = useGetMeQuery(undefined, { skip: !isLoggedIn });

  if (!isLoggedIn) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  if (isLoading) {
    return (
      <div className="flex min-h-svh items-center justify-center">
        <Loader2Icon className="size-6 animate-spin text-muted-foreground" />
      </div>
    );
  }
  if (isError) {
    return (
      <div className="flex min-h-svh flex-col items-center justify-center gap-3">
        <p className="text-muted-foreground">We couldn’t load your account.</p>
        <Button variant="outline" onClick={() => refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  return <Outlet />;
}

/** Only for logged-out users (login, register). Logged-in users go to where they were heading. */
function GuestRoute() {
  const isLoggedIn = useAppSelector(selectIsLoggedIn);
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from;

  return isLoggedIn ? <Navigate to={from ?? '/dashboard'} replace /> : <Outlet />;
}

function NotFoundPage() {
  return (
    <div className="flex min-h-svh flex-col items-center justify-center gap-3 p-6 text-center">
      <p className="text-sm font-medium text-primary">404</p>
      <h1 className="text-2xl font-semibold tracking-tight">Page not found</h1>
      <p className="text-muted-foreground">The page you’re looking for doesn’t exist.</p>
      <Button asChild className="mt-2">
        <Link to="/">Go home</Link>
      </Button>
    </div>
  );
}

export const router = createBrowserRouter([
  { path: '/', element: <LandingPage /> },
  {
    element: <GuestRoute />,
    children: [
      {
        element: <AuthLayout />,
        children: [
          { path: '/login', element: <LoginPage /> },
          { path: '/register', element: <RegisterPage /> },
        ],
      },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { path: '/dashboard', element: <DashboardPage /> },
          { path: '/chats/:chatId', element: <ChatPage /> },
          { path: '/settings', element: <SettingsPage /> },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]);
