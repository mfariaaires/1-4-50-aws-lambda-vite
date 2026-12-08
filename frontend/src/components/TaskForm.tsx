import { useId, useState, type SubmitEvent } from 'react';

import { titleLength, validateTitle } from '../hooks/useTasks';
import { TITLE_MAX_LENGTH } from '../types/task';

interface TaskFormProps {
  onCreate: (title: string) => Promise<boolean>;
  isCreating: boolean;
}

export function TaskForm({ onCreate, isCreating }: TaskFormProps) {
  const [value, setValue] = useState('');
  const [error, setError] = useState<string | null>(null);
  const inputId = useId();
  const hintId = useId();
  const errorId = useId();

  const length = titleLength(value);
  const isTooLong = length > TITLE_MAX_LENGTH;

  async function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const validationError = validateTitle(value);
    if (validationError) {
      setError(validationError);
      return;
    }
    setError(null);
    if (await onCreate(value)) {
      setValue('');
    }
  }

  return (
    <form
      onSubmit={(event) => void handleSubmit(event)}
      noValidate
      className="py-6"
      aria-label="Nueva tarea"
    >
      <label
        htmlFor={inputId}
        className="mb-3 block font-display text-xl font-semibold text-ink italic"
      >
        Nueva entrada
      </label>
      <div className="flex flex-col gap-3 sm:flex-row">
        <input
          id={inputId}
          type="text"
          value={value}
          onChange={(event) => {
            setValue(event.target.value);
            if (error) setError(null);
          }}
          placeholder="¿Qué hay que hacer?"
          autoComplete="off"
          disabled={isCreating}
          aria-invalid={error !== null || isTooLong}
          aria-describedby={`${hintId} ${error ? errorId : ''}`.trim()}
          className="min-w-0 flex-1 rounded-sm border border-rule bg-paper-light px-4 py-3 text-lg text-ink transition outline-none placeholder:text-ink-faint focus:border-ink focus:ring-4 focus:ring-ink/15 disabled:opacity-60 aria-invalid:border-accent"
        />
        <button
          type="submit"
          disabled={isCreating}
          className="inline-flex items-center justify-center gap-2 rounded-sm bg-ink px-6 py-3 text-sm font-semibold tracking-[0.15em] text-paper uppercase transition outline-none hover:bg-ink/85 focus-visible:ring-4 focus-visible:ring-ink/30 disabled:cursor-wait disabled:opacity-70"
        >
          {isCreating && <Spinner />}
          {isCreating ? 'Añadiendo…' : 'Añadir'}
        </button>
      </div>
      <div className="mt-2 flex items-start justify-between gap-4 text-sm">
        <p id={errorId} role={error ? 'alert' : undefined} className="min-h-5 text-accent">
          {error}
        </p>
        <p
          id={hintId}
          className={`shrink-0 tabular-nums ${isTooLong ? 'font-semibold text-accent' : 'text-ink-faint'}`}
        >
          {length}/{TITLE_MAX_LENGTH}
        </p>
      </div>
    </form>
  );
}

export function Spinner() {
  return (
    <span
      aria-hidden="true"
      className="inline-block size-3.5 animate-spin rounded-full border-2 border-current border-r-transparent"
    />
  );
}
