import type {
  ApiErrorEnvelope,
  CreateTaskInput,
  DeleteTaskResult,
  HealthStatus,
  ListTasksParams,
  Task,
  UpdateTaskInput,
} from '../types/task';

/** Same-origin Vercel function, used in production builds when VITE_API_URL is not set. */
const PRODUCTION_FALLBACK_BASE_URL = '/api';

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    status: number,
    code: string,
    message: string,
    details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

interface ApiEnv {
  VITE_API_URL?: string;
  PROD: boolean;
}

/**
 * Resolve the API base URL from the environment (never hardcoded):
 * - VITE_API_URL when defined (local backend or API Gateway URL from `terraform output`).
 * - `/api` in production builds otherwise (Vercel function on the same domain).
 * - In development without VITE_API_URL a clear configuration error is raised.
 */
export function resolveApiBaseUrl(env: ApiEnv = import.meta.env): string {
  const configured = env.VITE_API_URL?.trim();
  if (configured) {
    return configured.replace(/\/+$/, '');
  }
  if (env.PROD) {
    return PRODUCTION_FALLBACK_BASE_URL;
  }
  throw new ApiError(
    0,
    'CONFIG_ERROR',
    'Falta la variable VITE_API_URL. Copia frontend/.env.example a frontend/.env.',
  );
}

function isErrorEnvelope(value: unknown): value is ApiErrorEnvelope {
  if (typeof value !== 'object' || value === null || !('error' in value)) {
    return false;
  }
  const { error } = value;
  return (
    typeof error === 'object' &&
    error !== null &&
    typeof (error as { code?: unknown }).code === 'string' &&
    typeof (error as { message?: unknown }).message === 'string'
  );
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) {
    return undefined;
  }
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return undefined;
  }
}

export interface TaskApi {
  listTasks(params?: ListTasksParams, signal?: AbortSignal): Promise<Task[]>;
  getTask(id: string, signal?: AbortSignal): Promise<Task>;
  createTask(input: CreateTaskInput): Promise<Task>;
  updateTask(id: string, input: UpdateTaskInput): Promise<Task>;
  deleteTask(id: string): Promise<DeleteTaskResult>;
  health(signal?: AbortSignal): Promise<HealthStatus>;
}

export function createTaskApi(
  getBaseUrl: () => string = () => resolveApiBaseUrl(),
  fetchImpl: typeof fetch = (...args) => fetch(...args),
): TaskApi {
  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const baseUrl = getBaseUrl(); // resolved lazily so config errors surface in the UI
    const headers = new Headers(init.headers);
    headers.set('Accept', 'application/json');
    if (init.body !== undefined) {
      headers.set('Content-Type', 'application/json');
    }

    let response: Response;
    try {
      response = await fetchImpl(`${baseUrl}${path}`, { ...init, headers });
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') {
        throw error;
      }
      throw new ApiError(
        0,
        'NETWORK_ERROR',
        'No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.',
      );
    }

    const payload = await readJson(response);
    if (!response.ok) {
      if (isErrorEnvelope(payload)) {
        const { code, message, details } = payload.error;
        // `details` defaults to {} in the constructor if a proxy strips it from the body.
        throw new ApiError(response.status, code, message, details);
      }
      throw new ApiError(
        response.status,
        'HTTP_ERROR',
        `El servidor respondió con un error inesperado (${response.status}).`,
      );
    }
    return payload as T;
  }

  const taskPath = (id: string) => `/tasks/${encodeURIComponent(id)}`;

  return {
    async listTasks(params = {}, signal) {
      const query = new URLSearchParams();
      if (params.status && params.status !== 'all') query.set('status', params.status);
      if (params.q?.trim()) query.set('q', params.q.trim());
      const queryString = query.toString();
      const suffix = queryString ? `?${queryString}` : '';
      const tasks = await request<unknown>(`/tasks${suffix}`, { signal });
      if (!Array.isArray(tasks)) {
        throw new ApiError(200, 'INVALID_RESPONSE', 'La respuesta del servidor no es válida.');
      }
      return tasks as Task[];
    },
    getTask: (id, signal) => request<Task>(taskPath(id), { signal }),
    createTask: (input) => request<Task>('/tasks', { method: 'POST', body: JSON.stringify(input) }),
    updateTask: (id, input) =>
      request<Task>(taskPath(id), { method: 'PUT', body: JSON.stringify(input) }),
    deleteTask: (id) => request<DeleteTaskResult>(taskPath(id), { method: 'DELETE' }),
    health: (signal) => request<HealthStatus>('/health', { signal }),
  };
}

export const taskApi = createTaskApi();

/** Human-readable message for any error thrown by the API client. */
export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message;
  }
  return 'Se produjo un error inesperado. Inténtalo de nuevo.';
}
