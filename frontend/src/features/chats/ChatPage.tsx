// One chat (/chats/:chatId): the conversation, the question box, and the side panel with the
// chat's documents or the sources of an answer.
import { Loader2Icon } from 'lucide-react';
import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { toast } from 'sonner';
import { useAppDispatch } from '@/app/store';
import { Button } from '@/components/ui/button';
import DocumentsPanel from '@/features/documents/DocumentsPanel';
import type { ApiError } from '@/lib/axios';
import {
  chatsApi,
  MODEL_STORAGE_KEY,
  useAskQuestionMutation,
  useGetChatQuery,
  useGetModelsQuery,
  WEB_SEARCH_STORAGE_KEY,
  type Source,
} from './chatsApi';
import MessageList, { type DisplayedMessage } from './MessageList';
import QuestionBox from './QuestionBox';
import SourcesPanel from './SourcesPanel';

export default function ChatPage() {
  const { chatId = '' } = useParams();
  // `key`: opening another chat starts with fresh state (no question left waiting from the
  // chat we left).
  return <ChatConversation key={chatId} chatId={chatId} />;
}

function ChatConversation({ chatId }: { chatId: string }) {
  const dispatch = useAppDispatch();
  const { data: chat, isLoading, error } = useGetChatQuery(chatId);
  const [sendQuestion, { isLoading: isAnswering }] = useAskQuestionMutation();
  const { data: modelList } = useGetModelsQuery();
  const [model, setModel] = useState(() => localStorage.getItem(MODEL_STORAGE_KEY) ?? '');
  const [webSearch, setWebSearch] = useState(
    () => localStorage.getItem(WEB_SEARCH_STORAGE_KEY) === 'true',
  );
  // The question waiting for its answer: shown right away, before the server has saved it.
  const [waitingQuestion, setWaitingQuestion] = useState<string | null>(null);
  const [shownSources, setShownSources] = useState<{ sources: Source[]; index: number } | null>(
    null,
  );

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

  const models = modelList?.models ?? [];
  // A remembered model that the server no longer offers falls back to the default.
  const activeModel = models.includes(model) ? model : (modelList?.default ?? '');
  const readyCount = chat.documents.filter((document) => document.status === 'ready').length;
  const disabledReason =
    readyCount > 0 || webSearch
      ? null
      : chat.documents.length === 0
        ? 'Upload a document to start asking, or turn on web search'
        : 'Wait until a document is ready, or turn on web search';

  /** Sends the question and adds the saved question and answer to the chat. False = failed. */
  async function askQuestion(question: string): Promise<boolean> {
    setWaitingQuestion(question);
    try {
      const result = await sendQuestion({
        chatId,
        question,
        model: activeModel,
        web_search: webSearch,
      }).unwrap();
      // Put the reply into the cached chat directly instead of loading the whole chat again.
      dispatch(
        chatsApi.util.updateQueryData('getChat', chatId, (draft) => {
          draft.messages.push(result.question, result.answer);
          draft.title = result.chat_title;
        }),
      );
      return true;
    } catch (error) {
      // A 401 already logged the user out (app/api.ts). A refused question has one field to
      // blame, and its message says more than the summary.
      const apiError = error as ApiError;
      if (apiError.status !== 401) {
        toast.error(
          apiError.fieldErrors.question ?? apiError.fieldErrors.model ?? apiError.message,
        );
      }
      return false;
    } finally {
      setWaitingQuestion(null);
    }
  }

  const messages: DisplayedMessage[] = [...chat.messages];
  if (waitingQuestion) {
    messages.push({ id: 'waiting-question', role: 'user', content: waitingQuestion, sources: [] });
  }

  return (
    <div className="flex h-full flex-col lg:flex-row">
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="border-b px-6 py-4">
          <h1 className="truncate text-lg font-semibold" title={chat.title}>
            {chat.title}
          </h1>
        </header>
        <MessageList
          messages={messages}
          isAnswering={isAnswering}
          emptyTitle={
            readyCount > 0 ? 'Ask anything about your documents' : 'Add documents to this chat'
          }
          emptyText={
            readyCount > 0
              ? `${readyCount} ${readyCount === 1 ? 'document is' : 'documents are'} ready. Answers cite the exact passage, and you can open the original file.`
              : 'Upload PDF, Word, Markdown or text files. Each one is indexed so its passages can be found and cited.'
          }
          onCitation={(sources, index) => setShownSources({ sources, index })}
        />
        <QuestionBox
          models={models}
          model={activeModel}
          onModelChange={(value) => {
            setModel(value);
            localStorage.setItem(MODEL_STORAGE_KEY, value);
          }}
          webSearch={webSearch}
          onWebSearchChange={(on) => {
            setWebSearch(on);
            localStorage.setItem(WEB_SEARCH_STORAGE_KEY, String(on));
          }}
          isAnswering={isAnswering}
          disabledReason={disabledReason}
          onAsk={askQuestion}
        />
      </div>
      <aside className="flex max-h-[50vh] flex-col overflow-hidden border-t lg:max-h-none lg:w-80 lg:shrink-0 lg:border-t-0 lg:border-l">
        {shownSources ? (
          <SourcesPanel
            sources={shownSources.sources}
            activeIndex={shownSources.index}
            onClose={() => setShownSources(null)}
          />
        ) : (
          <DocumentsPanel chatId={chat.id} documents={chat.documents} />
        )}
      </aside>
    </div>
  );
}
