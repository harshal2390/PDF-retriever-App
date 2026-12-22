import { Loader2Icon } from 'lucide-react';
import { lazy, Suspense, type ComponentType } from 'react';
import { createBrowserRouter, Link, Navigate, Outlet, useLocation } from 'react-router';
import { Button } from '@/components/ui/button';
import { useGetMeQuery } from '@/features/auth/authApi';
import { selectIsLoggedIn } from '@/features/auth/authSlice';
import { useAppSelector } from './store';

/** Shown while a page's code or the user's account is loading. */
function PageSpinner() {
  return (
    <div className="flex min-h-svh items-center justify-center">
      <Loader2Icon className="size-6 animate-spin text-muted-foreground" />
    </div>
  );
}

/**
 * Each page (and the two layouts) is downloaded only when it is first opened (React lazy),
 * so the landing page doesn't load the chat page, Markdown or the sidebar. Vite puts each in
 * its own file. The spinner shows during that first download.
 */
function lazyPage(load: () => Promise<{ default: ComponentType }>) {
  const Page = lazy(load);
  return (
    <Suspense fallback={<PageSpinner />}>
      <Page />
    </Suspense>
  );
}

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
  if (isLoading) return <PageSpinner />;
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
  { path: '/', element: lazyPage(() => import('@/features/landing/LandingPage')) },
  {
    element: <GuestRoute />,
    children: [
      {
        element: lazyPage(() => import('@/features/auth/AuthLayout')),
        children: [
          { path: '/login', element: lazyPage(() => import('@/features/auth/LoginPage')) },
          { path: '/register', element: lazyPage(() => import('@/features/auth/RegisterPage')) },
        ],
      },
    ],
  },
  {
    element: <ProtectedRoute />,
    children: [
      {
        element: lazyPage(() => import('@/components/AppLayout')),
        children: [
          {
            path: '/dashboard',
            element: lazyPage(() => import('@/features/dashboard/DashboardPage')),
          },
          { path: '/chats/:chatId', element: lazyPage(() => import('@/features/chats/ChatPage')) },
          {
            path: '/settings',
            element: lazyPage(() => import('@/features/settings/SettingsPage')),
          },
        ],
      },
    ],
  },
  { path: '*', element: <NotFoundPage /> },
]);
