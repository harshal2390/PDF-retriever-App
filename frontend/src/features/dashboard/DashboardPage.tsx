import { MessageSquareText, Upload } from 'lucide-react';

import { useGetMeQuery } from '@/features/auth/authApi';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';

/** Home page. Counts and recent chats/documents arrive in Slice 4 (GET /api/dashboard). */
export default function DashboardPage() {
  const { data: user } = useGetMeQuery();

  return (
    <div className="mx-auto max-w-4xl p-6 md:p-10">
      <h1 className="text-2xl font-semibold tracking-tight">Welcome, {user?.name}</h1>
      <p className="mt-1 text-muted-foreground">
        Upload documents into a chat and ask questions. Every answer cites its sources.
      </p>

      <div className="mt-8 grid gap-4 sm:grid-cols-2">
        <Card>
          <CardHeader>
            <Upload className="mb-2 size-5 text-primary" />
            <CardTitle>Upload documents</CardTitle>
            <CardDescription>PDF, Word, Markdown and text files.</CardDescription>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Each chat has its own documents, indexed for search in a few seconds.
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <MessageSquareText className="mb-2 size-5 text-primary" />
            <CardTitle>Ask with citations</CardTitle>
            <CardDescription>Answers point to the exact page and passage.</CardDescription>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            Click a citation to see the source, or open the original file.
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
