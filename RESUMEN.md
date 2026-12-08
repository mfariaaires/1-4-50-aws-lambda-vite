# RESUMEN.md — Sesión de Planificación y Preparación (`1.4.50-aws-lambda-vite`)

## 1. Estado del entorno verificado
- **Repositorio oficial (GitLab):** `origin` -> `https://gitlab.codecrypto.academy/marlenefariaaires/1.4.50-aws-lambda-vite.git`
- **Repositorio espejo (GitHub para Vercel):** `github` -> `https://github.com/mfariaaires/1-4-50-aws-lambda-vite.git`
- **Estación de trabajo (Windows PowerShell nativo para Claude Code):**
  - Python `3.15.2` (código objetivo fijado a compatibilidad estricta con Python `3.12`)
  - Node.js `v24.10.0` / npm `11.6.1`
  - Docker `29.5.3` / Docker Compose `v5.1.4` (activo)
  - Terraform `v1.7.5` disponible en WSL2 (`wsl bash -lc "terraform ..."`) o vía contenedor Docker oficial
- **Servicios gratuitos preparados:**
  - Cuenta GitHub con repo espejo creado (`mfariaaires/1-4-50-aws-lambda-vite`)
  - Cuenta MongoDB Atlas Free (M0) operativa
  - Cuenta Vercel Hobby (Free) lista para conectar tras el primer push a GitHub

## 2. Decisiones de arquitectura acordadas
1. **Local-First + Ready for AWS:** El backend oficial en `lambda/handler.py` (Python 3.12) y la IaC en `terraform/` (DynamoDB `todo-tasks`, Lambda, API Gateway v2 con CORS e IAM de mínimo privilegio) quedan listos para `terraform apply` en AWS. En local se ejecuta con Docker `amazon/dynamodb-local` (volumen persistente) y un emulador local de API Gateway v2.
2. **Despliegue público real y gratuito en Vercel (Patrón Repository):** Se implementa una arquitectura en capas (`domain`, `application`, `infrastructure`, `interfaces`) con la interfaz `TaskRepository` y dos adaptadores intercambiables por `STORAGE_BACKEND`:
   - `dynamodb` (por defecto): AWS DynamoDB / DynamoDB Local (`boto3`).
   - `mongodb`: MongoDB Atlas Free (`pymongo`) consumido por `api/index.py` en Vercel, reutilizando el mismo dominio, validaciones y router.
3. **Frontend editorial completo:** Vite + React + TypeScript + Tailwind CSS con tipografías Playfair Display y Lora, CRUD completo, edición inline de título, filtros por estado (Todas / Pendientes / Completadas), búsqueda instantánea, contador de progreso y manejo explícito de estados de carga, error con reintento y estado vacío.
4. **Calidad integrada desde el inicio:** Lockfiles commiteados, linters configurados (`ruff`, `eslint`, `prettier`), tests unitarios e integración con alta cobertura (`pytest` + `moto`, `vitest` + Testing Library), 3 ADRs con análisis cuantitativo y pipelines CI (`.gitlab-ci.yml` y `.github/workflows/ci.yml`).

## 3. Fase 0 — Auditoría (completada)
Decisiones aprobadas tras la auditoría:
- **Demo pública oficial:** Vercel + MongoDB Atlas Free. Sin cuenta AWS activa: no se ejecuta `terraform apply`; el flujo AWS queda listo y probado con DynamoDB Local, `moto` y `terraform validate`.
- **Bloque `cc:que-se-valora`:** se conserva intacto al final del `README.md` definitivo.
- **Mapa de códigos HTTP:** `400` (`INVALID_JSON`, `INVALID_ID`, `INVALID_QUERY`), `422` (`VALIDATION_ERROR`), `404` (`NOT_FOUND`, `ROUTE_NOT_FOUND`), `405` (`METHOD_NOT_ALLOWED` + header `Allow`), `500` (`INTERNAL_ERROR`).
- **Reglas de negocio:** campos desconocidos ignorados; `PUT` parcial que siempre actualiza `updatedAt` y nunca crea (sin upsert); `title` guardado tras `strip()` y medido en code points; duplicados permitidos; timestamps ISO 8601 UTC con milisegundos; orden `createdAt` desc con desempate por `id`; `/health` sin ping a la base de datos.
- **Entorno:** Terraform no está instalado en WSL → se usará el contenedor `hashicorp/terraform:1.7.5`. El host solo tiene Python 3.15 → lint y tests se ejecutan en `python:3.12-slim`.
- `REQUERIMIENTO.md`: copia íntegra del enunciado original (`README.md` de `HEAD`, verificado idéntico con `diff`). El único cambio local del `README.md` (frase del objetivo) queda sin commitear hasta la Fase 5.

## 4. Fase 1 — Base del proyecto y backend en capas (completada)
Rama: `feature/phase-1-backend`.

### Archivos creados
- **Base:** `.gitignore`, `.gitattributes` (finales de línea LF para contenedores y CI), `.env.example`, `pyproject.toml` (pytest, coverage, ruff), `requirements.txt` (`boto3==1.44.20`, `pymongo==4.20.2`), `requirements-dev.txt` (`pytest==9.2.0`, `pytest-cov==7.1.0`, `moto[dynamodb]==5.2.7`, `mongomock==4.3.0`, `ruff==0.17.6`), `docker-compose.yml`.
- **`lambda/domain/`:** `models.py` (entidad `Task`, validaciones, `TaskStatus`), `exceptions.py` (errores tipados), `repository.py` (puerto `TaskRepository`).
- **`lambda/application/task_service.py`:** casos de uso CRUD, filtro por estado y búsqueda case-insensitive.
- **`lambda/infrastructure/`:** `dynamodb_repository.py`, `mongodb_repository.py`, `factory.py` (selección por `STORAGE_BACKEND` con imports perezosos).
- **`lambda/interfaces/http_router.py`:** mini-framework HTTP (rutas con plantilla, 404/405, CORS, sobre de error fijo, adaptadores API Gateway v2).
- **`lambda/handler.py`:** `lambda_handler` + raíz de composición (`get_router()` reutilizable por Vercel).
- **`scripts/`:** `init_dynamodb.py` (idempotente, con reintentos, se niega a ejecutarse sin endpoint local), `local_api_server.py` (emulador de API Gateway v2 solo con la librería estándar).
- **`tests/`:** `conftest.py`, `unit/test_models.py`, `unit/test_task_service.py`, `unit/test_http_router.py`, `integration/test_dynamodb_repository.py` (moto), `integration/test_mongodb_repository.py` (mongomock), `integration/test_lambda_handler.py` (moto + factory).

### Decisiones y ajustes técnicos
- `lambda` es palabra reservada de Python: su contenido se importa como paquetes de primer nivel (`domain`, `application`...), igual que dentro del zip de Lambda. pytest lo resuelve con `pythonpath = ["lambda", "."]`; el servidor local y (en Fase 2) `api/index.py` insertan `lambda/` en `sys.path`.
- `GET /tasks` devuelve un **array JSON** de tareas (contrato mínimo, cómodo para el frontend).
- DynamoDB: `UpdateItem` con `ConditionExpression attribute_exists(id)` (sin upsert), `PutItem` con `attribute_not_exists(id)`, `DeleteItem` con `ReturnValues=ALL_OLD` para detectar el 404, y `Scan` paginado con `LastEvaluatedKey`. Solo se usan las 5 acciones de la política IAM.
- MongoDB: el UUID se guarda como `_id`; `find_one_and_update(upsert=False)`; los errores de pymongo se convierten en `StorageError` sin filtrar la URI.
- Errores inesperados → `500 INTERNAL_ERROR` genérico; la traza solo va al log del servidor (CloudWatch).
- `docker-compose.yml`: DynamoDB Local `2.6.1` con `-sharedDb -dbPath` sobre el volumen con nombre `dynamodb-data` (como `root` para poder escribir), expuesto en el host en `:8001`. El servicio `api` (Python 3.12) instala dependencias, ejecuta `init_dynamodb.py` y arranca el emulador en `:8000`. El servicio `dev` (perfil `tools`) ejecuta ruff + pytest en 3.12.
- ruff: se permiten imports dentro de funciones en `lambda/infrastructure/` (carga perezosa deliberada de los drivers).

### Evidencias de verificación (reales)
- `ruff check .` → `All checks passed!` · `ruff format --check .` → `27 files already formatted` (Python 3.12.16).
- `pytest --cov` → **108 passed**. Cobertura **global 99 %** (449 sentencias, 2 sin cubrir); **dominio + aplicación 100 %** (`coverage report --include=... --fail-under=80` OK; `--fail-under=70` global OK).
- `docker compose up -d` → tabla creada (`Tabla 'todo-tasks' creada (PK: id String, PAY_PER_REQUEST).`), `GET /health` → `200 {"status": "ok", "storageBackend": "dynamodb", "version": "1.0.0"}` con headers CORS.
- CRUD real con `curl`: `POST` 201 (título guardado tras `strip()`), `GET` lista ordenada desc, `?status=pending&q=ARQUI` filtra bien, `GET /{id}` 200, `PUT` 200 con `updatedAt` nuevo, `DELETE` 200 `{"deleted": true, "id": ...}` y repetido → 404.
- Errores: título vacío / >200 / `completed:"true"` / `PUT {}` → 422; JSON malformado → 400 `INVALID_JSON`; UUID inválido → 400 `INVALID_ID`; `status=done` → 400 `INVALID_QUERY`; id inexistente → 404 `NOT_FOUND`; `/nope` → 404 `ROUTE_NOT_FOUND`; `PATCH /tasks` → 405 con `Allow: GET, OPTIONS, POST`; `OPTIONS` → 204.
- Persistencia: tras `docker compose restart dynamodb-local` y tras `docker compose down` + `up` (volumen conservado), las 2 tareas siguen presentes y el init informa `La tabla 'todo-tasks' ya existe`. Durante los ~4 s de arranque de la JVM de DynamoDB Local la API responde `500 INTERNAL_ERROR` controlado y se recupera sola.

## 5. Fase 2 — Infraestructura Terraform y adaptador Vercel (completada)
Rama: `feature/phase-2-infra-vercel` (creada desde `feature/phase-1-backend`).

### Archivos creados / modificados
- **`terraform/`:** `versions.tf`, `providers.tf`, `variables.tf` (con validaciones), `dynamodb.tf`, `iam.tf`, `lambda.tf`, `apigateway.tf`, `outputs.tf` (`api_url`, `dynamodb_table_name`, `lambda_function_name`), `terraform.tfvars.example` y `.terraform.lock.hcl`.
- **Vercel:** `api/index.py` (clase `handler` sobre `BaseHTTPRequestHandler`, solo librería estándar), `vercel.json` y `.python-version` (`3.12`).
- **Tests:** `tests/integration/test_vercel_api.py` (21 casos con mongomock).
- **Configuración:** en `pyproject.toml`, `api` se añade a la fuente de cobertura y se permite `PLR0917` en tests parametrizados.

### Ajustes técnicos respecto al plan inicial
1. **Ruta `$default` en API Gateway** además de las 6 rutas explícitas (`GET /health` + CRUD). Sin ella, API Gateway respondería a rutas o métodos desconocidos con su propio `{"message":"Not Found"}`. Con ella, la Lambda devuelve el mismo sobre de error JSON (404/405 con `Allow`) que en local y en Vercel.
2. **CORS en AWS:** con `cors_configuration`, API Gateway responde los preflight y sus headers sustituyen a los de la Lambda. El origen se define una sola vez (`var.cors_allow_origin`) y alimenta tanto la API como la variable `CORS_ALLOW_ORIGIN` de la Lambda.
3. **Lambda en `arm64` (Graviton)**: el código es Python puro y en arm64 el precio por GB-s es menor. Memoria 256 MB, timeout 10 s. Log group explícito con retención de 14 días, para que no crezca indefinidamente.
4. **Throttling del stage `$default`** (20 rps / ráfaga de 50) como protección básica de coste ante abuso.
5. **Proveedores:** `aws ~> 6.0` (bloqueado en 6.75.0) y `archive ~> 2.7` (2.8.1). El lockfile incluye hashes para linux/windows/darwin (amd64 y arm64), así `terraform init` es reproducible en CI y en cualquier equipo.
6. **ZIP de Lambda:** solo código propio. Pesa 13 KB y no incluye `boto3` (ya viene en el runtime) ni `pymongo` (nunca se importa con `dynamodb`).
7. **Vercel:** `framework: null`, instalación y build con `--prefix frontend`, salida en `frontend/dist`, y `includeFiles: "lambda/**"` + `excludeFiles` de cachés en la función. Hay dos rewrites: `/api/(.*)` → `/api/index.py` y un fallback SPA `/((?!api/).*)` → `/index.html` (Vercel sirve antes los archivos estáticos que existen).
8. **`api/index.py` normaliza el prefijo:** `/api/x` → `/x`, `/api` → `/`, y las rutas sin prefijo se dejan igual. Así funciona tanto si Vercel entrega la ruta original como si ya llega sin prefijo.
9. **`.python-version` = `3.12`** para fijar el runtime de Vercel al mismo que el de AWS Lambda.

### Riesgos a comprobar en el despliegue real (Fase 6)
- Que el runtime Python de Vercel entregue a la función la ruta original (`/api/tasks/...`) tras el rewrite. Es el comportamiento documentado, pero solo se puede confirmar desplegando.
- Que la presencia de `pyproject.toml` en la raíz no cambie la forma en que Vercel instala dependencias (debe usar `requirements.txt`).

### Evidencias de verificación (reales)
- **Terraform** (contenedor `hashicorp/terraform:1.7.5`): `terraform fmt -check -recursive` → OK. `terraform init -backend=false` → `Terraform has been successfully initialized!`. `terraform validate` → `Success! The configuration is valid.`
- **Exclusiones del ZIP:** copié `lambda/` al scratchpad y añadí `__pycache__/*.pyc`, `stray.pyc`, `debug.log`, `notes.tmp` y `handler.py~`. Generé el ZIP con el mismo bloque `archive_file` → 13 archivos `.py`, 13 177 bytes, `BASURA EN ZIP: ninguna`.
- **IAM:** la política inline contiene exactamente `PutItem`, `GetItem`, `UpdateItem`, `DeleteItem` y `Scan` sobre `aws_dynamodb_table.todo_tasks.arn`, sin comodines.
- **Python 3.12.16:** `ruff check .` → `All checks passed!`. `ruff format --check .` → `29 files already formatted`. `pytest --cov` → **129 passed**. Cobertura global **99 %** (483 sentencias, 3 sin cubrir), dominio + aplicación **100 %**, y los umbrales de 80 % y 70 % se cumplen.
- **`api/index.py` aislado** (Python 3.12 sin dependencias instaladas, `python -I`, cwd `/tmp`): `GET /api/health` → 200 `mongodb`, `OPTIONS` → 204, `/api/nope` → 404 `ROUTE_NOT_FOUND`, `GET /api/tasks` sin `MONGODB_URI` → 500 `INTERNAL_ERROR` controlado. Ni `pymongo` ni `boto3` se importan. Así se confirma que el adaptador solo usa la librería estándar y delega toda la lógica en `get_router()`.
- **Escaneo de secretos** en `terraform/`, `api/`, `vercel.json` y `.env.example` (contraseñas, tokens, claves `AKIA…` y URIs de MongoDB con credenciales) → `Sin coincidencias de secretos.`

## 6. Fase 3 — Frontend editorial (completada)
Rama: `feature/phase-3-frontend` (creada desde `feature/phase-2-infra-vercel`).

### Archivos creados
- **Configuración:** `frontend/package.json` (versiones exactas), `package-lock.json`, `eslint.config.js`, `.prettierrc`, `.prettierignore`, `tsconfig.json`, `vite.config.ts`, `index.html` (Playfair Display + Lora desde Google Fonts), `.env.example` y `public/` (`favicon.svg`, `check.svg`).
- **Código:** `src/main.tsx`, `App.tsx`, `index.css` (tokens `@theme` de Tailwind v4), `vite-env.d.ts`, `types/task.ts`, `services/taskApi.ts`, `hooks/useTasks.ts` y los componentes `Header`, `TaskStats`, `TaskForm`, `TaskFilters`, `TaskItem`, `TaskList` y `ErrorBanner`.

### Stack (versiones fijadas)
React 19.3.1 · Vite 8.4.2 · Tailwind CSS 4.3.5 (`@tailwindcss/vite`) · TypeScript 6.0.3 · ESLint 10.16 + typescript-eslint 8.75 (`strictTypeChecked` + `stylisticTypeChecked`) + react-hooks 7.1 (reglas del React Compiler) + react-refresh · Prettier 3.10 + `prettier-plugin-tailwindcss`.

### Decisiones y ajustes técnicos
1. **TypeScript 6.0 en lugar de 7.0:** la última versión disponible es 7.0.2, pero `typescript-eslint` 8.75 solo admite `typescript >=4.8.4 <6.1.0`. Se fija `6.0.3` para mantener el lint con tipos.
2. **Filtrado y búsqueda en el cliente:** la lista completa se carga una vez (`GET /tasks` sin parámetros) y el filtro y la búsqueda se aplican en memoria. La búsqueda es instantánea, sin peticiones por tecla, y el contador de progreso siempre refleja el total real. `taskApi.listTasks` también admite `status` y `q`, alineado con el backend, para otros clientes.
3. **Reglas espejo del backend:** el título se valida tras `trim` y se mide en code points (`Array.from`, la misma unidad que `len()` en Python). El orden es `createdAt` desc con desempate por `id` desc. Así la UI coincide con la API sin volver a pedir la lista.
4. **URL de la API:** se usa `VITE_API_URL` si está definida (se eliminan las barras finales). Si no, en un build de producción se usa `/api` (la función de Vercel en el mismo dominio). En desarrollo sin la variable se lanza un error `CONFIG_ERROR` explícito que se muestra en la UI. La URL se resuelve de forma perezosa, así que un error de configuración nunca deja la página en blanco.
5. **Cliente HTTP:** `ApiError` tipado (`status`, `code`, `message`, `details`). Analiza el sobre `{ error: { code, message, details } }`, convierte los fallos de red en `NETWORK_ERROR` con un mensaje en español y deja pasar los `AbortError` de las cancelaciones.
6. **Reintento de operaciones fallidas:** la mutación fallida se guarda como dato (`{ kind: 'create' | 'update' | 'delete', ... }`) y `ErrorBanner` → «Reintentar» la vuelve a ejecutar. Los errores de carga inicial muestran su propio bloque con «Reintentar», que reejecuta el efecto mediante un `reloadToken`. Con esto se cumplen las reglas del React Compiler: nada de `setState` síncrono en efectos ni callbacks referenciados antes de declararse.
7. **Estados de la UI:**
   - skeletons con `aria-busy` durante la carga;
   - spinner y botones o controles deshabilitados por tarea (`saving` / `deleting`) y en el formulario (`Añadiendo…`);
   - dos estados vacíos distintos («Tu cuaderno está en blanco» frente a «Ningún resultado», con un mensaje según la búsqueda o el filtro y el botón «Ver todas las tareas»);
   - edición inline con `Enter`, `Escape`, «Guardar» y «Cancelar» (también se entra con doble clic en el título).
8. **Accesibilidad y responsive:** etiquetas en todos los controles, `aria-pressed` en los filtros, `role="progressbar"`, `role="alert"`/`status`, anillos de foco visibles, `prefers-reduced-motion` y diseño en una columna de `max-w-2xl` que pasa a vertical en móvil.
9. **Script `build` = `tsc --noEmit && vite build`**, para que Vercel y la CI no puedan publicar un build con errores de tipos.

### Evidencias de verificación (reales)
- `npx prettier --check .` → `All matched files use Prettier code style!`
- `npx tsc --noEmit` → sin errores.
- `npm run lint` (`--max-warnings=0`) → sin errores ni avisos. En la primera pasada detectó 15 problemas reales (`setState` síncrono en un efecto, closures usados antes de declararse, `FormEvent` obsoleto, promesas sin gestionar en handlers, aserciones innecesarias), todos corregidos.
- `npm run build` → `dist/index.html` 1,00 kB · CSS 23,00 kB (5,31 kB gzip) · JS 238 kB (74,7 kB gzip) · `✓ built in 448ms`.
- `vite.config.ts` (`outDir: 'dist'`) coincide con `vercel.json` (`"outputDirectory": "frontend/dist"`).
- `vite preview`: `/` → 200, `/check.svg` y `/favicon.svg` → 200 `image/svg+xml`. El bundle contiene `http://localhost:8000` tomado de `frontend/.env`. En `src/` no hay URLs (solo un ejemplo dentro de un comentario JSDoc).
- `vite dev` (`:5173`) sirve la app e inyecta `import.meta.env.VITE_API_URL = "http://localhost:8000"`.
- Preflight CORS desde `Origin: http://localhost:5173` → `204` con `Access-Control-Allow-Origin: *` y los métodos y headers correctos.
- **Cliente real `taskApi.ts` ejecutado con Node 24 contra la API local + DynamoDB Local:**
  - `health` → `dynamodb`;
  - `createTask` (título guardado tras `trim`) → filtro `status=pending&q=FRONTEND` → `updateTask` (`completed` y título) → `getTask` → `deleteTask` → `getTask` 404 `NOT_FOUND`;
  - errores tipados: 422 `VALIDATION_ERROR` (título vacío, `completed` no booleano), 400 `INVALID_ID`;
  - backend caído → `NETWORK_ERROR`; desarrollo sin variable → `CONFIG_ERROR`; producción sin variable → `/api`.
- **Render de componentes (SSR mediante Vite):** cabecera editorial, estadísticas, formulario (`0/200`), filtros con contadores, skeleton (`aria-busy="true"`), estado de error con «Reintentar», los dos estados vacíos (con mensajes según la búsqueda o el filtro), lista y tarea en estado «Guardando…».
- **Limitación:** la extensión Claude in Chrome no estaba conectada, así que no se pudo hacer una prueba visual interactiva en el navegador (clics, teclado). La interacción quedará cubierta por los tests de `vitest` + Testing Library + `user-event` de la Fase 4.
- **Escaneo de secretos** en `frontend/` (sin `node_modules`, `dist` ni el lockfile) → `Sin coincidencias de secretos.` `frontend/.env` está ignorado (`.gitignore:2:.env`).

## 7. Fase 4 — Tests del frontend, cobertura y pipelines de CI (completada)
Rama: `feature/phase-4-tests-ci` (creada desde `feature/phase-3-frontend`).

### Archivos creados / modificados
- **Frontend:** `vitest.config.ts` (entorno jsdom, cobertura v8 con umbrales del 80 % en líneas, sentencias y funciones y del 75 % en ramas), `src/__tests__/setup.ts`, `src/__tests__/taskApi.test.ts` (22 tests) y `src/__tests__/App.test.tsx` (13 tests). En `package.json` se añaden los scripts `test` (`vitest run --coverage`) y `test:watch`; en `tsconfig.json` se incluye `vitest.config.ts`.
- **Backend:** `tests/unit/test_architecture.py` (regla de dependencias comprobada con AST). Se estabiliza `test_vercel_api.py`, se sustituyen los canarios de los tests y se añade `precision = 2` a la cobertura.
- **CI:** `.gitlab-ci.yml` y `.github/workflows/ci.yml` (espejo, con 4 jobs cada uno). En `.gitignore` se añaden `.cache/` y `pytest-report.xml`.
- **Componente:** `TaskFilters.tsx` (corrección de accesibilidad, ver más abajo).

### Dependencias de test (versiones exactas)
vitest 5.1.2 · @vitest/coverage-v8 5.1.2 · @testing-library/react 16.3.3 · @testing-library/user-event 14.6.14 · @testing-library/jest-dom 8.0.0 · @testing-library/dom 10.4.2 · jsdom 29.1.1.

### Ajustes técnicos y hallazgos
1. **jsdom 29.1.1 en lugar de 31.0.1:** jsdom 30+ exige Node `^24.15`, mientras que el entorno local tiene Node 24.10.0 (avisos `EBADENGINE`). La versión 29.1.1 es la más reciente compatible con Node `>=24.0`, así que funciona tanto en local como en la CI.
2. **Bug de accesibilidad encontrado por los tests:** el nombre accesible de los botones de filtro era `Todas3`, porque no había espacio entre la etiqueta y el contador `<span>`, y un lector de pantalla lo leería mal. Se corrige con un espacio real (`Todas 3`) y se ajusta el margen visual (`ml-0.5`).
3. **Test intermitente detectado (backend, Fase 2):** `test_query_params_filter_and_search` fallaba en ~3 de cada 8 ejecuciones. Las tres tareas se creaban en el mismo milisegundo y el desempate por `id` (UUID aleatorio) cambiaba el orden. El comportamiento de la API es el especificado; el error estaba en el test, que asumía el orden de creación. Ahora ese test compara de forma independiente del orden, porque la ordenación ya se prueba de forma determinista con un reloj fijo en `test_task_service.py`. Verificación: los tests de integración pasan en 20 de 20 ejecuciones seguidas.
4. **Canarios de fuga sin apariencia de credencial:** dos tests usaban URIs ficticias del tipo `mongodb://user:...@host` para comprobar que los errores no filtran datos internos. No son secretos, pero podrían disparar falsos positivos en escáneres como GitHub push protection o GitLab Secret Detection. Se sustituyen por el marcador neutro `LEAK-CANARY-7F3A`.
5. **Arquitectura comprobada con AST:** `domain/` no importa `application`, `infrastructure`, `interfaces`, `handler` ni drivers (`boto3`, `botocore`, `pymongo`, `bson`, `mongomock`, `moto`). `application/` solo depende de `domain`. Un test de control verifica que el detector sí encuentra una violación, para que la comprobación no pueda «pasar» en vacío.
6. **Doble de la API en los tests de UI:** un `TaskApi` en memoria con `vi.fn` que imita el contrato real. Las promesas se controlan con `deferred()`, lo que permite comprobar los estados intermedios (skeleton, «Añadiendo…», «Guardando…», controles deshabilitados) antes de resolverlas.
7. **CI:**
   - **GitLab:** jobs `python-lint` y `terraform` en `lint`, `python-tests` en `test` y `frontend` en `build` (con `needs: []` para que arranque sin esperar). La caché de pip y npm usa como clave los lockfiles. Hay informes JUnit y Cobertura (cobertura visible en los MR) y expresiones `coverage:` para el badge. `terraform` usa `hashicorp/terraform:1.7.5` con `entrypoint: [""]`. Las reglas de `workflow` evitan pipelines duplicados (rama + MR).
   - **GitHub:** los mismos 4 jobs, con `permissions: contents: read`, `concurrency` con cancelación y artefactos de cobertura. Terraform se ejecuta con `docker run hashicorp/terraform:1.7.5`, porque el runtime de Node de las acciones no funciona dentro de contenedores Alpine.
   - Ningún pipeline necesita ni usa credenciales de nube.

### Evidencias de verificación (reales)
- **Frontend:**
  - `npx prettier --check .` → OK · `npm run lint` → 0 errores y 0 avisos (las reglas `strictTypeChecked` también se aplican a los tests) · `npx tsc --noEmit` → OK.
  - `npm test` → **35 passed** (22 `taskApi` + 13 `App`), estable en 3 de 3 ejecuciones.
  - Cobertura v8: **sentencias 96.08 % (270/281) · ramas 88.88 % (152/171) · funciones 97.59 % (81/83) · líneas 97.68 % (253/259)**.
  - `npm run build` → OK.
- **Backend (Python 3.12.16):** `ruff check .` → `All checks passed!` · `ruff format --check .` → `30 files already formatted` · `pytest --cov` → **136 passed** (incluidos los 7 de arquitectura).
- **Cobertura exacta del backend:** **global 99.10 %** (483 sentencias, 3 sin cubrir; 72 ramas, 2 parciales) · **dominio + aplicación 100.00 %**. `--fail-under=70` y `--fail-under=80` → OK.
- **YAML:** ambos archivos se parsean (PyYAML) con 4 jobs cada uno. `actionlint` sobre `.github/workflows/ci.yml` → sin problemas.
- **Ejecución local de los jobs de `.gitlab-ci.yml`:** cada job corre en su propia imagen con su `before_script` + `script` literales, sobre una copia limpia con solo los archivos versionables (ninguno es `node_modules`, `.env`, `dist` ni `.terraform`). La red estaba muy lenta durante la sesión (~40–75 kB/s) y las imágenes no tenían caché, así que la ejecución completa se canceló a mitad. Este es el estado real:

  | Job | Resultado de la ejecución literal | Verificación equivalente ya superada |
  | :-- | :-- | :-- |
  | `python-lint` | **PASSED**: primero con la instalación completa (930 s) y después con el job optimizado, que solo instala `ruff==0.17.6` (277 s, casi todo descargando la rueda de 10,6 MB). `Python 3.12.16` · `All checks passed!` · `30 files already formatted` | — |
  | `python-tests` | **Cancelado** mientras descargaba dependencias (pip sin caché) | Mismos comandos en `python:3.12-slim` (servicio `dev`): 136 passed, 99.10 % global, 100.00 % dominio + aplicación, umbrales OK. La expresión `coverage:` encaja con la línea `TOTAL ... 99.10%` de ese log. |
  | `frontend` | **No llegó a ejecutarse** | Mismos comandos en local: `prettier --check`, `lint`, `tsc --noEmit`, `npm test` (35 passed, 97.68 % de líneas), `npm run build`. |
  | `terraform` | **No llegó a ejecutarse** | Mismos comandos con la misma imagen `hashicorp/terraform:1.7.5` en la Fase 2: `fmt -check` OK, `init -backend=false` OK, `validate` → `Success!`. |

  Queda pendiente para el primer push confirmar en los runners reales de GitLab y GitHub que `npm ci` sobre Linux instala el `package-lock.json` generado en Windows. Vite 8, Tailwind 4 y Rolldown usan binarios nativos opcionales por plataforma.
- **Optimización de `python-lint`:** en ambos pipelines el job instala solo `ruff==0.17.6` en lugar de `requirements-dev.txt` (que arrastra boto3, pymongo, moto, etc.). La versión queda duplicada entre `requirements-dev.txt` y los dos pipelines; los tres archivos llevan un comentario que pide mantenerlas sincronizadas. Tras el cambio, el YAML se vuelve a validar y `actionlint` no encuentra problemas.
- **Secretos:** el escaneo de los archivos versionables (URIs con credenciales, claves `AKIA…`, claves privadas, asignaciones de contraseñas o tokens) no encuentra ninguna coincidencia. En la primera pasada, la expresión regular tenía un fallo (`\s` dentro de corchetes en ERE) que habría ocultado los canarios del punto 4; se corrigió y se repitió el escaneo. Los únicos valores de prueba son `"testing"` (credenciales AWS ficticias para `moto`) y hosts `mongodb://localhost` / `atlas.invalid`, sin credenciales.

## 8. Fase 5A — Capturas, variables de entorno y ADRs (completada)
Rama: `feature/phase-5-docs-adrs` (creada desde `feature/phase-4-tests-ci`).

### Archivos creados / modificados
- `docs/screenshots/desktop.png` (1280×900) y `docs/screenshots/mobile.png` (390×844).
- `.env.example`: se añaden `VITE_API_URL` (documentada como referencia; Vite la lee de `frontend/.env`) y `LOG_LEVEL`, que el código leía sin estar documentada. Se aclara que `docker compose up -d` no necesita ningún `.env`. `frontend/.env.example` ya existía desde la Fase 3 con `VITE_API_URL=http://localhost:8000`.
- `docs/adrs/001-api-gateway-v2-vs-function-url.md`, `002-repository-pattern-dynamodb-mongodb.md` y `003-dynamodb-pay-per-request-cost-analysis.md`.

### Cómo se generaron las capturas (sin dependencias nuevas)
- **Datos aislados:** la tabla `todo-tasks` de DynamoDB Local contenía tareas creadas durante las pruebas manuales en el navegador. Para no modificarlas ni publicarlas, se levantó una **instancia temporal de la misma API local** (misma imagen y código, mismo DynamoDB Local) contra una tabla `todo-tasks-screenshots` con 7 tareas de demostración (3 completadas, 4 pendientes, intercaladas). Al terminar se eliminaron la tabla, el contenedor y el Vite temporal (`:5174`, con `--bypass-lock` porque Vite 8 detectó el dev server en `:5173`). La tabla original sigue intacta, con sus 5 tareas.
- **Chrome headless controlado por el protocolo DevTools** desde un script del scratchpad (`WebSocket` nativo de Node 24, sin paquetes npm), con emulación real de dispositivo.
- **Artefacto detectado y evitado:** con `--window-size=390,844`, Chrome headless en Windows maqueta la página a **504 px** de ancho (mínimo de ventana) y recorta la captura, con lo que parecía un fallo responsive que no existe. Con `Emulation.setDeviceMetricsOverride` el resultado es correcto.
- **Verificación de render** (métricas leídas de la propia página antes de capturar):
  - escritorio: `innerWidth 1280`, `scrollWidth 1280`, 7 tareas, progreso 43 %, fuentes `Lora` y `Playfair Display` cargadas;
  - móvil: `innerWidth 390`, `scrollWidth 390` (sin desbordamiento horizontal), 7 tareas, 43 %, mismas fuentes;
  - las dos imágenes se revisaron visualmente.

### Hallazgo pendiente de decisión: cuerpos no UTF-8 se guardan corruptos
Al sembrar los datos de demostración desde Git Bash, el JSON salió en la codificación de Windows y no en UTF-8. La API **no lo rechazó**: `request_from_apigw_v2` (`lambda/interfaces/http_router.py`) y `api/index.py` decodifican con `errors="replace"`, y se guardaron títulos como `presentaci�n` con `201 Created`. Los clientes reales (el navegador, `JSON.stringify` + `fetch`) siempre envían UTF-8, así que el frontend no se ve afectado, pero la API acepta datos corruptos sin avisar. **Propuesta:** decodificar en modo estricto y responder `400 INVALID_JSON` («El cuerpo de la petición no es UTF-8 válido»), con un test. Los datos de demostración se regeneraron enviando JSON con escapes `\u` (ASCII), independiente de la codificación de la consola.

### Mediciones para el ADR 003 (Python 3.12, `python:3.12-slim`)
- **Tamaño:** ZIP propio de 13.177 B (`archive_file`, Fase 2) y 31.278 B descomprimido, frente a FastAPI 0.165 + Mangum + pydantic 2.14 con 5.279.113 B de ZIP (~400×).
- **Arranque en frío:** A/B intercalado, 15 muestras por variante, proceso nuevo por muestra:
  - import del router propio: 282 ms; FastAPI + Mangum: 953 ms (**3,4×**);
  - INIT completo con recurso `boto3`: 985 frente a 1.382 ms (**1,40×, −397 ms**);
  - `boto3` supone el **71 %** del INIT propio;
  - router en caliente: 13 µs por petición.
- **Ruido de medición documentado:** una medición previa sin intercalar varió entre 41 y 233 ms solo para la stdlib (Docker Desktop en Windows con CPU compartida). Por eso el ADR se apoya en las proporciones intercaladas y no en los milisegundos absolutos.
- **Precios:** confirmados en las páginas de AWS de diciembre de 2026 los de DynamoDB bajo demanda (0,625 $ y 0,125 $ por millón), las peticiones de Lambda y la duración x86, y API Gateway HTTP (1 $/M). No se pudieron reconfirmar el aprovisionado (0,00065 $/WCU-h y 0,00013 $/RCU-h) ni la tarifa exacta de arm64: el ADR los marca como «tarifa de referencia, verificar». Las tablas se calcularon con un script (no a mano) y se volvieron a comprobar.
- **Conclusión honesta del ADR 003:** bajo demanda es entre ~3 y ~6 veces más barato con tráfico a ráfagas y cuesta 0 en reposo. Con tráfico sostenido y autoescalado ideal, el aprovisionado sale más barato a partir de ~1 M de peticiones al mes (−42 % a 100 M), con un punto de equilibrio en el **28,9 % de utilización**. El mayor factor de coste es el `Scan`, que crece con la tabla.

## 9. Fase 5B — Corrección UTF-8, ADRs y `README.md` final (completada)
Rama: `feature/phase-5-docs-adrs`.

### Corrección UTF-8 (hallazgo de la Fase 5A)
- **Diseño:** los adaptadores de transporte ya no decodifican. `request_from_apigw_v2` entrega los cuerpos `isBase64Encoded` como `bytes` y `api/index.py` entrega los bytes crudos. La decodificación ocurre en un único punto, `parse_json_object`, en **modo estricto**. Los bytes UTF-8 inválidos devuelven `400 INVALID_JSON` («El cuerpo de la petición no está codificado en UTF-8 válido.») y no se persiste nada. Ya no queda ningún `errors="replace"` en el código. El servidor local ya codificaba en base64 los cuerpos no UTF-8, así que hereda el comportamiento sin cambios.
- **Tests nuevos (8):**
  - router: POST y PUT con bytes Latin-1 → 400 sin cambios en el repositorio; bytes UTF-8 válidos con acentos, CJK y emoji → 201 conservando cada carácter; cuerpo de solo espacios en bytes → 400;
  - handler + `moto`: evento base64 Latin-1 → 400 con la tabla vacía; base64 UTF-8 → 201 con el acento intacto en DynamoDB;
  - Vercel + `mongomock`: Latin-1 → 400 sin documentos; UTF-8 → título guardado literalmente; y el mismo caso por HTTP real con la clase `handler`.
  - Se actualiza el test del adaptador, que ahora espera `bytes`.
- **Verificación end-to-end:** se reinició el servicio `api` y se repitió exactamente la petición del hallazgo (`--data-binary` con `"presentación"` en Latin-1) contra `http://localhost:8000`: `400 INVALID_JSON`, tabla con el mismo número de tareas antes y después.

### Otros cambios
- **ADR 002 (Contexto):** se justifica el adaptador MongoDB Atlas M0. El acceso y la facturación de AWS están restringidos geográficamente desde Venezuela, lo que impide operar una cuenta activa para `terraform apply`. El flujo oficial sigue siendo 100 % AWS y MongoDB es solo un adaptador intercambiable para una demo persistente en Vercel. La cobertura citada se actualiza a 99,11 % con 144 tests.
- **ADR 001:** se añade la causa de que no haya cuenta activa, con un enlace al ADR 002. El ADR 003 no cambia (aprobado tal cual).
- **Nombres descriptivos:** las variables de una letra pasan a nombres del dominio (`task`, `status`, `name`/`value`, `raw_headers`; `left`/`right` en el comparador del frontend). Es un cambio sin efecto en el comportamiento, verificado con las suites completas.
- **`README.md` definitivo:**
  - qué resuelve y diagrama ASCII de los tres flujos (AWS, local y Vercel + Atlas);
  - estructura y regla de capas;
  - arranque local en PowerShell y Bash con URLs exactas;
  - capturas, contrato de la API y tabla de errores;
  - `curl` reales (201, 200 con array, 200, 422 y 200);
  - comandos y métricas de verificación;
  - 6 decisiones con su *trade-off* y resumen numérico del ADR 003;
  - tabla de revisión crítica con 12 hallazgos;
  - despliegue en AWS y Vercel con el marcador `<!-- VERCEL_PUBLIC_URL -->` para la Fase 6.
  - Al final, el bloque `cc:que-se-valora` **extraído por programa** de `REQUERIMIENTO.md` (idéntico byte a byte) y la firma como última línea del archivo.
- **Ejemplos `curl` reales sin exponer datos personales:** se generaron con una instancia temporal de la misma API (código con el fix UTF-8) sobre una tabla vacía `todo-tasks-readme`, eliminada después junto con su contenedor.
- **Corrección de una instrucción del README:** la nota para ejecutar la API sin contenedor no indicaba copiar `.env`. Sin él, `DYNAMODB_ENDPOINT_URL` queda vacío y `boto3` apuntaría a AWS real. Ahora el paso es explícito.

### Auditorías
- **Secretos en el historial** (`git log --all -p | grep -iE 'api_key|secret|password'`, 24 commits): ningún secreto real. Las coincidencias son texto de documentación, valores ficticios (`local`, `testing`), el marcador `<password>` de `.env.example` y los dos **canarios antiguos** (`mongodb://user:secret@host`, `mongodb://user:pass@host`, sustituidos en la Fase 4), presentes en los commits `5ed7277` y `034c3bb`, **que nunca se han subido** (el remoto solo tiene `origin/main`). Un escaneo adicional de formatos de token reales (AWS `AKIA`/`ASIA`, Atlas con credenciales, claves privadas, GitHub, GitLab, Slack, OpenAI y Google) no encuentra nada.
- **Nombres genéricos:** ningún identificador del tipo `tmp`, `data2`, `aux` o similar en el código vivo. Tampoco hay `TODO`/`FIXME` ni archivos temporales versionados.
- **Redacción:** ningún archivo ni commit propio menciona criterios de evaluación. Las únicas coincidencias (fuera del bloque original) están en archivos o commits ajenos a este trabajo: una línea de la especificación `CLAUDE.md` y el commit `16ff73b` del curso, ya publicado en `origin/main`.
- **Comandos del README:**
  - comprobación estática sin problemas (enlaces, rutas, scripts npm, servicios de compose y 9 datos contrastados con el repositorio);
  - todos los comandos ejecutados literalmente con exit 0: `docker compose --profile tools run --rm dev` (144 passed, 99,11 %); el comando de umbrales (99,11 % y 100,00 %); `prettier`, `lint`, `tsc`, `npm test` (35 passed; 97,68 / 96,08 / 88,88 / 97,59 %) y `build`; Terraform `fmt -check`, `init -backend=false` y `validate`.

### Métricas finales
- **Backend:** 144 tests, cobertura global 99,11 % (489 sentencias, 3 sin cubrir) y 100,00 % en dominio + aplicación.
- **Frontend:** 35 tests; líneas 97,68 %, sentencias 96,08 %, ramas 88,88 %, funciones 97,59 %.

## 10. Próximo paso
Merge de las ramas de fase en `main`, push a `origin` (GitLab) y `github`, y Fase 6 (despliegue en Vercel). Pendiente de confirmación.