// The sources of one answer: which document and page or section, the passage, and a way to
// open the original file. Web sources show their title, link and snippet.
import { ExternalLinkIcon, FileTextIcon, GlobeIcon, XIcon } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { toast } from 'sonner';
import { Button } from '@/components/ui/button';
import { useLazyGetViewUrlQuery } from '@/features/documents/documentsApi';
import { toApiError } from '@/lib/axios';
import { cn } from '@/lib/utils';
import type { DocumentSource, Source } from './chatsApi';

interface Props {
  sources: Source[];
  activeIndex: number; // the citation that was clicked
  onClose: () => void;
}

export default function SourcesPanel({ sources, activeIndex, onClose }: Props) {
  const list = useRef<HTMLUListElement>(null);
  const [getViewUrl] = useLazyGetViewUrlQuery();

  // Bring the clicked source into view (the list can be long).
  useEffect(() => {
    list.current
      ?.querySelector(`[data-index="${activeIndex}"]`)
      ?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }, [activeIndex, sources]);

  async function openSource(source: DocumentSource) {
    // Same rules as the documents panel: the tab opens during the click (or it would be
    // blocked as a pop-up), PDFs open at the cited page, other types download.
    const tab = source.file_type === 'pdf' ? window.open('', '_blank') : null;
    try {
      const { url } = await getViewUrl(source.document_id).unwrap();
      if (tab) {
        tab.opener = null;
        tab.location.href = source.page_number ? `${url}#page=${source.page_number}` : url;
      } else {
        window.location.assign(url);
      }
    } catch (error) {
      tab?.close();
      // The answer keeps a copy of its sources, but the file may have been deleted since.
      toast.error(toApiError(error).message);
    }
  }

  return (
    <section className="flex min-h-0 flex-col gap-3 p-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-sm font-semibold">Sources</h2>
        <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="Close sources">
          <XIcon />
        </Button>
      </div>
      <ul ref={list} className="-mx-1 flex min-h-0 flex-col gap-2 overflow-y-auto px-1">
        {sources.map((source) => (
          <li
            key={source.index}
            data-index={source.index}
            className={cn(
              'rounded-lg border p-3 text-sm transition-colors',
              source.index === activeIndex && 'border-primary/60 bg-primary/5',
            )}
          >
            <div className="flex items-start gap-2">
              <span className="flex size-5 shrink-0 items-center justify-center rounded bg-muted text-xs font-medium">
                {source.index}
              </span>
              {source.type === 'document' ? (
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-1.5 font-medium">
                    <FileTextIcon className="size-3.5 shrink-0 text-muted-foreground" />
                    <span className="truncate" title={source.filename}>
                      {source.filename}
                    </span>
                  </p>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {[source.page_number && `Page ${source.page_number}`, source.heading]
                      .filter(Boolean)
                      .join(' · ')}
                  </p>
                </div>
              ) : (
                <div className="min-w-0 flex-1">
                  <a
                    href={source.url}
                    target="_blank"
                    rel="noreferrer"
                    className="flex items-center gap-1.5 font-medium hover:underline"
                  >
                    <GlobeIcon className="size-3.5 shrink-0 text-muted-foreground" />
                    <span className="truncate">{source.title}</span>
                  </a>
                  <p className="mt-0.5 truncate text-xs text-muted-foreground">
                    {new URL(source.url).hostname}
                  </p>
                </div>
              )}
            </div>
            <p className="mt-2 line-clamp-[12] text-xs leading-relaxed whitespace-pre-wrap text-muted-foreground">
              {source.content}
            </p>
            {source.type === 'document' && (
              <Button
                variant="outline"
                size="sm"
                className="mt-2"
                onClick={() => void openSource(source)}
              >
                <ExternalLinkIcon /> Open file
              </Button>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
