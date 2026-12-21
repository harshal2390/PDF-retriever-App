// Chat endpoints (/api/chats, /api/models) and their types, including asking a question.
import { baseApi } from '@/app/api';
import type { DocumentItem } from '@/features/documents/documentsApi';

export interface Chat {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

/** A passage from one of the chat's documents, numbered as the answer cites it ([1], [2]...). */
export interface DocumentSource {
  index: number;
  type: 'document';
  document_id: string;
  filename: string;
  file_type: DocumentItem['file_type'];
  page_number: number | null;
  heading: string | null;
  content: string;
}

export interface WebSource {
  index: number;
  type: 'web';
  title: string;
  url: string;
  content: string;
}

export type Source = DocumentSource | WebSource;

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources: Source[];
  created_at: string;
}

/** One chat with everything its page shows. */
export interface ChatDetail extends Chat {
  documents: DocumentItem[];
  messages: Message[];
}

/** What asking a question returns: both saved messages and the chat's (maybe new) title. */
export interface AnswerResponse {
  question: Message;
  answer: Message;
  chat_title: string;
}

export interface ModelList {
  models: string[];
  default: string;
}

// The chosen answer model and web toggle are remembered in this browser only (D-011).
// Settings writes the same model key, so its choice is the composer's default.
export const MODEL_STORAGE_KEY = 'documind.model';
export const WEB_SEARCH_STORAGE_KEY = 'documind.webSearch';

export const chatsApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getChats: build.query<Chat[], void>({
      query: () => ({ url: '/chats' }),
      providesTags: ['ChatList'],
    }),
    getChat: build.query<ChatDetail, string>({
      query: (id) => ({ url: `/chats/${id}` }),
      providesTags: (_result, _error, id) => [{ type: 'Chat', id }],
    }),
    createChat: build.mutation<Chat, void>({
      query: () => ({ url: '/chats', method: 'POST' }),
      invalidatesTags: ['ChatList'],
    }),
    renameChat: build.mutation<Chat, { id: string; title: string }>({
      query: ({ id, title }) => ({ url: `/chats/${id}`, method: 'PATCH', data: { title } }),
      invalidatesTags: (_result, _error, { id }) => ['ChatList', { type: 'Chat', id }],
    }),
    // Only the list is refreshed: refetching the deleted chat itself would just give a 404.
    deleteChat: build.mutation<void, string>({
      query: (id) => ({ url: `/chats/${id}`, method: 'DELETE' }),
      invalidatesTags: ['ChatList'],
    }),
    // The backend answers once the whole answer is written, which can take a while: the
    // usual 30 s timeout is too short. The page adds the returned messages to the chat
    // itself, so only the sidebar list (new order, maybe a new title) is refreshed.
    askQuestion: build.mutation<
      AnswerResponse,
      { chatId: string; question: string; model: string; web_search: boolean }
    >({
      query: ({ chatId, ...body }) => ({
        url: `/chats/${chatId}/messages`,
        method: 'POST',
        data: body,
        timeout: 120_000,
      }),
      invalidatesTags: ['ChatList'],
    }),
    // Fixed server config: fetched once per visit and kept.
    getModels: build.query<ModelList, void>({
      query: () => ({ url: '/models' }),
      keepUnusedDataFor: 3600,
    }),
  }),
});

export const {
  useGetChatsQuery,
  useGetChatQuery,
  useCreateChatMutation,
  useRenameChatMutation,
  useDeleteChatMutation,
  useAskQuestionMutation,
  useGetModelsQuery,
} = chatsApi;
