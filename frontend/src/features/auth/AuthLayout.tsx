import { Outlet } from 'react-router';
import { Logo } from '@/components/shared';

/** Centered layout for /login and /register. The page renders inside <Outlet />. */
export default function AuthLayout() {
  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/40 p-4">
      <div className="w-full max-w-sm rounded-2xl border bg-card p-8 shadow-sm">
        <div className="mb-6">
          <Logo />
        </div>
        <Outlet />
      </div>
    </main>
  );
}
