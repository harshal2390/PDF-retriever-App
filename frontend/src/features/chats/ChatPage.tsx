// One chat (/chats/:chatId): the conversation area and the chat's documents.
import { FileSearchIcon, Loader2Icon } from 'lucide-react';
import { Link, useParams } from 'react-router';
import { Button } from '@/components/ui/button';
import DocumentsPanel from '@/features/documents/DocumentsPanel';
import { useGetChatQuery } from './chatsApi';

export default function ChatPage() {
  const { chatId = '' } = useParams();
  const { data: chat, isLoading, error } = useGetChatQuery(chatId);

  // While a document is being indexed, ask again every 2 s. A second subscription to the
  // same cached chat adds the polling; it stops by itself once nothing is processing.
  const isProcessing =
    chat?.documents.some((document) => document.status === 'processing') ?? false;
  useGetChatQuery(chatId, { pollingInterval: 2000, skip: !isProcessing });

  if (isLoading) {
    return (
      <div className="flex h-full items-center justify-center">
        <Loader2Icon className="size-6 animate-spin text-muted-foreground" />
      </div>
    );
  }
  if (error || !chat) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
        <h1 className="text-xl font-semibold">Chat not found</h1>
        <p className="text-muted-foreground">It may have been deleted.</p>
        <Button asChild variant="outline">
          <Link to="/dashboard">Back to dashboard</Link>
        </Button>
      </div>
    );
  }

  const readyCount = chat.documents.filter((document) => document.status === 'ready').length;

  return (
    <div className="flex h-full flex-col lg:flex-row">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="border-b px-6 py-4">
          <h1 className="truncate text-lg font-semibold" title={chat.title}>
            {chat.title}
          </h1>
        </header>
        <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
          <div className="flex size-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
            <FileSearchIcon className="size-6" />
          </div>
          <h2 className="text-lg font-medium">
            {readyCount > 0 ? 'Your documents are ready' : 'Add documents to this chat'}
          </h2>
          <p className="max-w-sm text-sm text-muted-foreground">
            {readyCount > 0
              ? `${readyCount} ${readyCount === 1 ? 'document is' : 'documents are'} indexed and searchable in this chat.`
              : 'Upload PDF, Word, Markdown or text files. Each one is indexed so its passages can be found and cited.'}
          </p>
        </div>
      </div>
      <aside className="border-t lg:w-80 lg:shrink-0 lg:border-t-0 lg:border-l">
        <DocumentsPanel chatId={chat.id} documents={chat.documents} />
      </aside>
    </div>
  );
}
