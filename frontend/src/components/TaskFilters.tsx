import { useId } from 'react';

import type { TaskStatsData } from '../hooks/useTasks';
import type { TaskStatusFilter } from '../types/task';

interface TaskFiltersProps {
  filter: TaskStatusFilter;
  onFilterChange: (filter: TaskStatusFilter) => void;
  search: string;
  onSearchChange: (search: string) => void;
  stats: TaskStatsData;
}

export function TaskFilters({
  filter,
  onFilterChange,
  search,
  onSearchChange,
  stats,
}: TaskFiltersProps) {
  const searchId = useId();
  const options: { value: TaskStatusFilter; label: string; count: number }[] = [
    { value: 'all', label: 'Todas', count: stats.total },
    { value: 'pending', label: 'Pendientes', count: stats.pending },
    { value: 'completed', label: 'Completadas', count: stats.completed },
  ];

  return (
    <div className="flex flex-col gap-4 border-y border-rule py-4 sm:flex-row sm:items-center sm:justify-between">
      <div role="group" aria-label="Filtrar por estado" className="flex flex-wrap gap-1">
        {options.map((option) => {
          const active = option.value === filter;
          return (
            <button
              key={option.value}
              type="button"
              aria-pressed={active}
              onClick={() => {
                onFilterChange(option.value);
              }}
              className={`rounded-sm px-3 py-1.5 text-sm transition outline-none focus-visible:ring-4 focus-visible:ring-ink/25 ${
                active ? 'bg-ink text-paper' : 'text-ink-soft hover:bg-paper-deep hover:text-ink'
              }`}
            >
              {option.label}{' '}
              <span className={`ml-0.5 tabular-nums ${active ? 'opacity-80' : 'opacity-60'}`}>
                {option.count}
              </span>
            </button>
          );
        })}
      </div>

      <div className="relative sm:w-64">
        <label htmlFor={searchId} className="sr-only">
          Buscar por título
        </label>
        <input
          id={searchId}
          type="search"
          value={search}
          onChange={(event) => {
            onSearchChange(event.target.value);
          }}
          placeholder="Buscar por título…"
          className="w-full border-b border-rule bg-transparent py-1.5 pr-8 text-ink italic outline-none placeholder:text-ink-faint focus:border-ink [&::-webkit-search-cancel-button]:hidden"
        />
        {search && (
          <button
            type="button"
            onClick={() => {
              onSearchChange('');
            }}
            aria-label="Limpiar búsqueda"
            className="absolute top-1/2 right-0 -translate-y-1/2 px-2 text-lg leading-none text-ink-faint hover:text-ink"
          >
            ×
          </button>
        )}
      </div>
    </div>
  );
}
