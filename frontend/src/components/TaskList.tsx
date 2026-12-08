import type { BusyAction, LoadStatus } from '../hooks/useTasks';
import type { Task, TaskStatusFilter } from '../types/task';
import { TaskItem } from './TaskItem';

interface TaskListProps {
  loadStatus: LoadStatus;
  loadError: string | null;
  onRetry: () => void;
  totalCount: number;
  tasks: Task[];
  busy: Record<string, BusyAction>;
  filter: TaskStatusFilter;
  search: string;
  onClearFilters: () => void;
  onToggle: (task: Task) => Promise<boolean>;
  onRename: (id: string, title: string) => Promise<boolean>;
  onDelete: (id: string) => Promise<boolean>;
}

export function TaskList(props: TaskListProps) {
  const { loadStatus, loadError, onRetry, totalCount, tasks, filter, search } = props;

  if (loadStatus === 'loading') {
    return <TaskListSkeleton />;
  }

  if (loadStatus === 'error') {
    return (
      <div
        role="alert"
        className="my-8 rounded-sm border border-accent/40 bg-accent/5 p-8 text-center"
      >
        <p className="font-display text-2xl font-semibold text-ink italic">
          No pudimos cargar tus tareas
        </p>
        <p className="mt-2 text-ink-soft">{loadError}</p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-6 rounded-sm bg-ink px-6 py-2.5 text-sm font-semibold tracking-[0.15em] text-paper uppercase outline-none hover:bg-ink/85 focus-visible:ring-4 focus-visible:ring-ink/30"
        >
          Reintentar
        </button>
      </div>
    );
  }

  if (totalCount === 0) {
    return (
      <EmptyState
        title="Tu cuaderno está en blanco"
        description="Escribe tu primera tarea en el formulario de arriba para empezar."
      />
    );
  }

  if (tasks.length === 0) {
    return (
      <EmptyState
        title="Ningún resultado"
        description={describeNoResults(filter, search)}
        action={{ label: 'Ver todas las tareas', onClick: props.onClearFilters }}
      />
    );
  }

  return (
    <ul aria-label="Lista de tareas" className="mt-2">
      {tasks.map((task) => (
        <TaskItem
          key={task.id}
          task={task}
          busy={props.busy[task.id]}
          onToggle={props.onToggle}
          onRename={props.onRename}
          onDelete={props.onDelete}
        />
      ))}
    </ul>
  );
}

function describeNoResults(filter: TaskStatusFilter, search: string): string {
  const term = search.trim();
  if (term) {
    const scope =
      filter === 'pending'
        ? ' entre las pendientes'
        : filter === 'completed'
          ? ' entre las completadas'
          : '';
    return `No hay tareas que contengan «${term}»${scope}.`;
  }
  if (filter === 'pending') {
    return 'No queda nada pendiente. Buen momento para un descanso.';
  }
  return 'Todavía no has completado ninguna tarea.';
}

interface EmptyStateProps {
  title: string;
  description: string;
  action?: { label: string; onClick: () => void };
}

function EmptyState({ title, description, action }: EmptyStateProps) {
  return (
    <div role="status" className="py-14 text-center">
      <p className="font-display text-5xl text-ink-faint" aria-hidden="true">
        ❦
      </p>
      <p className="mt-4 font-display text-2xl font-semibold text-ink italic">{title}</p>
      <p className="mt-2 text-ink-soft">{description}</p>
      {action && (
        <button
          type="button"
          onClick={action.onClick}
          className="mt-5 text-sm text-ink underline decoration-rule underline-offset-4 hover:decoration-ink"
        >
          {action.label}
        </button>
      )}
    </div>
  );
}

function TaskListSkeleton() {
  return (
    <div aria-busy="true" className="mt-2">
      <span role="status" className="sr-only">
        Cargando tareas…
      </span>
      {[72, 55, 84, 63].map((width) => (
        <div
          key={width}
          aria-hidden="true"
          className="flex items-start gap-4 border-b border-rule py-4"
        >
          <div className="mt-1.5 size-5 animate-pulse rounded-sm bg-paper-deep" />
          <div className="flex-1 space-y-2">
            <div
              className="h-5 animate-pulse rounded-sm bg-paper-deep"
              style={{ width: `${width}%` }}
            />
            <div className="h-3 w-24 animate-pulse rounded-sm bg-paper-deep" />
          </div>
        </div>
      ))}
    </div>
  );
}
