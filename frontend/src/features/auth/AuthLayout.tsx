import { FileText } from 'lucide-react';
import { Outlet } from 'react-router';

/** Centered layout for /login and /register. The page renders inside <Outlet />. */
export default function AuthLayout() {
  return (
    <main className="flex min-h-svh items-center justify-center bg-muted/40 p-4">
      <div className="w-full max-w-sm rounded-2xl border bg-card p-8 shadow-sm">
        <div className="mb-6 flex items-center gap-2">
          <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <FileText className="size-4" />
          </div>
          <span className="font-semibold tracking-tight">DocuMind AI</span>
        </div>
        <Outlet />
      </div>
    </main>
  );
}
