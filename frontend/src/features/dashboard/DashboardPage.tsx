// Home page after login (GET /api/dashboard): counts, questions per day, the most used
// documents, documents that need attention, and the latest chats and documents.
import {
  ActivityIcon,
  AlertTriangleIcon,
  FileTextIcon,
  Loader2Icon,
  MessageSquareTextIcon,
  PlusIcon,
  TrophyIcon,
} from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { toast } from 'sonner';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useGetMeQuery } from '@/features/auth/authApi';
import { useCreateChatMutation } from '@/features/chats/chatsApi';
import { toApiError } from '@/lib/axios';
import { useGetDashboardQuery } from './dashboardApi';

const STATUS_LABELS = {
  pending_upload: 'Not uploaded',
  processing: 'Indexing',
  ready: 'Ready',
  failed: 'Failed',
} as const;

export default function DashboardPage() {
  const navigate = useNavigate();
  const { data: user } = useGetMeQuery();
  // Fresh numbers each time the page opens: uploads and answers elsewhere change them.
  const { data, isLoading } = useGetDashboardQuery(undefined, { refetchOnMountOrArgChange: true });
  const [createChat, { isLoading: isCreating }] = useCreateChatMutation();

  async function startNewChat() {
    try {
      const chat = await createChat().unwrap();
      navigate(`/chats/${chat.id}`);
    } catch (error) {
      toast.error(toApiError(error).message);
    }
  }

  const storageMb = (data?.storage_bytes ?? 0) / (1024 * 1024);
  const stats = [
    {
      label: 'Questions asked',
      value: data?.question_count,
      note: `${data?.questions_last_7_days ?? 0} in the last 7 days`,
    },
    { label: 'Chats', value: data?.chat_count, note: 'Each with its own documents' },
    {
      label: 'Documents',
      value: data?.document_count,
      note: `${data?.pages_indexed ?? 0} PDF pages indexed`,
    },
    {
      label: 'Storage used',
      value: `${storageMb < 10 ? storageMb.toFixed(1) : Math.round(storageMb)} MB`,
      note: 'Original files, kept private',
    },
  ];
  const activity = data?.activity ?? [];
  // The tallest bar is the busiest day; at least 1 so an empty chart doesn't divide by 0.
  const busiestDay = Math.max(1, ...activity.map((day) => day.questions));
  const formatDay = (day: string) =>
    new Date(`${day}T00:00:00Z`).toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      timeZone: 'UTC',
    });
  const formatDate = (value: string) =>
    new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

  return (
    <div className="mx-auto grid max-w-5xl gap-6 p-6 md:p-10">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Welcome, {user?.name}</h1>
          <p className="mt-1 text-muted-foreground">
            Upload documents into a chat and ask questions. Every answer cites its sources.
          </p>
        </div>
        <Button onClick={() => void startNewChat()} disabled={isCreating}>
          <PlusIcon /> New chat
        </Button>
      </div>

      {data?.documents_needing_attention.length ? (
        <Card className="border-amber-500/40 bg-amber-500/5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <AlertTriangleIcon className="size-4 text-amber-600 dark:text-amber-400" /> Needs
              attention
            </CardTitle>
            <CardDescription>
              Documents still being indexed, or that failed and should be uploaded again.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="-mx-2 grid grid-cols-1 gap-0.5">
              {data.documents_needing_attention.map((document) => (
                <li key={document.id}>
                  <Link
                    to={`/chats/${document.chat_id}`}
                    className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm hover:bg-muted"
                  >
                    <span className="min-w-0">
                      <span className="block truncate font-medium" title={document.filename}>
                        {document.filename}
                      </span>
                      {document.error_message && (
                        <span className="block truncate text-xs text-muted-foreground">
                          {document.error_message}
                        </span>
                      )}
                    </span>
                    <Badge
                      variant={document.status === 'failed' ? 'destructive' : 'secondary'}
                      className="shrink-0"
                    >
                      {STATUS_LABELS[document.status]}
                    </Badge>
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {stats.map(({ label, value, note }) => (
          <Card key={label}>
            <CardHeader>
              <CardDescription>{label}</CardDescription>
              <CardTitle className="text-3xl tabular-nums">
                {isLoading ? <Loader2Icon className="size-5 animate-spin" /> : (value ?? 0)}
              </CardTitle>
              <p className="text-xs text-muted-foreground">{note}</p>
            </CardHeader>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 md:grid-cols-5">
        <Card className="md:col-span-3">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <ActivityIcon className="size-4 text-primary" /> Questions per day
            </CardTitle>
            <CardDescription>The last 14 days</CardDescription>
          </CardHeader>
          <CardContent>
            {/* Plain CSS bars: one chart doesn't need a chart library. */}
            <div className="flex h-32 items-end gap-1.5" role="img" aria-label="Questions per day">
              {activity.map((day) => (
                <div
                  key={day.day}
                  className="group relative flex h-full flex-1 flex-col justify-end"
                  title={`${formatDay(day.day)}: ${day.questions} ${day.questions === 1 ? 'question' : 'questions'}`}
                >
                  <div
                    className={
                      day.questions
                        ? 'rounded-t-sm bg-primary/70 transition-colors group-hover:bg-primary'
                        : 'h-0.5 rounded-sm bg-muted'
                    }
                    style={
                      day.questions ? { height: `${(day.questions / busiestDay) * 100}%` } : {}
                    }
                  />
                </div>
              ))}
            </div>
            {activity.length > 0 && (
              <div className="mt-2 flex justify-between text-xs text-muted-foreground">
                <span>{formatDay(activity[0].day)}</span>
                <span>Today</span>
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="md:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <TrophyIcon className="size-4 text-primary" /> Most used documents
            </CardTitle>
            <CardDescription>By the number of answers that used them</CardDescription>
          </CardHeader>
          <CardContent>
            {data?.top_documents.length ? (
              <ol className="-mx-2 grid grid-cols-1 gap-0.5">
                {data.top_documents.map((document) => (
                  <li key={document.id}>
                    <Link
                      to={`/chats/${document.chat_id}`}
                      className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm hover:bg-muted"
                    >
                      <span className="min-w-0 truncate font-medium" title={document.filename}>
                        {document.filename}
                      </span>
                      <span className="shrink-0 text-xs text-muted-foreground tabular-nums">
                        {document.answer_count} {document.answer_count === 1 ? 'answer' : 'answers'}
                      </span>
                    </Link>
                  </li>
                ))}
              </ol>
            ) : (
              <p className="text-sm text-muted-foreground">
                {isLoading
                  ? 'Loading…'
                  : 'Ask questions in a chat to see which documents help most.'}
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <MessageSquareTextIcon className="size-4 text-primary" /> Recent chats
            </CardTitle>
          </CardHeader>
          <CardContent>
            {data?.recent_chats.length ? (
              <ul className="-mx-2 grid grid-cols-1 gap-0.5">
                {data.recent_chats.map((chat) => (
                  <li key={chat.id}>
                    <Link
                      to={`/chats/${chat.id}`}
                      className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm hover:bg-muted"
                    >
                      <span className="min-w-0 truncate font-medium">{chat.title}</span>
                      <span className="shrink-0 text-xs text-muted-foreground">
                        {formatDate(chat.updated_at)}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">
                {isLoading ? 'Loading…' : 'No chats yet. Start one with “New chat”.'}
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <FileTextIcon className="size-4 text-primary" /> Recent documents
            </CardTitle>
          </CardHeader>
          <CardContent>
            {data?.recent_documents.length ? (
              <ul className="-mx-2 grid grid-cols-1 gap-0.5">
                {data.recent_documents.map((document) => (
                  <li key={document.id}>
                    <Link
                      to={`/chats/${document.chat_id}`}
                      className="flex items-center justify-between gap-3 rounded-lg px-2 py-2 text-sm hover:bg-muted"
                    >
                      <span className="min-w-0 truncate font-medium" title={document.filename}>
                        {document.filename}
                      </span>
                      <Badge
                        variant={document.status === 'failed' ? 'destructive' : 'secondary'}
                        className="shrink-0"
                      >
                        {STATUS_LABELS[document.status]}
                      </Badge>
                    </Link>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted-foreground">
                {isLoading ? 'Loading…' : 'No documents yet. Upload them inside a chat.'}
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
