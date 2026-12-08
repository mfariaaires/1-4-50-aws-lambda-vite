# CLAUDE.md — Especificación Técnica: Todo List Serverless (AWS Lambda + DynamoDB + Vite + Vercel)

## 1. Rol y Reglas de Operación

Actúas como Ingeniero de Software Senior Full-Stack y Cloud. Debes implementar el proyecto siguiendo estrictamente `README.md`, esta especificación (`CLAUDE.md`) y el plan por fases de `PROMPT.md`.

### Reglas estrictas de trabajo
- **Ejecución por fases con confirmación obligatoria:** Ejecuta una fase a la vez. Al finalizar cada fase, presenta un resumen técnico breve, muestra los resultados de verificación ejecutados y **detente a esperar confirmación explícita del usuario** antes de iniciar la siguiente fase.
- **Idioma:** Documentación, comentarios relevantes y textos de interfaz de usuario en **español**. Nombres de archivos, código, variables, endpoints y commits en **inglés técnico claro**.
- **Entorno de desarrollo:** Windows PowerShell nativo con Python, Node.js/npm y Docker Desktop activos. Para validar Terraform desde Windows, usa `wsl bash -lc "terraform ..."` o el contenedor `docker run --rm -v "${PWD}/terraform:/workspace" -w /workspace hashicorp/terraform:1.7.5 <comando>`.
- **Compatibilidad Python:** El código del backend debe ser **100 % compatible con Python 3.12** (runtime objetivo de AWS Lambda y Vercel), evitando sintaxis exclusiva de versiones superiores y minimizando dependencias externas con compilación nativa.
- **Sin credenciales ni secretos en el repositorio:** Jamás commitear `.env`, claves AWS, URIs de MongoDB con contraseña ni tokens. Todo secreto se inyecta por variables de entorno y se documenta en `.env.example`.
- **Commits atómicos y limpios:** Commits descriptivos por fase o cambio lógico, sin archivos temporales ni artefactos de build.

---

## 2. Arquitectura y Patrón de Diseño

El sistema implementa una aplicación Todo List 100 % serverless con separación estricta entre capas (Arquitectura Limpia / Puertos y Adaptadores):

- **Flujo oficial AWS y Local (`STORAGE_BACKEND=dynamodb`, valor por defecto):**
  - Backend en `lambda/handler.py` (Python 3.12) como mini-framework HTTP que recibe eventos de **API Gateway v2 (HTTP API)** y opera sobre la tabla **DynamoDB `todo-tasks`** (`PK: id` String, `PAY_PER_REQUEST`) mediante `boto3`.
  - Si `DYNAMODB_ENDPOINT_URL` está definida, `boto3` apunta a **DynamoDB Local** (`amazon/dynamodb-local` en Docker con volumen persistente). Si está vacía, apunta a AWS DynamoDB nativo.
  - En local, un servidor ligero (`scripts/local_api_server.py`) traduce peticiones HTTP reales a eventos de API Gateway v2 e invoca directamente `lambda_handler(event, context)`.
  - Toda la infraestructura AWS se define en `terraform/` (DynamoDB, Lambda, API Gateway v2 con CORS, outputs y rol IAM de mínimo privilegio).
- **Flujo público gratuito en Vercel (`STORAGE_BACKEND=mongodb`):**
  - El frontend Vite se compila y despliega en Vercel.
  - Un único entrypoint serverless en `api/index.py` (Python nativo en Vercel) adapta la petición HTTP y delega en la **misma capa de enrutamiento, validaciones y casos de uso** de `lambda/`, cambiando únicamente el adaptador de repositorio hacia **MongoDB Atlas (Free M0)** mediante `pymongo`.

### Estructura de carpetas obligatoria

```text
1.4.50-aws-lambda-vite/
├── .github/
│   └── workflows/
│       └── ci.yml                  # Pipeline espejo para GitHub
├── .gitlab-ci.yml                  # Pipeline oficial de CI (linters, tests, cobertura, build, terraform)
├── .env.example                    # Variables de entorno documentadas sin valores reales
├── .gitignore
├── CLAUDE.md
├── PROMPT.md
├── RESUMEN.md
├── README.md                       # Documentación final completa del proyecto
├── docker-compose.yml              # DynamoDB Local con volumen persistente + init de tabla
├── pyproject.toml                  # Configuración de pytest, coverage y ruff
├── requirements.txt                # Dependencias de producción con versiones fijadas (==)
├── requirements-dev.txt            # Dependencias de testing y linting con versiones fijadas (==)
├── vercel.json                     # Build de frontend/ + rewrite de /api/* a api/index.py
├── api/
│   └── index.py                    # Adaptador Vercel Python que delega al router de lambda/
├── lambda/
│   ├── handler.py                  # Entrypoint oficial AWS Lambda (lambda_handler)
│   ├── domain/
│   │   ├── __init__.py
│   │   ├── models.py               # Entidad Task y validaciones de dominio
│   │   ├── exceptions.py           # Excepciones tipadas (ValidationError, NotFoundError, StorageError)
│   │   └── repository.py           # Puerto/Interfaz abstracta TaskRepository
│   ├── application/
│   │   ├── __init__.py
│   │   └── task_service.py         # Casos de uso CRUD, filtros y búsqueda
│   ├── infrastructure/
│   │   ├── __init__.py
│   │   ├── dynamodb_repository.py  # Adaptador boto3 para AWS DynamoDB / DynamoDB Local
│   │   ├── mongodb_repository.py   # Adaptador pymongo para MongoDB Atlas (Vercel)
│   │   └── factory.py              # Selección de repositorio vía STORAGE_BACKEND
│   └── interfaces/
│       ├── __init__.py
│       └── http_router.py          # Mini-framework de enrutamiento HTTP + serialización JSON + CORS
├── scripts/
│   ├── init_dynamodb.py            # Crea la tabla todo-tasks en DynamoDB Local si no existe
│   └── local_api_server.py         # Emulador local de API Gateway v2 -> lambda_handler
├── terraform/
│   ├── versions.tf
│   ├── providers.tf
│   ├── variables.tf
│   ├── dynamodb.tf                 # Tabla todo-tasks (PK: id String, PAY_PER_REQUEST)
│   ├── iam.tf                      # Rol IAM de mínimo privilegio sobre ARN de todo-tasks
│   ├── lambda.tf                   # Empaquetado zip + función Lambda Python 3.12
│   ├── apigateway.tf               # API Gateway v2 (HTTP API) con CORS y rutas CRUD
│   ├── outputs.tf                  # api_url, lambda_function_name, dynamodb_table_name
│   └── terraform.tfvars.example    # Plantilla de variables sin credenciales
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   ├── test_models.py
│   │   ├── test_task_service.py
│   │   └── test_http_router.py
│   └── integration/
│       ├── test_dynamodb_repository.py
│       └── test_lambda_handler.py
├── docs/
│   └── adrs/
│       ├── 001-api-gateway-v2-vs-function-url.md
│       ├── 002-repository-pattern-dynamodb-mongodb.md
│       └── 003-dynamodb-pay-per-request-cost-analysis.md
└── frontend/
    ├── package.json
    ├── package-lock.json           # Lockfile obligatorio commiteado
    ├── eslint.config.js            # Configuración de ESLint versionada
    ├── .prettierrc                 # Configuración de Prettier versionada
    ├── tsconfig.json
    ├── vite.config.ts
    ├── vitest.config.ts
    ├── index.html                  # Fuentes editoriales Playfair Display y Lora
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── index.css
        ├── types/
        │   └── task.ts
        ├── services/
        │   └── taskApi.ts          # Cliente HTTP usando VITE_API_URL (sin URLs hardcodeadas)
        ├── hooks/
        │   └── useTasks.ts         # Estado, carga, errores, reintentos, filtros y búsqueda
        ├── components/
        │   ├── Header.tsx
        │   ├── TaskStats.tsx       # Contador de progreso (total, pendientes, completadas, %)
        │   ├── TaskForm.tsx        # Creación con validación de entrada
        │   ├── TaskFilters.tsx     # Filtro (Todas/Pendientes/Completadas) + búsqueda instantánea
        │   ├── TaskItem.tsx        # Toggle completada, edición inline de título, eliminar
        │   ├── TaskList.tsx        # Estados de carga (skeleton), error con reintento y estado vacío
        │   └── ErrorBanner.tsx
        └── __tests__/
            ├── taskApi.test.ts
            └── App.test.tsx
```

---

## 3. Modelo de Datos y Contrato de la API

### Modelo `Task`
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "title": "Revisar arquitectura serverless",
  "completed": false,
  "createdAt": "2026-12-08T17:00:00Z",
  "updatedAt": "2026-12-08T17:00:00Z"
}
```

### Endpoints obligatorios
| Método | Ruta | Código éxito | Acción |
| :--- | :--- | :---: | :--- |
| `GET` | `/tasks` | `200` | Listar tareas ordenadas por `createdAt` descendente. Soporta query params opcionales `status` (`all` \| `pending` \| `completed`) y `q` (búsqueda por título, case-insensitive). |
| `POST` | `/tasks` | `201` | Crear tarea con `title` obligatorio (`completed` opcional, por defecto `false`). |
| `GET` | `/tasks/{id}` | `200` | Obtener una tarea por su UUID. |
| `PUT` | `/tasks/{id}` | `200` | Actualizar `title` y/o `completed` (al menos uno presente) actualizando `updatedAt`. |
| `DELETE` | `/tasks/{id}` | `200` | Eliminar tarea y devolver `{ "deleted": true, "id": "<uuid>" }`. |
| `GET` | `/health` | `200` | Estado del servicio y backend de almacenamiento activo. |
| `OPTIONS` | `/*` | `204` | Respuesta preflight CORS. |

### Validaciones y manejo de errores consistente
- Toda respuesta de error devuelve JSON con estructura fija:
  ```json
  {
    "error": {
      "code": "VALIDATION_ERROR",
      "message": "Descripción clara del problema",
      "details": {}
    }
  }
  ```
- Reglas de validación:
  - `title`: cadena obligatoria (tras `strip()`), longitud entre **1 y 200 caracteres**; si falla -> `400` o `422` (`VALIDATION_ERROR`).
  - `completed`: booleano estricto (`isinstance(val, bool)`); si falla -> `422`.
  - `id` en ruta: formato UUID válido; si falla -> `400`.
  - Cuerpo JSON malformado o no objeto -> `400` (`INVALID_JSON`).
  - Recurso inexistente -> `404` (`NOT_FOUND`).
  - Ruta o método no soportado -> `404` / `405`.
  - Fallo inesperado de almacenamiento -> `500` controlado (`INTERNAL_ERROR`) sin exponer stacktraces ni credenciales.
- Headers CORS en todas las respuestas (incluidos errores): `Access-Control-Allow-Origin` (configurable vía `CORS_ALLOW_ORIGIN`, por defecto `*`), `Access-Control-Allow-Methods`, `Access-Control-Allow-Headers` y `Content-Type: application/json`.

---

## 4. Requisitos del Frontend (Vite + React + TypeScript + Tailwind)

- **Diseño editorial:** Tipografía **Playfair Display** para títulos/encabezados y **Lora** para cuerpo de texto (cargadas desde Google Fonts en `index.html`), paleta sobria estilo papel/tinta (fondo marfil cálido, texto carbón, acentos sobrios), diseño responsive y limpio.
- **Configuración API:** Usa `import.meta.env.VITE_API_URL`. En desarrollo local apunta a `http://localhost:8000`; en Vercel, al mismo dominio (`/api`) si no se especifica una URL externa de API Gateway. Cero URLs hardcodeadas en el código fuente.
- **Funcionalidades completas + mejoras de dominio:**
  - CRUD completo: crear, listar, marcar/desmarcar completada, **edición inline del título** (con guardar/cancelar y teclas `Enter`/`Escape`), eliminar.
  - **Filtros por estado:** Todas, Pendientes, Completadas.
  - **Búsqueda instantánea por título.**
  - **Barra/contador de progreso** con tareas completadas sobre el total y porcentaje.
- **Estados intermedios explícitos en la UI:**
  - **Carga inicial:** Skeletons animados.
  - **Operaciones en curso:** Indicadores visuales de envío/guardado (botones deshabilitados durante mutaciones).
  - **Error de red o API:** Banner/estado de error claro con botón **Reintentar**.
  - **Estado vacío:** Mensaje contextual distinto cuando no hay tareas creadas vs. cuando el filtro o búsqueda no devuelve resultados.

---

## 5. Infraestructura Terraform (`terraform/`)

- Definir exclusivamente recursos de AWS con buenas prácticas:
  - `dynamodb.tf`: tabla `todo-tasks`, `billing_mode = "PAY_PER_REQUEST"`, `hash_key = "id"` (`S`).
  - `iam.tf`: rol de ejecución de Lambda con `AWSLambdaBasicExecutionRole` y política inline de **mínimo privilegio** limitada a `dynamodb:PutItem`, `dynamodb:GetItem`, `dynamodb:UpdateItem`, `dynamodb:DeleteItem` y `dynamodb:Scan` **únicamente sobre el ARN de `aws_dynamodb_table.todo_tasks`**.
  - `lambda.tf`: empaquetado de `../lambda` con `archive_file`, runtime `python3.12`, handler `handler.lambda_handler`, variables `TABLE_NAME`, `STORAGE_BACKEND = "dynamodb"`, `CORS_ALLOW_ORIGIN`.
  - `apigateway.tf`: `aws_apigatewayv2_api` (protocolo `HTTP`) con bloque `cors_configuration`, integración `AWS_PROXY` (`payload_format_version = "2.0"`), rutas CRUD y permiso `aws_lambda_permission`.
  - `outputs.tf`: `api_url`, `dynamodb_table_name`, `lambda_function_name`.
- Debe pasar `terraform fmt -check` y `terraform validate` (usando `terraform init -backend=false`).

---

## 6. Testing, Linters y CI

- **Backend (Python):**
  - Tests unitarios y de integración con `pytest`, `pytest-cov` y `moto` (para probar `DynamoDBTaskRepository` y `lambda_handler` contra DynamoDB emulado en memoria sin AWS real).
  - Cobertura mínima exigida: **>80 % en dominio/aplicación** y **>70 % global**, reportada en el `README.md`.
  - Linter y formateador: `ruff check` y `ruff format --check` configurados en `pyproject.toml`.
- **Frontend (TypeScript/React):**
  - Tests con `vitest`, `@testing-library/react` y `@testing-library/user-event` cubriendo cliente API y flujos principales de UI (incluyendo estados de carga, error y vacío).
  - Linter y formateador: `eslint` + `prettier` versionados; verificación de tipos con `tsc --noEmit` y build con `npm run build`.
- **CI (`.gitlab-ci.yml` y `.github/workflows/ci.yml`):**
  - Jobs: linting Python (`ruff`), tests Python + cobertura (`pytest --cov`), linting/typecheck/tests/build de frontend (`npm ci`, `eslint`, `vitest`, `build`), y validación de Terraform (`terraform fmt -check` y `terraform validate`).

---

## 7. Documentación Final (`README.md` y `docs/adrs/`)

- El `README.md` final debe estar en español, sin citas artificiales ni referencias a criterios de evaluación, e incluir:
  1. Descripción del proyecto y problema que resuelve.
  2. Diagrama de arquitectura ASCII claro (flujo AWS/Local y flujo de despliegue público en Vercel).
  3. Estructura del proyecto y responsabilidades de cada capa.
  4. Guía completa de instalación y arranque local con un flujo reproducible paso a paso (Docker DynamoDB Local + API local + Frontend Vite).
  5. Ejemplos reales de uso con `curl` (petición y respuesta JSON de creación, listado, actualización, error de validación y borrado).
  6. Comandos de verificación (tests, cobertura con resultado real, linters, validación de Terraform).
  7. Sección de decisiones técnicas y enlaces a los 3 ADRs en `docs/adrs/` (incluyendo análisis cuantitativo de costes de DynamoDB `PAY_PER_REQUEST` vs. aprovisionado y peso/arranque en frío de la Lambda sin frameworks pesados).
  8. Sección de despliegue (AWS con Terraform y despliegue público en Vercel con URL real).
  9. Breve nota de revisión técnica de los ajustes realizados durante el desarrollo asistido.