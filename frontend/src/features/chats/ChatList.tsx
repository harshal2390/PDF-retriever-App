// The sidebar's list of chats (newest activity first) with rename and delete.
import { MoreHorizontalIcon, PencilIcon, Trash2Icon } from 'lucide-react';
import { useState } from 'react';
import { NavLink, useMatch, useNavigate } from 'react-router';
import { toast } from 'sonner';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '@/components/ui/alert-dialog';
import { Button } from '@/components/ui/button';
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu';
import { Input } from '@/components/ui/input';
import { toApiError } from '@/lib/axios';
import { cn } from '@/lib/utils';
import {
  useDeleteChatMutation,
  useGetChatsQuery,
  useRenameChatMutation,
  type Chat,
} from './chatsApi';

export default function ChatList() {
  const navigate = useNavigate();
  // The open chat's id. (useParams can't see it here: this component sits above the chat route.)
  const openChatId = useMatch('/chats/:chatId')?.params.chatId;
  const { data: chats = [], isLoading } = useGetChatsQuery();
  const [renameChat] = useRenameChatMutation();
  const [deleteChat, { isLoading: isDeleting }] = useDeleteChatMutation();
  const [editingId, setEditingId] = useState<string | null>(null);
  const [toDelete, setToDelete] = useState<Chat | null>(null);

  async function saveTitle(chat: Chat, value: string) {
    setEditingId(null);
    const title = value.trim();
    if (!title || title === chat.title) return;
    try {
      await renameChat({ id: chat.id, title }).unwrap();
    } catch (error) {
      toast.error(toApiError(error).message);
    }
  }

  async function confirmDelete() {
    if (!toDelete) return;
    try {
      await deleteChat(toDelete.id).unwrap();
      toast.success('Chat deleted');
      if (toDelete.id === openChatId) navigate('/dashboard');
      setToDelete(null);
    } catch (error) {
      toast.error(toApiError(error).message);
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <p className="px-2.5 pt-4 pb-1 text-xs font-medium text-muted-foreground">Chats</p>
      <ul className="flex min-h-0 flex-1 flex-col gap-0.5 overflow-y-auto">
        {!isLoading && chats.length === 0 && (
          <li className="px-2.5 py-2 text-xs text-muted-foreground">No chats yet</li>
        )}
        {chats.map((chat) =>
          editingId === chat.id ? (
            <li key={chat.id}>
              <Input
                autoFocus
                defaultValue={chat.title}
                maxLength={200}
                aria-label="Chat title"
                className="h-8"
                onFocus={(event) => event.target.select()}
                onBlur={(event) => void saveTitle(chat, event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === 'Enter') event.currentTarget.blur(); // blur saves
                  if (event.key === 'Escape') setEditingId(null);
                }}
              />
            </li>
          ) : (
            <li key={chat.id} className="group relative">
              <NavLink
                to={`/chats/${chat.id}`}
                title={chat.title}
                className={({ isActive }) =>
                  cn(
                    'block truncate rounded-lg py-1.5 pr-8 pl-2.5 text-sm text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent',
                    isActive && 'bg-sidebar-accent font-medium text-sidebar-foreground',
                  )
                }
              >
                {chat.title}
              </NavLink>
              {/* modal={false}: lets the delete dialog open cleanly right after this menu closes. */}
              <DropdownMenu modal={false}>
                <DropdownMenuTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon-xs"
                    aria-label={`Options for ${chat.title}`}
                    className="absolute top-1/2 right-1 -translate-y-1/2 opacity-0 group-hover:opacity-100 focus-visible:opacity-100 data-[state=open]:opacity-100"
                  >
                    <MoreHorizontalIcon />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="start">
                  <DropdownMenuItem onSelect={() => setEditingId(chat.id)}>
                    <PencilIcon /> Rename
                  </DropdownMenuItem>
                  <DropdownMenuItem variant="destructive" onSelect={() => setToDelete(chat)}>
                    <Trash2Icon /> Delete
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </li>
          ),
        )}
      </ul>

      <AlertDialog open={toDelete !== null} onOpenChange={(open) => !open && setToDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this chat?</AlertDialogTitle>
            <AlertDialogDescription>
              “{toDelete?.title}” will be deleted with all its documents and messages. This can’t be
              undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction
              variant="destructive"
              disabled={isDeleting}
              onClick={(event) => {
                event.preventDefault(); // keep the dialog open until the delete finishes
                void confirmDelete();
              }}
            >
              Delete
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
