import { useId, useState, type KeyboardEvent } from 'react';

import { validateTitle, type BusyAction } from '../hooks/useTasks';
import type { Task } from '../types/task';
import { Spinner } from './TaskForm';

interface TaskItemProps {
  task: Task;
  busy?: BusyAction;
  onToggle: (task: Task) => Promise<boolean>;
  onRename: (id: string, title: string) => Promise<boolean>;
  onDelete: (id: string) => Promise<boolean>;
}

const dateFormatter = new Intl.DateTimeFormat('es-ES', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
});

const actionClass =
  'text-ink-soft hover:text-ink focus-visible:ring-ink/25 rounded-sm px-2 py-1 text-xs tracking-[0.15em] uppercase transition outline-none focus-visible:ring-4 disabled:opacity-40';

export function TaskItem({ task, busy, onToggle, onRename, onDelete }: TaskItemProps) {
  const [isEditing, setIsEditing] = useState(false);
  const [draft, setDraft] = useState(task.title);
  const [error, setError] = useState<string | null>(null);
  const checkboxId = useId();
  const errorId = useId();
  const isBusy = busy !== undefined;

  function startEditing() {
    setDraft(task.title);
    setError(null);
    setIsEditing(true);
  }

  function cancelEditing() {
    setIsEditing(false);
    setError(null);
  }

  async function save() {
    const validationError = validateTitle(draft);
    if (validationError) {
      setError(validationError);
      return;
    }
    if (draft.trim() === task.title) {
      cancelEditing();
      return;
    }
    if (await onRename(task.id, draft)) {
      setIsEditing(false);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter') {
      event.preventDefault();
      void save();
    } else if (event.key === 'Escape') {
      event.preventDefault();
      cancelEditing();
    }
  }

  return (
    <li
      aria-busy={isBusy}
      className={`group flex items-start gap-4 border-b border-rule py-4 transition-opacity ${
        busy === 'deleting' ? 'opacity-50' : ''
      }`}
    >
      <input
        id={checkboxId}
        type="checkbox"
        checked={task.completed}
        onChange={() => void onToggle(task)}
        disabled={isBusy || isEditing}
        aria-label={
          task.completed
            ? `Marcar «${task.title}» como pendiente`
            : `Marcar «${task.title}» como completada`
        }
        className="mt-1.5 size-5 shrink-0 cursor-pointer appearance-none rounded-sm border-2 border-ink-soft bg-[length:0.9rem] bg-center bg-no-repeat transition outline-none checked:border-ink checked:bg-ink checked:bg-[url(/check.svg)] focus-visible:ring-4 focus-visible:ring-ink/25 disabled:cursor-not-allowed disabled:opacity-50"
      />

      <div className="min-w-0 flex-1">
        {isEditing ? (
          <div>
            <input
              type="text"
              value={draft}
              onChange={(event) => {
                setDraft(event.target.value);
                if (error) setError(null);
              }}
              onKeyDown={handleKeyDown}
              disabled={isBusy}
              autoFocus
              aria-label="Editar título"
              aria-invalid={error !== null}
              aria-describedby={error ? errorId : undefined}
              className="w-full rounded-sm border border-ink bg-paper-light px-3 py-1.5 text-lg text-ink outline-none focus:ring-4 focus:ring-ink/15 disabled:opacity-60 aria-invalid:border-accent"
            />
            {error && (
              <p id={errorId} role="alert" className="mt-1 text-sm text-accent">
                {error}
              </p>
            )}
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                onClick={() => void save()}
                disabled={isBusy}
                className="inline-flex items-center gap-2 rounded-sm bg-ink px-3 py-1 text-xs tracking-[0.15em] text-paper uppercase outline-none focus-visible:ring-4 focus-visible:ring-ink/30 disabled:opacity-60"
              >
                {busy === 'saving' && <Spinner />}
                {busy === 'saving' ? 'Guardando…' : 'Guardar'}
              </button>
              <button
                type="button"
                onClick={cancelEditing}
                disabled={isBusy}
                className={actionClass}
              >
                Cancelar
              </button>
            </div>
          </div>
        ) : (
          <>
            <label
              htmlFor={checkboxId}
              onDoubleClick={startEditing}
              className={`block text-lg leading-snug break-words transition-colors ${
                task.completed ? 'text-ink-faint line-through decoration-ink-faint' : 'text-ink'
              }`}
            >
              {task.title}
            </label>
            <p className="mt-1 flex items-center gap-2 text-xs text-ink-faint">
              <time dateTime={task.createdAt}>
                {dateFormatter.format(new Date(task.createdAt))}
              </time>
              {busy && (
                <span role="status" className="inline-flex items-center gap-1.5 text-ink-soft">
                  <Spinner />
                  {busy === 'saving' ? 'Guardando…' : 'Eliminando…'}
                </span>
              )}
            </p>
          </>
        )}
      </div>

      {!isEditing && (
        <div className="flex shrink-0 gap-1 sm:opacity-60 sm:transition-opacity sm:group-focus-within:opacity-100 sm:group-hover:opacity-100">
          <button
            type="button"
            onClick={startEditing}
            disabled={isBusy}
            aria-label={`Editar «${task.title}»`}
            className={actionClass}
          >
            Editar
          </button>
          <button
            type="button"
            onClick={() => void onDelete(task.id)}
            disabled={isBusy}
            aria-label={`Eliminar «${task.title}»`}
            className={`${actionClass} hover:text-accent`}
          >
            Eliminar
          </button>
        </div>
      )}
    </li>
  );
}
