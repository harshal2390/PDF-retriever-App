// The documents of one chat: upload (button or drag and drop), status, open and delete.
import axios from 'axios';
import { ExternalLinkIcon, FileTextIcon, Loader2Icon, Trash2Icon, UploadIcon } from 'lucide-react';
import { useRef, useState, type DragEvent } from 'react';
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
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { toApiError } from '@/lib/axios';
import { cn } from '@/lib/utils';
import {
  useCompleteUploadMutation,
  useCreateDocumentMutation,
  useDeleteDocumentMutation,
  useLazyGetViewUrlQuery,
  type DocumentItem,
} from './documentsApi';

const ACCEPTED_FILES = '.pdf,.docx,.md,.txt';
const MAX_DOCUMENTS = 20;

const STATUS_BADGES = {
  pending_upload: { label: 'Not uploaded', variant: 'outline' },
  processing: { label: 'Indexing', variant: 'secondary' },
  ready: { label: 'Ready', variant: 'default' },
  failed: { label: 'Failed', variant: 'destructive' },
} as const;

interface Props {
  chatId: string;
  documents: DocumentItem[];
}

export default function DocumentsPanel({ chatId, documents }: Props) {
  const fileInput = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState<string[]>([]); // names of files being sent
  const [isDragging, setIsDragging] = useState(false);
  const [toDelete, setToDelete] = useState<DocumentItem | null>(null);

  const [createDocument] = useCreateDocumentMutation();
  const [completeUpload] = useCompleteUploadMutation();
  const [deleteDocument, { isLoading: isDeleting }] = useDeleteDocumentMutation();
  const [getViewUrl] = useLazyGetViewUrlQuery();

  /**
   * Each file: 1) the API creates the row and a signed URL, 2) the browser sends the file
   * straight to Supabase, 3) the API checks it and starts indexing. Files go one after
   * another, and one failure doesn't stop the others. The backend checks type, size and the
   * 20-document limit, so its message is shown as it is.
   */
  async function uploadFiles(files: File[]) {
    for (const file of files) {
      setUploading((names) => [...names, file.name]);
      try {
        const ticket = await createDocument({
          chatId,
          filename: file.name,
          size_bytes: file.size,
        }).unwrap();
        const form = new FormData();
        form.append('file', file);
        try {
          // Plain axios, NOT our `api` instance: our login token must never be sent to Supabase.
          await axios.put(ticket.upload_url, form);
        } catch {
          throw new Error(`Could not upload ${file.name}. Please try again.`);
        }
        await completeUpload({ id: ticket.document.id, chatId }).unwrap();
      } catch (error) {
        toast.error(error instanceof Error ? error.message : toApiError(error).message);
      } finally {
        setUploading((names) => names.filter((name) => name !== file.name));
      }
    }
  }

  async function openDocument(document: DocumentItem) {
    // PDFs open in a new tab. The tab is opened right away, during the click: a tab opened
    // after waiting for the API would be blocked as a pop-up.
    const tab = document.file_type === 'pdf' ? window.open('', '_blank') : null;
    try {
      const { url } = await getViewUrl(document.id).unwrap();
      if (tab) {
        tab.opener = null;
        tab.location.href = url;
      } else {
        // Word / Markdown / text: the link downloads the file under its original name.
        window.location.assign(url);
      }
    } catch (error) {
      tab?.close();
      toast.error(toApiError(error).message);
    }
  }

  async function confirmDelete() {
    if (!toDelete) return;
    try {
      await deleteDocument({ id: toDelete.id, chatId }).unwrap();
      toast.success(`${toDelete.filename} deleted`);
      setToDelete(null);
    } catch (error) {
      toast.error(toApiError(error).message);
    }
  }

  function handleDrop(event: DragEvent) {
    event.preventDefault();
    setIsDragging(false);
    void uploadFiles(Array.from(event.dataTransfer.files));
  }

  return (
    <section
      className={cn(
        'flex min-h-0 flex-col gap-3 p-4 transition-colors',
        isDragging && 'bg-primary/5 ring-2 ring-primary/40 ring-inset',
      )}
      onDragOver={(event) => {
        event.preventDefault();
        setIsDragging(true);
      }}
      onDragLeave={() => setIsDragging(false)}
      onDrop={handleDrop}
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold">Documents</h2>
          <p className="text-xs text-muted-foreground">
            {documents.length} of {MAX_DOCUMENTS}
          </p>
        </div>
        <Button size="sm" variant="outline" onClick={() => fileInput.current?.click()}>
          <UploadIcon /> Upload
        </Button>
        <input
          ref={fileInput}
          type="file"
          multiple
          accept={ACCEPTED_FILES}
          className="hidden"
          onChange={(event) => {
            void uploadFiles(Array.from(event.target.files ?? []));
            event.target.value = ''; // so picking the same file again triggers onChange
          }}
        />
      </div>

      {documents.length === 0 && uploading.length === 0 ? (
        <button
          type="button"
          onClick={() => fileInput.current?.click()}
          className="flex flex-col items-center gap-2 rounded-xl border border-dashed p-6 text-center text-sm text-muted-foreground transition-colors hover:border-primary/50 hover:bg-muted/50"
        >
          <UploadIcon className="size-5" />
          <span className="font-medium text-foreground">Drop files here or click to upload</span>
          <span className="text-xs">PDF, Word (.docx), Markdown or text · up to 20 MB each</span>
        </button>
      ) : (
        <ul className="-mx-1 flex min-h-0 flex-col gap-1 overflow-y-auto">
          {documents.map((document) => {
            const badge = STATUS_BADGES[document.status];
            const size =
              document.size_bytes < 1024 * 1024
                ? `${Math.max(1, Math.round(document.size_bytes / 1024))} KB`
                : `${(document.size_bytes / 1024 / 1024).toFixed(1)} MB`;
            return (
              <li key={document.id} className="group rounded-lg px-1 py-2 hover:bg-muted/50">
                <div className="flex items-start gap-2">
                  <FileTextIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium" title={document.filename}>
                      {document.filename}
                    </p>
                    <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
                      <Badge variant={badge.variant}>
                        {document.status === 'processing' && (
                          <Loader2Icon className="animate-spin" />
                        )}
                        {badge.label}
                      </Badge>
                      <span>{size}</span>
                      {document.page_count !== null && <span>{document.page_count} pages</span>}
                    </div>
                    {document.status === 'failed' && document.error_message && (
                      <p className="mt-1 text-xs text-destructive">{document.error_message}</p>
                    )}
                  </div>
                  <div className="flex shrink-0 opacity-100 transition-opacity md:opacity-0 md:group-focus-within:opacity-100 md:group-hover:opacity-100">
                    {document.status !== 'pending_upload' && (
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Open ${document.filename}`}
                        title="Open original"
                        onClick={() => void openDocument(document)}
                      >
                        <ExternalLinkIcon />
                      </Button>
                    )}
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Delete ${document.filename}`}
                      title="Delete"
                      onClick={() => setToDelete(document)}
                    >
                      <Trash2Icon />
                    </Button>
                  </div>
                </div>
              </li>
            );
          })}
          {uploading.map((name) => (
            <li
              key={name}
              className="flex items-center gap-2 px-1 py-2 text-sm text-muted-foreground"
            >
              <Loader2Icon className="size-4 shrink-0 animate-spin" />
              <span className="truncate">Uploading {name}…</span>
            </li>
          ))}
        </ul>
      )}

      <AlertDialog open={toDelete !== null} onOpenChange={(open) => !open && setToDelete(null)}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Delete this document?</AlertDialogTitle>
            <AlertDialogDescription>
              “{toDelete?.filename}” and its search index will be removed. Answers can no longer
              cite it. This can’t be undone.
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
    </section>
  );
}
