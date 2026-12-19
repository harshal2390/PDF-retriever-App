// Chat endpoints (/api/chats) and their types.
import { baseApi } from '@/app/api';
import type { DocumentItem } from '@/features/documents/documentsApi';

export interface Chat {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources: unknown[];
  created_at: string;
}

/** One chat with everything its page shows. */
export interface ChatDetail extends Chat {
  documents: DocumentItem[];
  messages: Message[];
}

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
  }),
});

export const {
  useGetChatsQuery,
  useGetChatQuery,
  useCreateChatMutation,
  useRenameChatMutation,
  useDeleteChatMutation,
} = chatsApi;
