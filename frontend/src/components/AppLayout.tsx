import {
  LayoutDashboardIcon,
  LogOutIcon,
  PanelLeftCloseIcon,
  PanelLeftOpenIcon,
  PlusIcon,
  SettingsIcon,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router';
import { toast } from 'sonner';
import { useAppDispatch } from '@/app/store';
import { Logo, ThemeToggle } from '@/components/shared';
import { Avatar, AvatarFallback } from '@/components/ui/avatar';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { useGetMeQuery } from '@/features/auth/authApi';
import { loggedOut } from '@/features/auth/authSlice';
import ChatList from '@/features/chats/ChatList';
import { useCreateChatMutation } from '@/features/chats/chatsApi';
import { toApiError } from '@/lib/axios';
import { cn } from '@/lib/utils';

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboardIcon },
  { to: '/settings', label: 'Settings', icon: SettingsIcon },
];

// Remember open/collapsed between visits (this browser only).
const SIDEBAR_STORAGE_KEY = 'documind.sidebarCollapsed';

/**
 * The logged-in shell: sidebar (logo, new chat, navigation, chat list, theme, user menu)
 * + the page in <Outlet />. Desktop: the sidebar collapses to icons with the panel button
 * (the chat list hides then). Small screens: a top bar.
 */
export default function AppLayout() {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const { data: user } = useGetMeQuery();
  const [createChat, { isLoading: isCreating }] = useCreateChatMutation();
  const [collapsed, setCollapsed] = useState(
    () => localStorage.getItem(SIDEBAR_STORAGE_KEY) === 'true',
  );

  useEffect(() => {
    localStorage.setItem(SIDEBAR_STORAGE_KEY, String(collapsed));
  }, [collapsed]);

  const initials = (user?.name ?? '?')
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  // Hidden on small screens (top bar) and when the desktop sidebar is collapsed.
  const labelClass = cn('max-md:sr-only', collapsed && 'md:sr-only');

  async function startNewChat() {
    try {
      const chat = await createChat().unwrap();
      navigate(`/chats/${chat.id}`);
    } catch (error) {
      toast.error(toApiError(error).message);
    }
  }

  return (
    <div className="flex h-svh flex-col md:flex-row">
      <aside
        className={cn(
          'flex shrink-0 items-center gap-2 border-b bg-sidebar p-2 transition-[width] duration-200 md:flex-col md:items-stretch md:border-r md:border-b-0 md:p-3',
          collapsed ? 'md:w-16' : 'md:w-64',
        )}
      >
        <div
          className={cn(
            'flex items-center gap-2 md:mb-4',
            collapsed ? 'md:flex-col' : 'md:justify-between',
          )}
        >
          <Logo to="/dashboard" iconOnly={collapsed} />
          <Button
            variant="ghost"
            size="icon"
            className="hidden md:inline-flex"
            onClick={() => setCollapsed((value) => !value)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <PanelLeftOpenIcon /> : <PanelLeftCloseIcon />}
          </Button>
        </div>

        <Button
          onClick={() => void startNewChat()}
          disabled={isCreating}
          title={collapsed ? 'New chat' : undefined}
          className={cn(
            'max-md:size-8 max-md:px-0 md:mb-2',
            collapsed && 'md:size-9 md:self-center md:px-0',
          )}
        >
          <PlusIcon />
          <span className={labelClass}>New chat</span>
        </Button>

        <nav className="flex flex-1 gap-1 md:flex-none md:flex-col">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end
              title={collapsed ? label : undefined}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent',
                  collapsed && 'md:justify-center md:px-0',
                  isActive && 'bg-sidebar-accent font-medium text-sidebar-foreground',
                )
              }
            >
              <Icon className="size-4 shrink-0" />
              <span className={labelClass}>{label}</span>
            </NavLink>
          ))}
        </nav>

        {/* Takes the free height, so the user menu stays at the bottom. */}
        <div className="hidden min-h-0 flex-1 md:flex md:flex-col">
          {!collapsed && <ChatList />}
        </div>

        <div className={cn('flex items-center gap-1', collapsed && 'md:flex-col')}>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button
                variant="ghost"
                className={cn(
                  'h-auto min-w-0 justify-start gap-2 px-2 py-1.5 md:flex-1',
                  collapsed && 'md:flex-none md:px-1',
                )}
                aria-label="Account menu"
              >
                <Avatar className="size-7">
                  <AvatarFallback className="text-xs">{initials}</AvatarFallback>
                </Avatar>
                <span className={cn('truncate text-sm font-medium', labelClass)}>{user?.name}</span>
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="start" className="w-56">
              <DropdownMenuLabel className="font-normal">
                <p className="truncate font-medium">{user?.name}</p>
                <p className="truncate text-xs text-muted-foreground">{user?.email}</p>
              </DropdownMenuLabel>
              <DropdownMenuSeparator />
              {/* JWT logout is client-side only (D-004): store.ts clears the token and cache,
                  then ProtectedRoute sends us to /login. */}
              <DropdownMenuItem onSelect={() => dispatch(loggedOut())}>
                <LogOutIcon /> Log out
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
          <ThemeToggle />
        </div>
      </aside>

      <main className="min-h-0 flex-1 overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}
