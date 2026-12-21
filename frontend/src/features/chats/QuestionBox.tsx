// The question box under the conversation: text, web search toggle, model picker and Send.
import { ArrowUpIcon, GlobeIcon, Loader2Icon } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Button } from '@/components/ui/button';
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectLabel,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select';
import { Textarea } from '@/components/ui/textarea';
import { cn } from '@/lib/utils';

interface Props {
  models: string[];
  model: string;
  onModelChange: (model: string) => void;
  webSearch: boolean;
  onWebSearchChange: (on: boolean) => void;
  isAnswering: boolean;
  disabledReason: string | null; // why asking isn't possible yet, shown as the placeholder
  /** Asks the question; resolves false when it failed, so the text comes back for a retry. */
  onAsk: (question: string) => Promise<boolean>;
}

export default function QuestionBox({
  models,
  model,
  onModelChange,
  webSearch,
  onWebSearchChange,
  isAnswering,
  disabledReason,
  onAsk,
}: Props) {
  const [question, setQuestion] = useState('');
  const canSend = !isAnswering && !disabledReason && question.trim().length > 0;

  async function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!canSend) return;
    const text = question.trim();
    setQuestion('');
    const asked = await onAsk(text);
    if (!asked) setQuestion(text);
  }

  return (
    <form onSubmit={submit} className="mx-auto w-full max-w-3xl px-4 pb-4 md:px-6">
      <div className="rounded-2xl border bg-background shadow-sm focus-within:ring-3 focus-within:ring-ring/30">
        <Textarea
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          onKeyDown={(event) => {
            // Enter sends; Shift+Enter starts a new line.
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault();
              void submit();
            }
          }}
          placeholder={disabledReason ?? 'Ask a question about your documents…'}
          disabled={Boolean(disabledReason)}
          maxLength={4000}
          rows={1}
          aria-label="Your question"
          className="max-h-48 min-h-12 resize-none border-0 bg-transparent! px-4 pt-3 shadow-none focus-visible:ring-0"
        />
        <div className="flex items-center gap-1 px-2 pb-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            aria-pressed={webSearch}
            onClick={() => onWebSearchChange(!webSearch)}
            title={webSearch ? 'Web search is on' : 'Also search the web'}
            className={cn(webSearch && 'bg-primary/10 text-primary hover:bg-primary/15')}
          >
            <GlobeIcon /> Web
          </Button>
          <Select value={model} onValueChange={onModelChange}>
            <SelectTrigger
              size="sm"
              aria-label="Answer model"
              title="Answer model"
              className="border-0 bg-transparent! shadow-none hover:bg-muted"
            >
              {/* The button shows the short name ("gpt-oss-120b"); the list shows full names. */}
              <SelectValue>{model.split('/').at(-1)}</SelectValue>
            </SelectTrigger>
            <SelectContent position="popper" align="start" className="min-w-56">
              <SelectGroup>
                <SelectLabel>Answer model</SelectLabel>
                {models.map((name) => (
                  <SelectItem key={name} value={name}>
                    {name}
                  </SelectItem>
                ))}
              </SelectGroup>
            </SelectContent>
          </Select>
          <div className="flex-1" />
          <Button type="submit" size="icon" disabled={!canSend} aria-label="Send" title="Send">
            {isAnswering ? <Loader2Icon className="animate-spin" /> : <ArrowUpIcon />}
          </Button>
        </div>
      </div>
    </form>
  );
}
