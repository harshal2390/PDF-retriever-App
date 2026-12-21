import { FileTextIcon, MoonIcon, SunIcon } from 'lucide-react';
import { useTheme } from 'next-themes';
import { Link } from 'react-router';
import { Button } from '@/components/ui/button';
import { cn } from '@/lib/utils';

/** Small pieces used on several pages: the logo and the theme switch. */

/** DocuMind logo. `iconOnly` hides the name (collapsed sidebar). */
export function Logo({ to = '/', iconOnly = false }: { to?: string; iconOnly?: boolean }) {
  return (
    <Link to={to} className="flex items-center gap-2" aria-label="DocuMind AI home">
      <span className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
        <FileTextIcon className="size-4" />
      </span>
      <span className={cn('font-semibold tracking-tight', iconOnly && 'sr-only')}>DocuMind AI</span>
    </Link>
  );
}

/** One click switches light ↔ dark. next-themes saves the choice in this browser. */
export function ThemeToggle() {
  // resolvedTheme is what is on screen now, also when it came from the system setting.
  const { resolvedTheme, setTheme } = useTheme();
  const nextTheme = resolvedTheme === 'dark' ? 'light' : 'dark';

  return (
    <Button
      variant="ghost"
      size="icon"
      onClick={() => setTheme(nextTheme)}
      aria-label={`Switch to ${nextTheme} theme`}
      title={`Switch to ${nextTheme} theme`}
    >
      <SunIcon className="dark:hidden" />
      <MoonIcon className="hidden dark:block" />
    </Button>
  );
}
