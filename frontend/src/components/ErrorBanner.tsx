import { useState } from 'react';

import { Spinner } from './TaskForm';

interface ErrorBannerProps {
  message: string;
  onRetry?: () => Promise<unknown>;
  onDismiss: () => void;
}

export function ErrorBanner({ message, onRetry, onDismiss }: ErrorBannerProps) {
  const [isRetrying, setIsRetrying] = useState(false);

  async function handleRetry() {
    if (!onRetry) return;
    setIsRetrying(true);
    try {
      await onRetry();
    } finally {
      setIsRetrying(false);
    }
  }

  return (
    <div
      role="alert"
      className="my-4 flex flex-col gap-3 border-l-4 border-accent bg-accent/5 px-4 py-3 text-ink sm:flex-row sm:items-center sm:justify-between"
    >
      <p className="text-sm">
        <span className="font-semibold text-accent">Error. </span>
        {message}
      </p>
      <div className="flex shrink-0 gap-2">
        {onRetry && (
          <button
            type="button"
            onClick={() => void handleRetry()}
            disabled={isRetrying}
            className="inline-flex items-center gap-2 rounded-sm bg-ink px-3 py-1.5 text-xs tracking-[0.15em] text-paper uppercase outline-none focus-visible:ring-4 focus-visible:ring-ink/30 disabled:opacity-60"
          >
            {isRetrying && <Spinner />}
            Reintentar
          </button>
        )}
        <button
          type="button"
          onClick={onDismiss}
          disabled={isRetrying}
          className="rounded-sm px-3 py-1.5 text-xs tracking-[0.15em] text-ink-soft uppercase hover:text-ink"
        >
          Cerrar
        </button>
      </div>
    </div>
  );
}
