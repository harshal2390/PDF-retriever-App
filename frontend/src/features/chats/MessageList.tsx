// The conversation: questions on the right, answers (Markdown with clickable citations) on the left.
import { FileSearchIcon, Loader2Icon } from 'lucide-react';
import { useEffect, useRef } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { Source } from './chatsApi';

/** A message on screen: saved ones come from the server; the question being answered is local. */
export interface DisplayedMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  sources: Source[];
}

interface Props {
  messages: DisplayedMessage[];
  isAnswering: boolean; // the last question is waiting for its answer
  emptyTitle: string;
  emptyText: string;
  onCitation: (sources: Source[], index: number) => void;
}

export default function MessageList({
  messages,
  isAnswering,
  emptyTitle,
  emptyText,
  onCitation,
}: Props) {
  const bottom = useRef<HTMLDivElement>(null);

  // Scroll down to the newest message (and to "Thinking…" while waiting).
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: 'end' });
  }, [messages.length, isAnswering]);

  if (messages.length === 0) {
    return (
      <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
        <div className="flex size-12 items-center justify-center rounded-xl bg-primary/10 text-primary">
          <FileSearchIcon className="size-6" />
        </div>
        <h2 className="text-lg font-medium">{emptyTitle}</h2>
        <p className="max-w-sm text-sm text-muted-foreground">{emptyText}</p>
      </div>
    );
  }

  return (
    <div className="flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-3xl flex-col gap-6 px-4 py-6 md:px-6">
        {messages.map((message) => {
          if (message.role === 'user') {
            return (
              <div
                key={message.id}
                className="max-w-[85%] self-end rounded-2xl rounded-br-sm bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground"
              >
                {message.content}
              </div>
            );
          }
          // Citations become links that render as small superscript buttons: "[2]" →
          // "[2](#source-2)". gpt-oss sometimes writes its own form "【2】" or "【2†L1-L3】"
          // despite the prompt, so that is accepted too. A number without a matching source
          // stays plain text.
          // The usual style (as on Wikipedia) is a citation right after the word and after the
          // punctuation: the model writes "views [7][9].", we show "views.⁷⁹". So the space
          // before a run of citations is dropped (it can't wrap onto its own line), and a
          // punctuation mark right after it moves in front.
          const content = message.content.replace(
            /[ \t]*((?:【\d+[^】]*】|\[\d+\](?!\())+)([.,;:!?]?)/g,
            (match, citations: string, punctuation: string) => {
              let hasSource = false;
              const links = citations.replace(
                /【(\d+)[^】]*】|\[(\d+)\]/g,
                (citation, oss, plain) => {
                  const number = Number(oss ?? plain);
                  if (number < 1 || number > message.sources.length) return citation;
                  hasSource = true;
                  return `[${number}](#source-${number})`;
                },
              );
              return hasSource ? `${punctuation}${links}` : match;
            },
          );
          return (
            <div key={message.id} className="answer text-sm leading-relaxed">
              {/* No raw HTML: react-markdown ignores HTML in the text unless a plugin allows it.
                  remark-gfm adds GitHub Markdown: tables, strikethrough, task lists. */}
              <Markdown
                remarkPlugins={[remarkGfm]}
                components={{
                  a: ({ href, children }) => {
                    if (href?.startsWith('#source-')) {
                      const number = Number(href.slice('#source-'.length));
                      return (
                        <sup className="citation">
                          <button
                            type="button"
                            onClick={() => onCitation(message.sources, number)}
                            aria-label={`Show source ${number}`}
                          >
                            {number}
                          </button>
                        </sup>
                      );
                    }
                    return (
                      <a href={href} target="_blank" rel="noreferrer">
                        {children}
                      </a>
                    );
                  },
                }}
              >
                {content}
              </Markdown>
              {message.sources.length > 0 && (
                <button
                  type="button"
                  className="mt-2 text-xs text-muted-foreground hover:text-foreground hover:underline"
                  onClick={() => onCitation(message.sources, 1)}
                >
                  {message.sources.length} {message.sources.length === 1 ? 'source' : 'sources'}
                </button>
              )}
            </div>
          );
        })}
        {isAnswering && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2Icon className="size-4 animate-spin" />
            Thinking…
          </p>
        )}
        <div ref={bottom} />
      </div>
    </div>
  );
}
