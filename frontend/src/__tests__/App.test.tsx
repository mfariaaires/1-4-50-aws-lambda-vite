import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import App from '../App';
import { ApiError, type TaskApi } from '../services/taskApi';
import type { Task } from '../types/task';

// --- Test doubles -----------------------------------------------------------------------

let sequence = 0;

function makeTask(title: string, overrides: Partial<Task> = {}): Task {
  sequence += 1;
  const createdAt = new Date(Date.UTC(2026, 11, 8, 17, 0, sequence)).toISOString();
  return {
    id: `00000000-0000-4000-8000-${String(sequence).padStart(12, '0')}`,
    title,
    completed: false,
    createdAt,
    updatedAt: createdAt,
    ...overrides,
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

/** In-memory TaskApi that mimics the backend contract. */
function createFakeApi(initial: Task[] = []) {
  const store = new Map(initial.map((task) => [task.id, task]));
  const api = {
    listTasks: vi.fn<TaskApi['listTasks']>(() => Promise.resolve([...store.values()])),
    getTask: vi.fn<TaskApi['getTask']>((id) => {
      const task = store.get(id);
      return task ? Promise.resolve(task) : Promise.reject(new ApiError(404, 'NOT_FOUND', 'x'));
    }),
    createTask: vi.fn<TaskApi['createTask']>((input) => {
      const task = makeTask(input.title, { completed: input.completed ?? false });
      store.set(task.id, task);
      return Promise.resolve(task);
    }),
    updateTask: vi.fn<TaskApi['updateTask']>((id, input) => {
      const current = store.get(id);
      if (!current) return Promise.reject(new ApiError(404, 'NOT_FOUND', 'La tarea no existe.'));
      const updated = { ...current, ...input, updatedAt: new Date().toISOString() };
      store.set(id, updated);
      return Promise.resolve(updated);
    }),
    deleteTask: vi.fn<TaskApi['deleteTask']>((id) => {
      store.delete(id);
      return Promise.resolve({ deleted: true as const, id });
    }),
    health: vi.fn<TaskApi['health']>(() =>
      Promise.resolve({ status: 'ok', storageBackend: 'memory', version: '1.0.0' }),
    ),
  } satisfies TaskApi;
  return api;
}

async function renderApp(api: TaskApi) {
  const user = userEvent.setup();
  render(<App api={api} />);
  await waitFor(() => {
    expect(screen.queryByText('Cargando tareas…')).not.toBeInTheDocument();
  });
  return user;
}

const taskList = () => screen.getByRole('list', { name: 'Lista de tareas' });
const visibleTitles = () =>
  within(taskList())
    .getAllByRole('listitem')
    .map((item) => item.querySelector('label')?.textContent);
const progress = () => screen.getByRole('progressbar', { name: /tareas completadas/ });
const titleInput = () => screen.getByRole('textbox', { name: 'Nueva entrada' });

// --- Tests ------------------------------------------------------------------------------

describe('Carga inicial', () => {
  it('muestra skeletons mientras carga y después la lista ordenada', async () => {
    const pending = deferred<Task[]>();
    const api = createFakeApi();
    api.listTasks.mockReturnValueOnce(pending.promise);
    const older = makeTask('Tarea antigua');
    const newer = makeTask('Tarea reciente');

    render(<App api={api} />);
    expect(screen.getByRole('status', { name: '' })).toHaveTextContent('Cargando tareas…');
    expect(document.querySelector('[aria-busy="true"]')).toBeInTheDocument();

    pending.resolve([older, newer]);
    expect(await screen.findByRole('list', { name: 'Lista de tareas' })).toBeInTheDocument();
    expect(visibleTitles()).toEqual(['Tarea reciente', 'Tarea antigua']);
    expect(document.querySelector('[aria-busy="true"]')).not.toBeInTheDocument();
  });

  it('muestra el error de carga y recupera la lista con Reintentar', async () => {
    const api = createFakeApi([makeTask('Recuperada')]);
    api.listTasks.mockRejectedValueOnce(
      new ApiError(0, 'NETWORK_ERROR', 'No se pudo conectar con el servidor.'),
    );
    const user = await renderApp(api);

    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('No pudimos cargar tus tareas');
    expect(alert).toHaveTextContent('No se pudo conectar con el servidor.');

    await user.click(within(alert).getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText('Recuperada')).toBeInTheDocument();
    expect(api.listTasks).toHaveBeenCalledTimes(2);
    expect(screen.queryByText('No pudimos cargar tus tareas')).not.toBeInTheDocument();
  });
});

describe('Estados vacíos', () => {
  it('distingue "sin tareas" de "sin resultados" y permite volver a ver todas', async () => {
    const empty = createFakeApi();
    const { unmount } = render(<App api={empty} />);
    expect(await screen.findByText('Tu cuaderno está en blanco')).toBeInTheDocument();
    expect(screen.queryByText('Ningún resultado')).not.toBeInTheDocument();
    unmount();

    const user = await renderApp(createFakeApi([makeTask('Comprar pan')]));
    await user.type(screen.getByRole('searchbox', { name: 'Buscar por título' }), 'leche');
    expect(screen.getByText('Ningún resultado')).toBeInTheDocument();
    expect(screen.getByText('No hay tareas que contengan «leche».')).toBeInTheDocument();
    expect(screen.queryByText('Tu cuaderno está en blanco')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Ver todas las tareas' }));
    expect(visibleTitles()).toEqual(['Comprar pan']);
    expect(screen.getByRole('searchbox', { name: 'Buscar por título' })).toHaveValue('');
  });

  it('adapta el mensaje vacío al filtro activo', async () => {
    const user = await renderApp(createFakeApi([makeTask('Hecha', { completed: true })]));
    await user.click(screen.getByRole('button', { name: /^Pendientes/ }));
    expect(
      screen.getByText('No queda nada pendiente. Buen momento para un descanso.'),
    ).toBeVisible();

    await user.click(screen.getByRole('button', { name: /^Todas/ }));
    await user.click(screen.getByRole('checkbox', { name: /como pendiente/ }));
    await user.click(screen.getByRole('button', { name: /^Completadas/ }));
    expect(await screen.findByText('Todavía no has completado ninguna tarea.')).toBeVisible();
  });
});

describe('Creación', () => {
  it('valida el título (1–200 caracteres tras trim) antes de enviar', async () => {
    const api = createFakeApi();
    const user = await renderApp(api);
    const submit = screen.getByRole('button', { name: 'Añadir' });

    await user.type(titleInput(), '   ');
    await user.click(submit);
    expect(screen.getByRole('alert')).toHaveTextContent('El título no puede estar vacío.');
    expect(titleInput()).toHaveAttribute('aria-invalid', 'true');

    await user.clear(titleInput());
    await user.click(titleInput());
    await user.paste('a'.repeat(201));
    expect(screen.getByText('201/200')).toBeInTheDocument();
    await user.click(submit);
    expect(screen.getByRole('alert')).toHaveTextContent(
      'El título no puede superar los 200 caracteres.',
    );
    expect(api.createTask).not.toHaveBeenCalled();

    await user.clear(titleInput());
    await user.paste(`  ${'b'.repeat(200)}  `);
    expect(screen.getByText('200/200')).toBeInTheDocument();
    await user.click(submit);
    await waitFor(() => {
      expect(api.createTask).toHaveBeenCalledWith({ title: 'b'.repeat(200) });
    });
  });

  it('crea la tarea, deshabilita el formulario durante el envío y limpia el campo', async () => {
    const api = createFakeApi();
    const pending = deferred<Task>();
    api.createTask.mockReturnValueOnce(pending.promise);
    const user = await renderApp(api);

    await user.type(titleInput(), '  Escribir los ADR  {Enter}');
    const sending = screen.getByRole('button', { name: 'Añadiendo…' });
    expect(sending).toBeDisabled();
    expect(titleInput()).toBeDisabled();
    expect(api.createTask).toHaveBeenCalledWith({ title: 'Escribir los ADR' });

    pending.resolve(makeTask('Escribir los ADR'));
    expect(await screen.findByText('Escribir los ADR')).toBeInTheDocument();
    expect(titleInput()).toHaveValue('');
    expect(titleInput()).toBeEnabled();
    expect(screen.getByText('0 de 1 completadas')).toBeInTheDocument();
  });
});

describe('Toggle, edición inline y borrado', () => {
  it('marca y desmarca como completada, con estado de guardado', async () => {
    const task = makeTask('Desplegar en Vercel');
    const api = createFakeApi([task]);
    const pending = deferred<Task>();
    api.updateTask.mockReturnValueOnce(pending.promise);
    const user = await renderApp(api);

    const checkbox = screen.getByRole('checkbox', {
      name: 'Marcar «Desplegar en Vercel» como completada',
    });
    await user.click(checkbox);
    expect(api.updateTask).toHaveBeenCalledWith(task.id, { completed: true });
    expect(checkbox).toBeDisabled();
    expect(screen.getByRole('status')).toHaveTextContent('Guardando…');
    expect(screen.getByRole('button', { name: /^Eliminar/ })).toBeDisabled();

    pending.resolve({ ...task, completed: true });
    const done = await screen.findByRole('checkbox', { name: /como pendiente/ });
    expect(done).toBeChecked();
    expect(done).toBeEnabled();
    expect(progress()).toHaveAttribute('aria-valuenow', '100');

    await user.click(done);
    expect(await screen.findByRole('checkbox', { name: /como completada/ })).not.toBeChecked();
    expect(api.updateTask).toHaveBeenLastCalledWith(task.id, { completed: false });
  });

  it('edita el título con Enter y cancela con Escape', async () => {
    const task = makeTask('Título original');
    const api = createFakeApi([task]);
    const user = await renderApp(api);

    await user.click(screen.getByRole('button', { name: 'Editar «Título original»' }));
    const editor = screen.getByRole('textbox', { name: 'Editar título' });
    expect(editor).toHaveFocus();
    expect(editor).toHaveValue('Título original');
    await user.clear(editor);
    await user.type(editor, 'Cambio descartado{Escape}');
    expect(screen.queryByRole('textbox', { name: 'Editar título' })).not.toBeInTheDocument();
    expect(screen.getByText('Título original')).toBeInTheDocument();
    expect(api.updateTask).not.toHaveBeenCalled();

    await user.dblClick(screen.getByText('Título original'));
    const editorAgain = screen.getByRole('textbox', { name: 'Editar título' });
    await user.clear(editorAgain);
    await user.type(editorAgain, '  Título nuevo  {Enter}');
    expect(await screen.findByText('Título nuevo')).toBeInTheDocument();
    expect(api.updateTask).toHaveBeenCalledWith(task.id, { title: 'Título nuevo' });
    expect(screen.queryByRole('textbox', { name: 'Editar título' })).not.toBeInTheDocument();
  });

  it('edita con los botones Guardar y Cancelar y valida el título', async () => {
    const task = makeTask('Con botones');
    const api = createFakeApi([task]);
    const user = await renderApp(api);

    await user.click(screen.getByRole('button', { name: 'Editar «Con botones»' }));
    await user.clear(screen.getByRole('textbox', { name: 'Editar título' }));
    await user.click(screen.getByRole('button', { name: 'Guardar' }));
    expect(screen.getByRole('alert')).toHaveTextContent('El título no puede estar vacío.');
    expect(api.updateTask).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(screen.getByText('Con botones')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Editar «Con botones»' }));
    await user.click(screen.getByRole('button', { name: 'Guardar' })); // sin cambios: solo cierra
    expect(api.updateTask).not.toHaveBeenCalled();

    await user.click(screen.getByRole('button', { name: 'Editar «Con botones»' }));
    const editor = screen.getByRole('textbox', { name: 'Editar título' });
    await user.clear(editor);
    await user.type(editor, 'Guardado con botón');
    await user.click(screen.getByRole('button', { name: 'Guardar' }));
    expect(await screen.findByText('Guardado con botón')).toBeInTheDocument();
  });

  it('elimina una tarea y actualiza el contador', async () => {
    const keep = makeTask('Se queda');
    const remove = makeTask('Se va', { completed: true });
    const api = createFakeApi([keep, remove]);
    const user = await renderApp(api);
    expect(screen.getByText('1 de 2 completadas')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Eliminar «Se va»' }));
    await waitFor(() => {
      expect(screen.queryByText('Se va')).not.toBeInTheDocument();
    });
    expect(api.deleteTask).toHaveBeenCalledWith(remove.id);
    expect(visibleTitles()).toEqual(['Se queda']);
    expect(screen.getByText('0 de 1 completadas')).toBeInTheDocument();
    expect(progress()).toHaveAttribute('aria-valuenow', '0');
  });
});

describe('Filtros, búsqueda y progreso', () => {
  it('filtra por estado, busca al instante y refleja el progreso total', async () => {
    const api = createFakeApi([
      makeTask('Comprar pan'),
      makeTask('Pan integral', { completed: true }),
      makeTask('Leer documentación'),
    ]);
    const user = await renderApp(api);

    expect(screen.getByText('1 de 3 completadas')).toBeInTheDocument();
    expect(screen.getByText('33%')).toBeInTheDocument();
    expect(progress()).toHaveAttribute('aria-valuenow', '33');
    expect(screen.getByRole('button', { name: 'Todas 3' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Pendientes 2' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Completadas 1' })).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: /^Pendientes/ }));
    expect(visibleTitles()).toEqual(['Leer documentación', 'Comprar pan']);

    await user.click(screen.getByRole('button', { name: /^Completadas/ }));
    expect(visibleTitles()).toEqual(['Pan integral']);

    await user.click(screen.getByRole('button', { name: /^Todas/ }));
    const search = screen.getByRole('searchbox', { name: 'Buscar por título' });
    await user.type(search, 'PAN');
    expect(visibleTitles()).toEqual(['Pan integral', 'Comprar pan']);

    await user.click(screen.getByRole('button', { name: /^Pendientes/ }));
    expect(visibleTitles()).toEqual(['Comprar pan']);

    await user.click(screen.getByRole('button', { name: 'Limpiar búsqueda' }));
    expect(search).toHaveValue('');
    expect(visibleTitles()).toEqual(['Leer documentación', 'Comprar pan']);
    // Search and filters are client-side: only the initial load hit the API.
    expect(api.listTasks).toHaveBeenCalledTimes(1);
    expect(screen.getByText('1 de 3 completadas')).toBeInTheDocument();
  });
});

describe('Errores en mutaciones', () => {
  it('muestra el banner y reintenta la creación fallida', async () => {
    const api = createFakeApi();
    api.createTask.mockRejectedValueOnce(
      new ApiError(500, 'INTERNAL_ERROR', 'Se produjo un error interno.'),
    );
    const user = await renderApp(api);

    await user.type(titleInput(), 'Tarea resistente{Enter}');
    const banner = await screen.findByRole('alert');
    expect(banner).toHaveTextContent('No se pudo crear la tarea. Se produjo un error interno.');
    expect(titleInput()).toHaveValue('Tarea resistente'); // text is kept on failure

    await user.click(within(banner).getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByText('Tarea resistente', { selector: 'label' })).toBeInTheDocument();
    expect(api.createTask).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('reintenta actualizaciones y borrados fallidos y permite cerrar el banner', async () => {
    const task = makeTask('Frágil');
    const api = createFakeApi([task]);
    api.updateTask.mockRejectedValueOnce(new ApiError(0, 'NETWORK_ERROR', 'Sin conexión.'));
    api.deleteTask.mockRejectedValueOnce(new ApiError(0, 'NETWORK_ERROR', 'Sin conexión.'));
    const user = await renderApp(api);

    await user.click(screen.getByRole('checkbox', { name: /como completada/ }));
    const updateBanner = await screen.findByRole('alert');
    expect(updateBanner).toHaveTextContent('No se pudieron guardar los cambios. Sin conexión.');
    await user.click(within(updateBanner).getByRole('button', { name: 'Reintentar' }));
    expect(await screen.findByRole('checkbox', { name: /como pendiente/ })).toBeChecked();

    await user.click(screen.getByRole('button', { name: 'Eliminar «Frágil»' }));
    const deleteBanner = await screen.findByRole('alert');
    expect(deleteBanner).toHaveTextContent('No se pudo eliminar la tarea. Sin conexión.');
    await user.click(within(deleteBanner).getByRole('button', { name: 'Cerrar' }));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByText('Frágil')).toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Eliminar «Frágil»' }));
    expect(await screen.findByText('Tu cuaderno está en blanco')).toBeInTheDocument();
  });
});
