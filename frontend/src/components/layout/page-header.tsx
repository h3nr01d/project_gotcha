type PageHeaderProps = { title: string; description?: React.ReactNode; actions?: React.ReactNode };

/** Page title, one line of context and the page's actions. */
export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-white">{title}</h1>
        {description && <p className="text-sm text-app-muted">{description}</p>}
      </div>
      {actions}
    </header>
  );
}
