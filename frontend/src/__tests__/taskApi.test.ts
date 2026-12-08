import { describe, expect, it, vi } from 'vitest';

import { ApiError, createTaskApi, getErrorMessage, resolveApiBaseUrl } from '../services/taskApi';
import type { Task } from '../types/task';

const BASE_URL = 'http://api.test';

const TASK: Task = {
  id: '550e8400-e29b-41d4-a716-446655440000',
  title: 'Revisar arquitectura serverless',
  completed: false,
  createdAt: '2026-12-08T17:00:00.000Z',
  updatedAt: '2026-12-08T17:00:00.000Z',
};

function jsonResponse(status: number, body?: unknown): Response {
  return new Response(body === undefined ? null : JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

function setup(...responses: (Response | Error)[]) {
  const fetchMock = vi.fn<typeof fetch>();
  for (const response of responses) {
    if (response instanceof Response) fetchMock.mockResolvedValueOnce(response);
    else fetchMock.mockRejectedValueOnce(response);
  }
  const api = createTaskApi(() => BASE_URL, fetchMock);
  const lastCall = () => {
    const call = fetchMock.mock.lastCall;
    if (!call) throw new Error('fetch was not called');
    const [url, init] = call;
    const href = typeof url === 'string' ? url : url instanceof URL ? url.href : url.url;
    const body = init?.body;
    return {
      url: href,
      init: init ?? {},
      headers: new Headers(init?.headers),
      json: () => (typeof body === 'string' ? (JSON.parse(body) as unknown) : undefined),
    };
  };
  return { api, fetchMock, lastCall };
}

describe('taskApi CRUD', () => {
  it('lists tasks with GET /tasks and returns the plain JSON array', async () => {
    const { api, lastCall } = setup(jsonResponse(200, [TASK]));
    await expect(api.listTasks()).resolves.toEqual([TASK]);
    const { url, init, headers } = lastCall();
    expect(url).toBe(`${BASE_URL}/tasks`);
    expect(init.method).toBeUndefined();
    expect(headers.get('Accept')).toBe('application/json');
    expect(headers.has('Content-Type')).toBe(false);
  });

  it('sends status and trimmed q query parameters', async () => {
    const { api, lastCall } = setup(jsonResponse(200, []));
    await api.listTasks({ status: 'pending', q: '  pan integral ' });
    const url = new URL(lastCall().url);
    expect(url.pathname).toBe('/tasks');
    expect(url.searchParams.get('status')).toBe('pending');
    expect(url.searchParams.get('q')).toBe('pan integral');
  });

  it('omits status=all and blank searches', async () => {
    const { api, lastCall } = setup(jsonResponse(200, []));
    await api.listTasks({ status: 'all', q: '   ' });
    expect(lastCall().url).toBe(`${BASE_URL}/tasks`);
  });

  it('forwards the abort signal', async () => {
    const { api, lastCall } = setup(jsonResponse(200, []));
    const controller = new AbortController();
    await api.listTasks({}, controller.signal);
    expect(lastCall().init.signal).toBe(controller.signal);
  });

  it('creates a task with POST and a JSON body', async () => {
    const { api, lastCall } = setup(jsonResponse(201, TASK));
    await expect(api.createTask({ title: TASK.title })).resolves.toEqual(TASK);
    const { url, init, headers, json } = lastCall();
    expect(url).toBe(`${BASE_URL}/tasks`);
    expect(init.method).toBe('POST');
    expect(headers.get('Content-Type')).toBe('application/json');
    expect(json()).toEqual({ title: TASK.title });
  });

  it('gets a task by id, encoding the path segment', async () => {
    const { api, lastCall } = setup(jsonResponse(200, TASK));
    await api.getTask('a/b c');
    expect(lastCall().url).toBe(`${BASE_URL}/tasks/a%2Fb%20c`);
  });

  it('updates a task with PUT', async () => {
    const updated = { ...TASK, completed: true };
    const { api, lastCall } = setup(jsonResponse(200, updated));
    await expect(api.updateTask(TASK.id, { completed: true })).resolves.toEqual(updated);
    const { url, init, json } = lastCall();
    expect(url).toBe(`${BASE_URL}/tasks/${TASK.id}`);
    expect(init.method).toBe('PUT');
    expect(json()).toEqual({ completed: true });
  });

  it('deletes a task with DELETE', async () => {
    const { api, lastCall } = setup(jsonResponse(200, { deleted: true, id: TASK.id }));
    await expect(api.deleteTask(TASK.id)).resolves.toEqual({ deleted: true, id: TASK.id });
    expect(lastCall().init.method).toBe('DELETE');
  });

  it('reads the health endpoint', async () => {
    const health = { status: 'ok', storageBackend: 'dynamodb', version: '1.0.0' };
    const { api, lastCall } = setup(jsonResponse(200, health));
    await expect(api.health()).resolves.toEqual(health);
    expect(lastCall().url).toBe(`${BASE_URL}/health`);
  });
});

describe('taskApi errors', () => {
  it('converts the error envelope into a typed ApiError', async () => {
    const envelope = {
      error: {
        code: 'VALIDATION_ERROR',
        message: 'El título es obligatorio y no puede estar vacío.',
        details: { field: 'title', reason: 'empty' },
      },
    };
    const { api } = setup(jsonResponse(422, envelope));
    const error = await api.createTask({ title: ' ' }).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      name: 'ApiError',
      status: 422,
      code: 'VALIDATION_ERROR',
      message: envelope.error.message,
      details: envelope.error.details,
    });
  });

  it('defaults details to an empty object when missing', async () => {
    const { api } = setup(
      jsonResponse(404, { error: { code: 'NOT_FOUND', message: 'No existe' } }),
    );
    await expect(api.getTask(TASK.id)).rejects.toMatchObject({ code: 'NOT_FOUND', details: {} });
  });

  it('maps non-envelope failures (e.g. an HTML 502) to HTTP_ERROR', async () => {
    const { api } = setup(new Response('<html>Bad Gateway</html>', { status: 502 }));
    await expect(api.listTasks()).rejects.toMatchObject({
      status: 502,
      code: 'HTTP_ERROR',
      message: 'El servidor respondió con un error inesperado (502).',
    });
  });

  it('maps fetch failures to NETWORK_ERROR', async () => {
    const { api } = setup(new TypeError('Failed to fetch'));
    await expect(api.listTasks()).rejects.toMatchObject({
      status: 0,
      code: 'NETWORK_ERROR',
      message: 'No se pudo conectar con el servidor. Comprueba tu conexión e inténtalo de nuevo.',
    });
  });

  it('rethrows aborts untouched', async () => {
    const abort = new DOMException('The operation was aborted.', 'AbortError');
    const { api } = setup(abort);
    await expect(api.listTasks()).rejects.toBe(abort);
  });

  it('rejects a list response that is not an array', async () => {
    const { api } = setup(jsonResponse(200, { tasks: [] }));
    await expect(api.listTasks()).rejects.toMatchObject({ code: 'INVALID_RESPONSE' });
  });

  it('surfaces configuration errors lazily, per request', async () => {
    const fetchMock = vi.fn<typeof fetch>();
    const api = createTaskApi(() => resolveApiBaseUrl({ PROD: false }), fetchMock);
    await expect(api.listTasks()).rejects.toMatchObject({ code: 'CONFIG_ERROR' });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it('builds human-readable messages', () => {
    expect(getErrorMessage(new ApiError(500, 'INTERNAL_ERROR', 'Fallo interno'))).toBe(
      'Fallo interno',
    );
    expect(getErrorMessage(new Error('boom'))).toBe(
      'Se produjo un error inesperado. Inténtalo de nuevo.',
    );
  });
});

describe('resolveApiBaseUrl', () => {
  it('uses VITE_API_URL without trailing slashes', () => {
    expect(resolveApiBaseUrl({ VITE_API_URL: 'http://localhost:8000/', PROD: false })).toBe(
      'http://localhost:8000',
    );
  });

  it('prefers VITE_API_URL in production (e.g. an API Gateway URL)', () => {
    const url = 'https://abc123.execute-api.us-east-1.amazonaws.com';
    expect(resolveApiBaseUrl({ VITE_API_URL: ` ${url}// `, PROD: true })).toBe(url);
  });

  it('falls back to same-origin /api in production builds', () => {
    expect(resolveApiBaseUrl({ PROD: true })).toBe('/api');
    expect(resolveApiBaseUrl({ VITE_API_URL: '   ', PROD: true })).toBe('/api');
  });

  it('throws a clear CONFIG_ERROR in development without VITE_API_URL', () => {
    expect(() => resolveApiBaseUrl({ PROD: false })).toThrow(ApiError);
    expect(() => resolveApiBaseUrl({ VITE_API_URL: '', PROD: false })).toThrow(/VITE_API_URL/);
  });

  it('reads import.meta.env by default', () => {
    vi.stubEnv('VITE_API_URL', 'http://from-env.test/');
    expect(resolveApiBaseUrl()).toBe('http://from-env.test');
    vi.unstubAllEnvs();
  });
});
