import {
  LayoutDashboardIcon,
  LogOutIcon,
  MenuIcon,
  PanelLeftCloseIcon,
  PanelLeftOpenIcon,
  PlusIcon,
  SearchIcon,
  SettingsIcon,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { useDefaultLayout, usePanelRef } from 'react-resizable-panels';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router';
import { toast } from 'sonner';
import { useAppDispatch } from '@/app/store';
import CommandPalette from '@/components/CommandPalette';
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
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from '@/components/ui/resizable';
import { Sheet, SheetContent, SheetTitle } from '@/components/ui/sheet';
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

// Sidebar width in pixels: the icon-only width when collapsed, and the drag limits.
const SIDEBAR_COLLAPSED = 64;
const SIDEBAR_DEFAULT = 256;
const SIDEBAR_MIN = 200;
const SIDEBAR_MAX = 420;
const DESKTOP_QUERY = '(min-width: 768px)'; // Tailwind's `md`

/**
 * The logged-in shell: sidebar (logo, new chat, search, navigation, chat list, theme, user
 * menu) + the page in <Outlet />. Ctrl/Cmd+K opens quick search.
 * Desktop: drag the sidebar's edge to resize it (shadcn Resizable); dragging it narrow, or the
 * panel button, collapses it to icons (the chat list hides then). The width is remembered in
 * this browser. Small screens: a slim top bar; its menu button slides the same sidebar in
 * from the left (shadcn Sheet), and it closes again once a page or chat is opened.
 */
export default function AppLayout() {
  const dispatch = useAppDispatch();
  const navigate = useNavigate();
  const { data: user } = useGetMeQuery();
  const [createChat, { isLoading: isCreating }] = useCreateChatMutation();
  const [isSearchOpen, setIsSearchOpen] = useState(false);
  const sidebarPanel = usePanelRef();
  const [collapsed, setCollapsed] = useState(false); // set by the panel's onResize
  // Saves the sidebar/page split in localStorage and restores it on the next visit.
  const savedLayout = useDefaultLayout({ id: 'documind.layout', storage: localStorage });
  const [isDesktop, setIsDesktop] = useState(() => window.matchMedia(DESKTOP_QUERY).matches);
  // The phone menu remembers the page it was opened on and counts as open only while that
  // page is shown, so opening a page or a chat from it closes it by itself.
  const { pathname } = useLocation();
  const [menuOpenedOn, setMenuOpenedOn] = useState<string | null>(null);
  const isMenuOpen = menuOpenedOn === pathname;

  useEffect(() => {
    const media = window.matchMedia(DESKTOP_QUERY);
    const update = () => setIsDesktop(media.matches);
    media.addEventListener('change', update);
    return () => media.removeEventListener('change', update);
  }, []);

  const initials = (user?.name ?? '?')
    .split(' ')
    .map((part) => part[0])
    .join('')
    .slice(0, 2)
    .toUpperCase();

  // Only the desktop sidebar collapses to icons; the phone menu always shows labels.
  const iconsOnly = isDesktop && collapsed;
  const labelClass = cn(iconsOnly && 'sr-only');

  async function startNewChat() {
    try {
      const chat = await createChat().unwrap();
      navigate(`/chats/${chat.id}`);
    } catch (error) {
      toast.error(toApiError(error).message);
    }
  }

  const sidebar = (
    <aside className="flex h-full flex-col gap-2 bg-sidebar p-3">
      <div
        className={cn('mb-4 flex items-center gap-2', iconsOnly ? 'flex-col' : 'justify-between')}
      >
        <Logo to="/dashboard" iconOnly={iconsOnly} />
        <Button
          variant="ghost"
          size="icon"
          className={cn(!isDesktop && 'hidden')}
          onClick={() =>
            collapsed ? sidebarPanel.current?.expand() : sidebarPanel.current?.collapse()
          }
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
        >
          {collapsed ? <PanelLeftOpenIcon /> : <PanelLeftCloseIcon />}
        </Button>
      </div>

      <Button
        onClick={() => void startNewChat()}
        disabled={isCreating}
        title={iconsOnly ? 'New chat' : undefined}
        className={cn('mb-2', iconsOnly && 'size-9 self-center px-0')}
      >
        <PlusIcon />
        <span className={labelClass}>New chat</span>
      </Button>

      <Button
        variant="ghost"
        onClick={() => {
          setMenuOpenedOn(null);
          setIsSearchOpen(true);
        }}
        title={iconsOnly ? 'Search (Ctrl+K)' : undefined}
        aria-label="Search chats"
        className={cn(
          'mb-2 justify-start text-sidebar-foreground/80',
          iconsOnly && 'size-9 self-center px-0',
        )}
      >
        <SearchIcon />
        <span className={cn('flex-1 text-left', labelClass)}>Search</span>
        <kbd className={cn('text-xs text-muted-foreground', (iconsOnly || !isDesktop) && 'hidden')}>
          Ctrl K
        </kbd>
      </Button>

      <nav className="flex flex-col gap-1">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end
            title={iconsOnly ? label : undefined}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-2 rounded-lg px-2.5 py-2 text-sm text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent',
                iconsOnly && 'justify-center px-0',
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
      <div className="flex min-h-0 flex-1 flex-col">{!iconsOnly && <ChatList />}</div>

      <div className={cn('flex items-center gap-1', iconsOnly && 'flex-col')}>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <Button
              variant="ghost"
              className={cn(
                'h-auto min-w-0 flex-1 justify-start gap-2 px-2 py-1.5',
                iconsOnly && 'flex-none px-1',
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
  );
  const page = (
    <main className="h-full min-h-0 flex-1 overflow-y-auto">
      <Outlet />
    </main>
  );

  return (
    <div className="h-svh">
      {isDesktop ? (
        <ResizablePanelGroup
          orientation="horizontal"
          defaultLayout={savedLayout.defaultLayout}
          onLayoutChanged={savedLayout.onLayoutChanged}
        >
          <ResizablePanel
            id="sidebar"
            panelRef={sidebarPanel}
            defaultSize={SIDEBAR_DEFAULT}
            minSize={SIDEBAR_MIN}
            maxSize={SIDEBAR_MAX}
            collapsible
            collapsedSize={SIDEBAR_COLLAPSED}
            // A wider window gives the extra space to the page, not to the sidebar.
            groupResizeBehavior="preserve-pixel-size"
            onResize={() => setCollapsed(sidebarPanel.current?.isCollapsed() ?? false)}
          >
            {sidebar}
          </ResizablePanel>
          <ResizableHandle className="transition-colors hover:bg-primary/40 data-[separator=active]:bg-primary/60" />
          <ResizablePanel id="page">{page}</ResizablePanel>
        </ResizablePanelGroup>
      ) : (
        <div className="flex h-full flex-col">
          <header className="flex shrink-0 items-center gap-2 border-b bg-sidebar px-2 py-2">
            <Button
              variant="ghost"
              size="icon"
              onClick={() => setMenuOpenedOn(pathname)}
              aria-label="Open menu"
            >
              <MenuIcon />
            </Button>
            <Logo to="/dashboard" />
            <Button
              size="icon"
              className="ml-auto"
              onClick={() => void startNewChat()}
              disabled={isCreating}
              aria-label="New chat"
            >
              <PlusIcon />
            </Button>
          </header>
          {page}
          <Sheet open={isMenuOpen} onOpenChange={(open) => setMenuOpenedOn(open ? pathname : null)}>
            <SheetContent side="left" className="w-72 gap-0 p-0">
              <SheetTitle className="sr-only">Menu</SheetTitle>
              {sidebar}
            </SheetContent>
          </Sheet>
        </div>
      )}
      <CommandPalette open={isSearchOpen} onOpenChange={setIsSearchOpen} />
    </div>
  );
}
