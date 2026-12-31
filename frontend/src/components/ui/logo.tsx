/** Lines of code with one of them highlighted: an answer pointing at its source. */
export function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`inline-flex items-center gap-2.5 font-semibold ${className}`}>
      <svg viewBox="4 6 25 20" className="h-5 w-auto" aria-hidden="true">
        <g strokeWidth="2.5" strokeLinecap="round">
          <path d="M7 9.5h2M7 16h2M7 22.5h2" className="stroke-muted" />
          <path d="M13.5 9.5h11M13.5 22.5h7" className="stroke-soft" />
        </g>
        <rect x="11.5" y="13" width="15" height="6" rx="2" className="fill-accent" />
      </svg>
      Codebase Assistant
    </span>
  );
}
