import { ErrorBanner } from './components/ErrorBanner';
import { Header } from './components/Header';
import { TaskFilters } from './components/TaskFilters';
import { TaskForm } from './components/TaskForm';
import { TaskList } from './components/TaskList';
import { TaskStats } from './components/TaskStats';
import { useTasks } from './hooks/useTasks';
import type { TaskApi } from './services/taskApi';

interface AppProps {
  /** Injectable API client (tests); defaults to the one configured by VITE_API_URL. */
  api?: TaskApi;
}

export default function App({ api }: AppProps) {
  const state = useTasks(api);

  return (
    <div className="mx-auto flex min-h-dvh max-w-2xl flex-col px-5 py-8 sm:py-12">
      <Header />

      <main className="flex-1">
        <TaskStats stats={state.stats} isLoading={state.loadStatus === 'loading'} />
        <TaskForm onCreate={state.createTask} isCreating={state.isCreating} />

        {state.mutationError && (
          <ErrorBanner
            message={state.mutationError.message}
            onRetry={state.retryMutation}
            onDismiss={state.dismissError}
          />
        )}

        <TaskFilters
          filter={state.filter}
          onFilterChange={state.setFilter}
          search={state.search}
          onSearchChange={state.setSearch}
          stats={state.stats}
        />

        <TaskList
          loadStatus={state.loadStatus}
          loadError={state.loadError}
          onRetry={state.reload}
          totalCount={state.tasks.length}
          tasks={state.visibleTasks}
          busy={state.busy}
          filter={state.filter}
          search={state.search}
          onClearFilters={state.clearFilters}
          onToggle={state.toggleTask}
          onRename={state.renameTask}
          onDelete={state.deleteTask}
        />
      </main>

      <footer className="mt-12 border-t border-rule pt-4 text-center text-xs tracking-[0.15em] text-ink-faint uppercase">
        Vite · React · Tailwind — API serverless en Python
      </footer>
    </div>
  );
}
