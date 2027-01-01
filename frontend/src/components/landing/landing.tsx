import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { buttonClass } from "@/components/ui/button";
import { GitHubMark } from "@/components/ui/github-mark";
import { Logo } from "@/components/ui/logo";
import { LOGIN_URL } from "@/lib/api";
import { ExampleAnswer } from "./example-answer";

const big = "px-5 py-3 text-base";

const steps = [
  {
    title: "Connect",
    text: "Choose a Python repository. Access is read-only, and its code is never run.",
  },
  {
    title: "Index",
    text: "Your code is split into functions and classes, so it can be searched by meaning and by name.",
  },
  {
    title: "Ask",
    text: "Get an answer with its sources, or a plain “not enough evidence” when the code doesn’t say.",
  },
];

export function Landing({
  notice,
  hasSession,
}: {
  notice: string | undefined;
  hasSession: boolean;
}) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-6xl flex-col px-5 sm:px-8">
      <header className="py-6">
        <Logo />
      </header>

      <main className="flex flex-1 flex-col justify-center gap-16 py-8 lg:py-12">
        <div className="grid items-center gap-12 lg:grid-cols-[1fr_1.1fr] lg:gap-16">
          <div>
            <h1 className="text-4xl leading-[1.08] font-bold tracking-tight text-balance sm:text-5xl">
              Ask your codebase.
              <br />
              <span className="text-accent">Check the answer.</span>
            </h1>
            <p className="mt-5 max-w-[46ch] text-lg leading-relaxed text-soft">
              Ask questions about a GitHub repository in plain English. Every answer
              links to the exact files and lines it came from.
            </p>

            {notice && (
              <p role="status" className="mt-6 text-sm text-accent">
                {notice}
              </p>
            )}
            <div className="mt-8 flex flex-wrap gap-3">
              {hasSession && (
                // A page load, because the workspace needs a fresh start.
                <a href="/app" className={buttonClass("primary", big)}>
                  Open your workspace
                  <ArrowRight className="size-4" aria-hidden="true" />
                </a>
              )}
              <Link
                href="/demo"
                className={buttonClass(hasSession ? "secondary" : "primary", big)}
              >
                Try the demo
                {!hasSession && <ArrowRight className="size-4" aria-hidden="true" />}
              </Link>
              {!hasSession && (
                <a href={LOGIN_URL} className={buttonClass("secondary", big)}>
                  <GitHubMark className="size-5" />
                  Sign in with GitHub
                </a>
              )}
            </div>
            {!hasSession && (
              <p className="mt-4 text-sm text-soft">
                Ask the demo about this project’s own code, no account needed. Signing in is by
                invitation.
              </p>
            )}
            <p className="mt-5 max-w-[52ch] text-sm leading-relaxed text-muted">
              Code you index is sent to Voyage AI to make it searchable. Your questions,
              with the code found for them, are sent to Groq to write the answer.
            </p>
          </div>

          <ExampleAnswer />
        </div>

        <ol className="grid gap-8 border-t border-line pt-8 sm:grid-cols-3">
          {steps.map((step) => (
            <li key={step.title}>
              <h2 className="font-semibold">{step.title}</h2>
              <p className="mt-1.5 text-sm leading-relaxed text-soft">{step.text}</p>
            </li>
          ))}
        </ol>
      </main>
    </div>
  );
}
