type PagePlaceholderProps = { title: string; description: string; issue: string };

/** Stand-in body for routes whose screens land in later P4/P5 issues. */
export function PagePlaceholder({ title, description, issue }: PagePlaceholderProps) {
  return (
    <section aria-labelledby="page-title" className="max-w-2xl space-y-2">
      <h1 id="page-title" className="text-2xl font-semibold tracking-tight text-white">
        {title}
      </h1>
      <p className="text-sm text-app-muted">{description}</p>
      <p className="text-xs text-app-muted">Coming in {issue}.</p>
    </section>
  );
}
