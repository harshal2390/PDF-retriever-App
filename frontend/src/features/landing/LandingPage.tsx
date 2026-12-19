import {
  ArrowRightIcon,
  CheckIcon,
  ChevronDownIcon,
  FileSearchIcon,
  FileTextIcon,
  FileUpIcon,
  GlobeIcon,
  LayersIcon,
  LockIcon,
  MessageSquareQuoteIcon,
  QuoteIcon,
  SearchCheckIcon,
  SparklesIcon,
  ZapIcon,
  type LucideIcon,
} from 'lucide-react';
import { Link } from 'react-router';
import { useAppSelector } from '@/app/store';
import { Logo, ThemeToggle } from '@/components/shared';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { selectIsLoggedIn } from '@/features/auth/authSlice';

/**
 * Public home page (/). Small sections are local functions in this file;
 * their text lives in the constants below so it's easy to edit.
 */

// ---------------------------------------------------------------- content

const CURRENT_YEAR = new Date().getFullYear();

const NAV_LINKS = [
  { href: '#how-it-works', label: 'How it works' },
  { href: '#features', label: 'Features' },
  { href: '#under-the-hood', label: 'Under the hood' },
  { href: '#faq', label: 'FAQ' },
];

const STEPS: { icon: LucideIcon; title: string; text: string }[] = [
  {
    icon: FileUpIcon,
    title: 'Upload your documents',
    text: 'Create a chat and add PDFs, Word files, Markdown or text. Each file is indexed in the background.',
  },
  {
    icon: MessageSquareQuoteIcon,
    title: 'Ask in plain language',
    text: 'Ask anything about your files. The answer streams in within seconds, in your language.',
  },
  {
    icon: SearchCheckIcon,
    title: 'Check every claim',
    text: 'Each statement cites its source. Click a citation to read the passage or open the original file.',
  },
];

const FEATURES: { icon: LucideIcon; title: string; text: string }[] = [
  {
    icon: QuoteIcon,
    title: 'Citations on every answer',
    text: 'Numbered citations point to the document, the page or section, and the exact passage.',
  },
  {
    icon: FileSearchIcon,
    title: 'Hybrid search',
    text: 'Meaning-based and keyword search work together, so names, codes and numbers are found too.',
  },
  {
    icon: FileTextIcon,
    title: 'Open the original',
    text: 'PDFs open at the cited page, so you can see the source in its full context.',
  },
  {
    icon: LayersIcon,
    title: 'One chat, many files',
    text: 'Ask across up to 20 documents at once and compare what they say.',
  },
  {
    icon: GlobeIcon,
    title: 'Web search when you want it',
    text: 'Off by default. Turn it on for a question to add fresh results from the web, cited the same way.',
  },
  {
    icon: LockIcon,
    title: 'Private by design',
    text: 'Files are stored in a private bucket and opened only through short-lived links. Only you see your chats.',
  },
];

const PIPELINE = [
  { title: 'Parse', text: 'Docling reads the structure: headings, lists, tables, pages.' },
  { title: 'Chunk', text: 'Text is split along that structure, keeping page and heading.' },
  { title: 'Embed', text: 'An open-source model turns each chunk into a meaning vector.' },
  { title: 'Retrieve', text: 'Vector and keyword search run together and are merged.' },
  { title: 'Rerank', text: 'A second model reads question and chunk side by side.' },
  { title: 'Answer', text: 'The best passages go to the model, which answers with citations.' },
];

const FAQS = [
  {
    q: 'Which files can I upload?',
    a: 'PDF, Word (.docx), Markdown (.md) and plain text (.txt), up to 20 MB each and 20 per chat. Scanned PDFs and images are not supported yet, because they need text recognition (OCR).',
  },
  {
    q: 'How do I know an answer is correct?',
    a: 'Every claim carries a citation like [1]. Click it to read the exact passage the answer is based on, or open the original file at that page.',
  },
  {
    q: 'What happens if my documents don’t contain the answer?',
    a: 'The assistant says it couldn’t find enough information instead of guessing.',
  },
  {
    q: 'Does DocuMind search the internet?',
    a: 'Only when you turn on web search for a question. It is off by default, and web sources are cited just like your documents.',
  },
  {
    q: 'Who can see my documents?',
    a: 'Only you. Files are kept in a private storage bucket and are opened through links that expire after a few minutes.',
  },
  {
    q: 'Which AI models are used?',
    a: 'Answers come from open models served by Groq, and you can pick the model. Search uses an open-source embedding model that runs on our own server.',
  },
];

// ---------------------------------------------------------------- sections

function Header() {
  const isLoggedIn = useAppSelector(selectIsLoggedIn);

  return (
    <header className="sticky top-0 z-40 border-b border-transparent bg-background/70 backdrop-blur-lg supports-[backdrop-filter]:border-border/50">
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-6 px-4 md:px-6">
        <Logo />
        <nav className="hidden items-center gap-6 text-sm text-muted-foreground md:flex">
          {NAV_LINKS.map((link) => (
            <a key={link.href} href={link.href} className="transition-colors hover:text-foreground">
              {link.label}
            </a>
          ))}
        </nav>
        <div className="ml-auto flex items-center gap-2">
          <ThemeToggle />
          {isLoggedIn ? (
            <Button asChild>
              <Link to="/dashboard">Go to dashboard</Link>
            </Button>
          ) : (
            <>
              <Button variant="ghost" asChild className="hidden sm:inline-flex">
                <Link to="/login">Log in</Link>
              </Button>
              <Button asChild>
                <Link to="/register">Get started</Link>
              </Button>
            </>
          )}
        </div>
      </div>
    </header>
  );
}

/** A non-interactive preview of a chat answer with citations: the product in one picture. */
function ProductPreview() {
  return (
    <div className="relative mx-auto w-full max-w-md lg:max-w-none">
      <div className="absolute -inset-6 -z-10 rounded-[2rem] bg-primary/20 blur-3xl" />

      <div className="rounded-2xl border bg-card p-5 shadow-2xl shadow-primary/10 md:p-6">
        <div className="flex items-center justify-between gap-4">
          <p className="font-semibold">Q3 vendor contracts</p>
          <Badge variant="secondary" className="gap-1 font-normal">
            <FileTextIcon className="size-3" /> 3 documents
          </Badge>
        </div>

        <div className="mt-5 space-y-3 text-sm">
          <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-sm bg-primary px-3 py-2 text-primary-foreground">
            What is the notice period for ending the Acme contract?
          </p>
          <div className="w-fit max-w-[92%] rounded-2xl rounded-bl-sm bg-muted px-3 py-2 leading-relaxed">
            Either party can end the agreement with{' '}
            <span className="font-medium">60 days’ written notice</span>
            <CitationChip n={1} />. Ending early within the first year adds a fee of one month’s
            charges
            <CitationChip n={2} />.
          </div>
        </div>

        <div className="mt-5 rounded-xl border bg-background/60 p-4">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span className="flex items-center gap-1.5 font-medium text-foreground">
              <CitationChip n={1} /> acme-msa-2026.pdf
            </span>
            <span>Page 7 · Termination</span>
          </div>
          <p className="mt-2 text-xs leading-relaxed text-muted-foreground">
            “…either Party may terminate this Agreement for convenience upon sixty (60) days’ prior
            written notice to the other Party…”
          </p>
        </div>
      </div>

      <div className="absolute -top-14 -right-2 hidden items-center gap-3 rounded-xl border bg-card px-4 py-3 shadow-lg sm:flex md:-right-8">
        <span className="flex size-8 items-center justify-center rounded-full bg-primary/15 text-primary">
          <CheckIcon className="size-4" />
        </span>
        <div>
          <p className="text-sm font-medium">acme-msa-2026.pdf indexed</p>
          <p className="text-xs text-muted-foreground">42 pages · ready to ask</p>
        </div>
      </div>

      <div className="absolute -bottom-5 -left-2 hidden items-center gap-2 rounded-full border bg-card px-4 py-2 text-sm shadow-lg sm:flex md:-left-8">
        <ZapIcon className="size-4 text-primary" />
        Answer streamed in <span className="font-semibold">1.8 s</span>
      </div>
    </div>
  );
}

function CitationChip({ n }: { n: number }) {
  return (
    <span className="mx-0.5 inline-flex size-4 items-center justify-center rounded bg-primary/15 align-text-top text-[10px] font-semibold text-primary">
      {n}
    </span>
  );
}

function Hero() {
  return (
    <section className="relative overflow-hidden">
      <div className="pointer-events-none absolute inset-0 -z-10 [background-image:linear-gradient(to_right,var(--border)_1px,transparent_1px),linear-gradient(to_bottom,var(--border)_1px,transparent_1px)] [background-size:56px_56px] [mask-image:radial-gradient(ellipse_70%_60%_at_50%_0%,black,transparent)]" />
      <div className="pointer-events-none absolute top-0 left-1/2 -z-10 h-[28rem] w-[56rem] -translate-x-1/2 rounded-full bg-primary/15 blur-3xl" />

      <div className="mx-auto grid max-w-6xl items-center gap-16 px-4 pt-16 pb-24 md:px-6 md:pt-24 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <Badge
            variant="outline"
            className="gap-2 rounded-full bg-background/60 px-3 py-1 font-normal backdrop-blur"
          >
            <SparklesIcon className="size-3.5 text-primary" />
            Answers you can check, not just trust
          </Badge>
          <h1 className="mt-6 text-4xl font-semibold tracking-tight text-balance sm:text-5xl lg:text-6xl">
            Chat with your documents. <span className="text-primary">See every source.</span>
          </h1>
          <p className="mt-6 max-w-xl text-lg text-pretty text-muted-foreground">
            Upload contracts, reports, papers or notes and ask questions in plain language. DocuMind
            answers from your files and cites the exact page and passage for every claim.
          </p>
          <div className="mt-8 flex flex-col gap-3 sm:flex-row">
            <Button size="lg" asChild className="h-11 px-6">
              <Link to="/register">
                Start for free <ArrowRightIcon />
              </Link>
            </Button>
            <Button size="lg" variant="outline" asChild className="h-11 px-6">
              <a href="#how-it-works">See how it works</a>
            </Button>
          </div>
          <ul className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted-foreground">
            {['PDF, Word, Markdown, text', 'Citations on every answer', 'Private storage'].map(
              (item) => (
                <li key={item} className="flex items-center gap-1.5">
                  <CheckIcon className="size-4 text-primary" /> {item}
                </li>
              ),
            )}
          </ul>
        </div>

        <ProductPreview />
      </div>
    </section>
  );
}

function SectionHeading({
  eyebrow,
  title,
  text,
}: {
  eyebrow: string;
  title: string;
  text: string;
}) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className="text-sm font-medium text-primary">{eyebrow}</p>
      <h2 className="mt-2 text-3xl font-semibold tracking-tight text-balance md:text-4xl">
        {title}
      </h2>
      <p className="mt-4 text-pretty text-muted-foreground">{text}</p>
    </div>
  );
}

function HowItWorks() {
  return (
    <section id="how-it-works" className="scroll-mt-20 border-t bg-muted/30 py-24">
      <div className="mx-auto max-w-6xl px-4 md:px-6">
        <SectionHeading
          eyebrow="How it works"
          title="From file to verified answer in three steps"
          text="No setup and no prompt tricks. Upload, ask, and check the sources."
        />
        <ol className="mt-14 grid gap-6 md:grid-cols-3">
          {STEPS.map(({ icon: Icon, title, text }, index) => (
            <li key={title} className="relative rounded-2xl border bg-card p-6">
              <span className="absolute top-6 right-6 text-sm font-medium text-muted-foreground tabular-nums">
                0{index + 1}
              </span>
              <span className="flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary">
                <Icon className="size-5" />
              </span>
              <h3 className="mt-5 font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Features() {
  return (
    <section id="features" className="scroll-mt-20 py-24">
      <div className="mx-auto max-w-6xl px-4 md:px-6">
        <SectionHeading
          eyebrow="Features"
          title="Built for answers you can rely on"
          text="Everything is designed around one idea: you should be able to verify what you read."
        />
        <div className="mt-14 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map(({ icon: Icon, title, text }) => (
            <div
              key={title}
              className="rounded-2xl border bg-card p-6 transition-shadow hover:shadow-md"
            >
              <Icon className="size-5 text-primary" />
              <h3 className="mt-4 font-semibold">{title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">{text}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

function UnderTheHood() {
  return (
    <section id="under-the-hood" className="scroll-mt-20 border-t bg-muted/30 py-24">
      <div className="mx-auto max-w-6xl px-4 md:px-6">
        <SectionHeading
          eyebrow="Under the hood"
          title="A retrieval pipeline, not a guess"
          text="Each answer is built from the passages that best match your question, found in two ways and ranked twice."
        />
        <ol className="mt-14 grid gap-4 sm:grid-cols-2 lg:grid-cols-6">
          {PIPELINE.map((step, index) => (
            <li key={step.title} className="rounded-2xl border bg-card p-5">
              <span className="flex size-7 items-center justify-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">
                {index + 1}
              </span>
              <h3 className="mt-4 font-semibold">{step.title}</h3>
              <p className="mt-1.5 text-sm leading-relaxed text-muted-foreground">{step.text}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

function Faq() {
  return (
    <section id="faq" className="scroll-mt-20 py-24">
      <div className="mx-auto max-w-3xl px-4 md:px-6">
        <SectionHeading
          eyebrow="FAQ"
          title="Questions, answered"
          text="The basics about files, sources and privacy."
        />
        <div className="mt-12 space-y-3">
          {FAQS.map(({ q, a }) => (
            <details key={q} className="group rounded-xl border bg-card px-5 py-4 open:shadow-sm">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 font-medium [&::-webkit-details-marker]:hidden">
                {q}
                <ChevronDownIcon className="size-4 shrink-0 text-muted-foreground transition-transform group-open:rotate-180" />
              </summary>
              <p className="mt-3 text-sm leading-relaxed text-muted-foreground">{a}</p>
            </details>
          ))}
        </div>
      </div>
    </section>
  );
}

function FinalCta() {
  return (
    <section className="mx-auto max-w-6xl px-4 pb-24 md:px-6">
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-indigo-600 to-indigo-800 px-6 py-16 text-center text-white md:px-16">
        <div className="pointer-events-none absolute -top-24 -right-24 size-72 rounded-full bg-white/10 blur-2xl" />
        <h2 className="relative text-3xl font-semibold tracking-tight text-balance md:text-4xl">
          Stop searching. Start asking.
        </h2>
        <p className="relative mx-auto mt-4 max-w-xl text-indigo-50/90">
          Turn a folder of documents into answers you can trace back to the page.
        </p>
        <div className="relative mt-8 flex flex-col justify-center gap-3 sm:flex-row">
          <Button
            size="lg"
            asChild
            className="h-11 bg-white px-6 text-indigo-800 hover:bg-indigo-50"
          >
            <Link to="/register">
              Create your free account <ArrowRightIcon />
            </Link>
          </Button>
          <Button
            size="lg"
            variant="outline"
            asChild
            className="h-11 border-white/40 bg-transparent px-6 text-white hover:bg-white/10 hover:text-white"
          >
            <Link to="/login">Log in</Link>
          </Button>
        </div>
      </div>
    </section>
  );
}

function Footer() {
  return (
    <footer className="border-t">
      <div className="mx-auto flex max-w-6xl flex-col gap-6 px-4 py-10 md:flex-row md:items-center md:justify-between md:px-6">
        <div>
          <Logo />
          <p className="mt-3 max-w-sm text-sm text-muted-foreground">
            Chat with your documents and see every source.
          </p>
        </div>
        <nav className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-muted-foreground">
          {NAV_LINKS.map((link) => (
            <a key={link.href} href={link.href} className="hover:text-foreground">
              {link.label}
            </a>
          ))}
        </nav>
      </div>
      <div className="border-t">
        <p className="mx-auto max-w-6xl px-4 py-6 text-xs text-muted-foreground md:px-6">
          © {CURRENT_YEAR} DocuMind AI
        </p>
      </div>
    </footer>
  );
}

// ---------------------------------------------------------------- page

export default function LandingPage() {
  return (
    <div className="min-h-svh bg-background">
      <Header />
      <main>
        <Hero />
        <HowItWorks />
        <Features />
        <UnderTheHood />
        <Faq />
        <FinalCta />
      </main>
      <Footer />
    </div>
  );
}
