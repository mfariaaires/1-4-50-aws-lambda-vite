const dateFormatter = new Intl.DateTimeFormat('es-ES', {
  weekday: 'long',
  day: 'numeric',
  month: 'long',
  year: 'numeric',
});

export function Header() {
  const today = dateFormatter.format(new Date());

  return (
    <header className="text-center">
      <div className="flex items-center justify-between gap-4 border-b border-ink pb-2 text-[0.7rem] tracking-[0.2em] text-ink-soft uppercase">
        <span>Edición serverless</span>
        <span className="hidden sm:inline">Lambda · API Gateway · DynamoDB</span>
        <time dateTime={new Date().toISOString().slice(0, 10)} className="first-letter:uppercase">
          {today}
        </time>
      </div>
      <h1 className="mt-8 font-display text-5xl leading-none font-bold tracking-tight text-ink sm:text-7xl">
        Cuaderno de tareas
      </h1>
      <p className="mt-4 text-lg text-ink-soft italic">
        Lo pendiente, lo hecho y lo que queda por escribir.
      </p>
      <div className="mt-8 border-t-4 border-double border-ink" aria-hidden="true" />
    </header>
  );
}
