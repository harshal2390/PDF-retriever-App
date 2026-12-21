// Quick search (Ctrl/Cmd + K): a search box that jumps to a chat by its title.
// Filters the chat list already in the browser; no extra request (spec 3.7).
import { MessageSquareIcon } from 'lucide-react';
import { useEffect } from 'react';
import { useNavigate } from 'react-router';
import {
  Command,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from '@/components/ui/command';
import { useGetChatsQuery } from '@/features/chats/chatsApi';

interface Props {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export default function CommandPalette({ open, onOpenChange }: Props) {
  const navigate = useNavigate();
  const { data: chats = [] } = useGetChatsQuery();

  // Ctrl+K on Windows/Linux, Cmd+K on a Mac, from anywhere in the app.
  useEffect(() => {
    function handleKey(event: KeyboardEvent) {
      if (event.key.toLowerCase() === 'k' && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        onOpenChange(!open);
      }
    }
    window.addEventListener('keydown', handleKey);
    return () => window.removeEventListener('keydown', handleKey);
  }, [open, onOpenChange]);

  return (
    <CommandDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Quick search"
      description="Find a chat by its title"
    >
      {/* Plain "contains" matching on the title. cmdk's default fuzzy
          matching would also match random letters of the chat ids. */}
      <Command
        filter={(value, search, keywords) =>
          (keywords?.length ? keywords.join(' ') : value)
            .toLowerCase()
            .includes(search.toLowerCase())
            ? 1
            : 0
        }
      >
        <CommandInput placeholder="Search chats…" />
        <CommandList>
          <CommandEmpty>No matching chats.</CommandEmpty>
          {chats.length > 0 && (
            <CommandGroup heading="Chats">
              {chats.map((chat) => (
                // `value` includes the id, so two chats with the same title stay separate items.
                <CommandItem
                  key={chat.id}
                  value={`${chat.title} ${chat.id}`}
                  keywords={[chat.title]}
                  onSelect={() => {
                    onOpenChange(false);
                    navigate(`/chats/${chat.id}`);
                  }}
                >
                  <MessageSquareIcon />
                  <span className="truncate">{chat.title}</span>
                </CommandItem>
              ))}
            </CommandGroup>
          )}
        </CommandList>
      </Command>
    </CommandDialog>
  );
}
