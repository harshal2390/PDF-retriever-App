// Document endpoints and their types. Uploading a file takes three calls
// (see DocumentsPanel): createDocument → PUT the file to Supabase → completeUpload.
import { baseApi } from '@/app/api';

export type DocumentStatus = 'pending_upload' | 'processing' | 'ready' | 'failed';

export interface DocumentItem {
  id: string;
  chat_id: string;
  filename: string;
  file_type: 'pdf' | 'docx' | 'md' | 'txt';
  size_bytes: number;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number | null;
  chunk_count: number;
  created_at: string;
}

export interface UploadTicket {
  document: DocumentItem;
  upload_url: string; // signed Supabase URL for this one file
}

export const documentsApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    createDocument: build.mutation<
      UploadTicket,
      { chatId: string; filename: string; size_bytes: number }
    >({
      query: ({ chatId, ...data }) => ({
        url: `/chats/${chatId}/documents`,
        method: 'POST',
        data,
      }),
      invalidatesTags: (_result, _error, { chatId }) => [{ type: 'Chat', id: chatId }],
    }),
    completeUpload: build.mutation<DocumentItem, { id: string; chatId: string }>({
      query: ({ id }) => ({ url: `/documents/${id}/complete`, method: 'POST' }),
      invalidatesTags: (_result, _error, { chatId }) => [{ type: 'Chat', id: chatId }],
    }),
    deleteDocument: build.mutation<void, { id: string; chatId: string }>({
      query: ({ id }) => ({ url: `/documents/${id}`, method: 'DELETE' }),
      invalidatesTags: (_result, _error, { chatId }) => [{ type: 'Chat', id: chatId }],
    }),
    // The link expires after 5 minutes, so it is never cached: fetched fresh on each click.
    getViewUrl: build.query<{ url: string }, string>({
      query: (id) => ({ url: `/documents/${id}/view-url` }),
      keepUnusedDataFor: 0,
    }),
  }),
});

export const {
  useCreateDocumentMutation,
  useCompleteUploadMutation,
  useDeleteDocumentMutation,
  useLazyGetViewUrlQuery,
} = documentsApi;
