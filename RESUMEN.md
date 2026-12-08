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

## 6. Próximo paso
Fase 3: frontend editorial (Vite + React + TypeScript + Tailwind), pendiente de confirmación.