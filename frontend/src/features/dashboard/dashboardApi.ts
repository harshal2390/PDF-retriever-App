// The dashboard endpoint (/api/dashboard) and its type.
import { baseApi } from '@/app/api';
import type { Chat } from '@/features/chats/chatsApi';
import type { DocumentItem } from '@/features/documents/documentsApi';

/** A document and how many answers used passages from it. */
export interface TopDocument {
  id: string;
  chat_id: string;
  filename: string;
  file_type: DocumentItem['file_type'];
  answer_count: number;
}

export interface Dashboard {
  chat_count: number;
  document_count: number;
  pages_indexed: number;
  storage_bytes: number;
  question_count: number;
  questions_last_7_days: number;
  activity: { day: string; questions: number }[]; // last 14 UTC days, oldest first
  top_documents: TopDocument[];
  documents_needing_attention: DocumentItem[]; // still indexing or failed
  recent_chats: Chat[];
  recent_documents: DocumentItem[];
}

export const dashboardApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getDashboard: build.query<Dashboard, void>({
      query: () => ({ url: '/dashboard' }),
    }),
  }),
});

export const { useGetDashboardQuery } = dashboardApi;
