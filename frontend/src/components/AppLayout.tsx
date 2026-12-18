import { FileText, LayoutDashboard, LogOut, Monitor, Moon, Settings, Sun } from 'lucide-react';
import { useTheme } from 'next-themes';
import { NavLink, Outlet } from 'react-router';

import { useAppDispatch } from '@/app/store';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { useGetMeQuery } from '@/features/auth/authApi';
import { loggedOut } from '@/features/auth/authSlice';
import { cn } from '@/lib/utils';

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/settings', label: 'Settings', icon: Settings },
];

/**
 * The logged-in shell: sidebar (logo, navigation, user menu) + the current page in <Outlet />.
 * On small screens the sidebar becomes a top bar. Slice 2 adds "New chat" and the chat list.
 */
export default function AppLayout() {
  const dispatch = useAppDispatch();
  const { data: user } = useGetMeQuery();
  const { theme, setTheme } = useTheme();

  // JWT logout is client-side only (D-004). store.ts clears the token and cached data,
  // and ProtectedRoute then sends us to /login.
  const handleLogout = () => dispatch(loggedOut());

  const initials = (user?.name ?? '?')
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  const userMenu = (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" className="h-auto w-full justify-start gap-2 px-2 py-1.5">
          <Avatar className="size-7">
            <AvatarFallback className="text-xs">{initials}</AvatarFallback>
          </Avatar>
          <span className="truncate text-sm font-medium">{user?.name}</span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-56">
        <DropdownMenuLabel className="font-normal">
          <p className="truncate font-medium">{user?.name}</p>
          <p className="truncate text-xs text-muted-foreground">{user?.email}</p>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="text-xs text-muted-foreground">Theme</DropdownMenuLabel>
        <DropdownMenuRadioGroup value={theme} onValueChange={setTheme}>
          <DropdownMenuRadioItem value="light">
            <Sun /> Light
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="dark">
            <Moon /> Dark
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="system">
            <Monitor /> System
          </DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={handleLogout}>
          <LogOut /> Log out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );

  const navLinks = NAV_ITEMS.map(({ to, label, icon: Icon }) => (
    <NavLink
      key={to}
      to={to}
      end
      className={({ isActive }) =>
        cn(
          'flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-sm text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent',
          isActive && 'bg-sidebar-accent font-medium text-sidebar-foreground',
        )
      }
    >
      <Icon className="size-4" />
      <span className="max-md:sr-only">{label}</span>
    </NavLink>
  ));

  return (
    <div className="flex h-svh flex-col md:flex-row">
      <aside className="flex shrink-0 items-center gap-2 border-b bg-sidebar p-2 md:w-64 md:flex-col md:items-stretch md:border-r md:border-b-0 md:p-3">
        <div className="flex items-center gap-2 px-1 md:mb-4">
          <div className="flex size-7 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <FileText className="size-4" />
          </div>
          <span className="font-semibold tracking-tight max-md:sr-only">DocuMind AI</span>
        </div>
        <nav className="flex flex-1 gap-1 md:flex-col">{navLinks}</nav>
        <div className="max-md:w-40">{userMenu}</div>
      </aside>

      <main className="min-h-0 flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}
