import { useCallback, useEffect, useMemo, useState } from 'react';

import { getErrorMessage, taskApi as defaultApi, type TaskApi } from '../services/taskApi';
import { TITLE_MAX_LENGTH, type Task, type TaskStatusFilter } from '../types/task';

// --- Pure helpers (shared by components and mirrored from the backend rules) ---------

/** Length in Unicode code points, the same unit Python's len() uses in the backend. */
export function titleLength(raw: string): number {
  return Array.from(raw.trim()).length;
}

/** Returns an error message, or null when the title is valid (1-200 chars after trim). */
export function validateTitle(raw: string): string | null {
  const length = titleLength(raw);
  if (length === 0) {
    return 'El título no puede estar vacío.';
  }
  if (length > TITLE_MAX_LENGTH) {
    return `El título no puede superar los ${TITLE_MAX_LENGTH} caracteres.`;
  }
  return null;
}

/** Same order as the API: createdAt desc, ties broken by id desc. */
export function sortTasks(tasks: Task[]): Task[] {
  return [...tasks].sort((left, right) => {
    if (left.createdAt !== right.createdAt) return left.createdAt < right.createdAt ? 1 : -1;
    if (left.id === right.id) return 0;
    return left.id < right.id ? 1 : -1;
  });
}

const normalize = (value: string) => value.trim().toLocaleLowerCase('es');

export function filterTasks(tasks: Task[], filter: TaskStatusFilter, search: string): Task[] {
  const needle = normalize(search);
  return tasks.filter((task) => {
    if (filter === 'pending' && task.completed) return false;
    if (filter === 'completed' && !task.completed) return false;
    return needle === '' || normalize(task.title).includes(needle);
  });
}

export interface TaskStatsData {
  total: number;
  pending: number;
  completed: number;
  percent: number;
}

export function computeStats(tasks: Task[]): TaskStatsData {
  const completed = tasks.filter((task) => task.completed).length;
  const total = tasks.length;
  return {
    total,
    completed,
    pending: total - completed,
    percent: total === 0 ? 0 : Math.round((completed / total) * 100),
  };
}

// --- Hook -------------------------------------------------------------------------------

export type LoadStatus = 'loading' | 'success' | 'error';
export type BusyAction = 'saving' | 'deleting';

interface TaskChanges {
  title?: string;
  completed?: boolean;
}

/** A failed mutation, kept as data so it can be retried from the error banner. */
type FailedOperation =
  | { kind: 'create'; title: string }
  | { kind: 'update'; id: string; changes: TaskChanges }
  | { kind: 'delete'; id: string };

export interface MutationError {
  message: string;
  operation: FailedOperation;
}

const FAILURE_PREFIX: Record<FailedOperation['kind'], string> = {
  create: 'No se pudo crear la tarea.',
  update: 'No se pudieron guardar los cambios.',
  delete: 'No se pudo eliminar la tarea.',
};

/**
 * All task state for the UI. The full list is loaded once and filtering/search run
 * client-side, so search is instant and the progress counter always reflects every task.
 */
export function useTasks(api: TaskApi = defaultApi) {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [loadStatus, setLoadStatus] = useState<LoadStatus>('loading');
  const [loadError, setLoadError] = useState<string | null>(null);
  const [mutationError, setMutationError] = useState<MutationError | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [busy, setBusy] = useState<Record<string, BusyAction>>({});
  const [filter, setFilter] = useState<TaskStatusFilter>('all');
  const [search, setSearch] = useState('');
  // Incrementing the token re-runs the loading effect (used by the "Reintentar" button).
  const [reloadToken, setReloadToken] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api.listTasks({}, controller.signal).then(
      (result) => {
        setTasks(sortTasks(result));
        setLoadStatus('success');
      },
      (error: unknown) => {
        if (controller.signal.aborted) return;
        setLoadError(getErrorMessage(error));
        setLoadStatus('error');
      },
    );
    return () => {
      controller.abort();
    };
  }, [api, reloadToken]);

  const reload = useCallback(() => {
    setLoadStatus('loading');
    setLoadError(null);
    setReloadToken((token) => token + 1);
  }, []);

  const markBusy = useCallback((id: string, action: BusyAction | null) => {
    setBusy((current) =>
      action
        ? { ...current, [id]: action }
        : Object.fromEntries(Object.entries(current).filter(([key]) => key !== id)),
    );
  }, []);

  const fail = useCallback((operation: FailedOperation, error: unknown) => {
    setMutationError({
      message: `${FAILURE_PREFIX[operation.kind]} ${getErrorMessage(error)}`,
      operation,
    });
  }, []);

  const createTask = useCallback(
    async (title: string): Promise<boolean> => {
      setIsCreating(true);
      setMutationError(null);
      try {
        const created = await api.createTask({ title: title.trim() });
        setTasks((current) => sortTasks([created, ...current]));
        return true;
      } catch (error) {
        fail({ kind: 'create', title }, error);
        return false;
      } finally {
        setIsCreating(false);
      }
    },
    [api, fail],
  );

  const updateTask = useCallback(
    async (id: string, changes: TaskChanges): Promise<boolean> => {
      markBusy(id, 'saving');
      setMutationError(null);
      try {
        const updated = await api.updateTask(
          id,
          changes.title !== undefined
            ? { ...changes, title: changes.title.trim() }
            : { completed: Boolean(changes.completed) },
        );
        setTasks((current) => current.map((task) => (task.id === id ? updated : task)));
        return true;
      } catch (error) {
        fail({ kind: 'update', id, changes }, error);
        return false;
      } finally {
        markBusy(id, null);
      }
    },
    [api, fail, markBusy],
  );

  const deleteTask = useCallback(
    async (id: string): Promise<boolean> => {
      markBusy(id, 'deleting');
      setMutationError(null);
      try {
        await api.deleteTask(id);
        setTasks((current) => current.filter((task) => task.id !== id));
        return true;
      } catch (error) {
        fail({ kind: 'delete', id }, error);
        return false;
      } finally {
        markBusy(id, null);
      }
    },
    [api, fail, markBusy],
  );

  const toggleTask = useCallback(
    (task: Task) => updateTask(task.id, { completed: !task.completed }),
    [updateTask],
  );

  const renameTask = useCallback(
    (id: string, title: string) => updateTask(id, { title }),
    [updateTask],
  );

  const retryMutation = useCallback(async (): Promise<boolean> => {
    if (!mutationError) return false;
    const { operation } = mutationError;
    switch (operation.kind) {
      case 'create':
        return createTask(operation.title);
      case 'update':
        return updateTask(operation.id, operation.changes);
      case 'delete':
        return deleteTask(operation.id);
    }
  }, [mutationError, createTask, updateTask, deleteTask]);

  const dismissError = useCallback(() => {
    setMutationError(null);
  }, []);

  const clearFilters = useCallback(() => {
    setFilter('all');
    setSearch('');
  }, []);

  const visibleTasks = useMemo(() => filterTasks(tasks, filter, search), [tasks, filter, search]);
  const stats = useMemo(() => computeStats(tasks), [tasks]);

  return {
    tasks,
    visibleTasks,
    stats,
    loadStatus,
    loadError,
    mutationError,
    isCreating,
    busy,
    filter,
    search,
    setFilter,
    setSearch,
    clearFilters,
    reload,
    createTask,
    toggleTask,
    renameTask,
    deleteTask,
    retryMutation,
    dismissError,
  };
}
