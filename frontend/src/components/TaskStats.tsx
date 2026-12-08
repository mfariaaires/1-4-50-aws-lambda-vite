import type { TaskStatsData } from '../hooks/useTasks';

interface TaskStatsProps {
  stats: TaskStatsData;
  isLoading: boolean;
}

export function TaskStats({ stats, isLoading }: TaskStatsProps) {
  const items = [
    { label: 'Total', value: stats.total },
    { label: 'Pendientes', value: stats.pending },
    { label: 'Completadas', value: stats.completed },
  ];

  return (
    <section aria-labelledby="progress-heading" className="py-6">
      <h2 id="progress-heading" className="sr-only">
        Progreso
      </h2>
      <dl className="grid grid-cols-3 divide-x divide-rule text-center">
        {items.map((item) => (
          <div key={item.label} className="px-2">
            <dt className="text-[0.7rem] tracking-[0.18em] text-ink-soft uppercase">
              {item.label}
            </dt>
            <dd className="mt-1 font-display text-3xl font-semibold text-ink tabular-nums">
              {isLoading ? '—' : item.value}
            </dd>
          </div>
        ))}
      </dl>

      <div className="mt-6">
        <div className="mb-2 flex items-baseline justify-between text-sm text-ink-soft">
          <span className="italic">
            {stats.total === 0
              ? 'Sin tareas todavía'
              : `${stats.completed} de ${stats.total} completadas`}
          </span>
          <span className="font-display font-semibold text-ink tabular-nums">{stats.percent}%</span>
        </div>
        <div
          role="progressbar"
          aria-label="Porcentaje de tareas completadas"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={stats.percent}
          className="h-1.5 overflow-hidden rounded-full bg-paper-deep"
        >
          <div
            className="h-full rounded-full bg-ink transition-[width] duration-500 ease-out"
            style={{ width: `${stats.percent}%` }}
          />
        </div>
      </div>
    </section>
  );
}
