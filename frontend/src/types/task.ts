/** Task as returned by the API (camelCase contract shared with the backend). */
export interface Task {
  id: string;
  title: string;
  completed: boolean;
  createdAt: string;
  updatedAt: string;
}

export interface CreateTaskInput {
  title: string;
  completed?: boolean;
}

/** PUT /tasks/{id} is a partial update: at least one field is required. */
export type UpdateTaskInput =
  { title: string; completed?: boolean } | { title?: string; completed: boolean };

export type TaskStatusFilter = 'all' | 'pending' | 'completed';

export interface ListTasksParams {
  status?: TaskStatusFilter;
  q?: string;
}

export interface DeleteTaskResult {
  deleted: true;
  id: string;
}

export interface HealthStatus {
  status: string;
  storageBackend: string;
  version: string;
}

/** Fixed error envelope returned by every failing endpoint. */
export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details: Record<string, unknown>;
  };
}

export const TITLE_MAX_LENGTH = 200;
