# ⚡ Todo List Serverless — AWS Lambda + DynamoDB + Vite

Aplicación de lista de tareas **100 % serverless** con CRUD completo:

- **Backend:** función **AWS Lambda en Python 3.12** expuesta con **API Gateway v2 (HTTP API)**.
- **Datos:** **DynamoDB** (`todo-tasks`).
- **Infraestructura:** definida con **Terraform**.
- **Frontend:** editorial en **Vite + React + TypeScript + Tailwind**, desplegable en **Vercel**.

## 📌 Qué resuelve

Muestra cómo construir y operar una API real sin servidores que mantener y pagando solo por uso:

- **Contrato HTTP estricto:** validaciones, errores JSON uniformes y CORS.
- **Lógica de negocio independiente del almacenamiento** (patrón Repository).
- **Infraestructura reproducible** con mínimo privilegio en IAM.
- **Frontend con todos los estados intermedios:** carga, guardado, error con reintento y vacío.
- **Entorno local idéntico al de AWS**, gracias a DynamoDB Local y a un emulador de API Gateway.

**Funcionalidades**

- CRUD completo y **edición inline del título** (`Enter` guarda, `Escape` cancela; también con los botones Guardar y Cancelar).
- **Filtros** Todas / Pendientes / Completadas, **búsqueda instantánea** y **contador de progreso** (total, pendientes, completadas y %).
- Skeletons de carga, controles deshabilitados mientras se guarda, banner de error con **Reintentar** y **dos estados vacíos** diferenciados.

## 🏗️ Arquitectura

```text
 FLUJO OFICIAL AWS (STORAGE_BACKEND=dynamodb, valor por defecto) — definido en terraform/
 ┌──────────────────┐  HTTPS/JSON   ┌───────────────────────┐ AWS_PROXY ┌──────────────────────┐  boto3  ┌──────────────┐
 │ Vite + React     │ ────────────► │ API Gateway v2 (HTTP) │ ────────► │ Lambda Python 3.12   │ ──────► │  DynamoDB    │
 │ (VITE_API_URL =  │     CORS      │ rutas CRUD + $default │ payload   │ arm64 · 256 MB       │         │  todo-tasks  │
 │  terraform out.) │               │ throttling 20/50 rps  │   2.0     │ handler.lambda_handler│        │ PAY_PER_REQ. │
 └──────────────────┘               └───────────────────────┘           └──────────────────────┘         └──────────────┘
                                                                         IAM: Put/Get/Update/Delete/Scan solo sobre esa tabla

 FLUJO LOCAL (mismo código, sin AWS) — docker compose
 ┌──────────────────┐  http://localhost:8000  ┌──────────────────────────────┐ evento v2 ┌───────────────┐       ┌────────────────────┐
 │ Vite dev server  │ ──────────────────────► │ scripts/local_api_server.py  │ ────────► │ lambda_handler│ ────► │ DynamoDB Local     │
 │ localhost:5173   │                         │ (emulador de API Gateway v2) │           │ (mismo código)│       │ :8001 · volumen    │
 └──────────────────┘                         └──────────────────────────────┘           └───────────────┘       │ persistente        │
                                                                                                                 └────────────────────┘

 DEMO PÚBLICA GRATUITA (STORAGE_BACKEND=mongodb) — Vercel
 ┌─────────────────────────────── Vercel (mismo dominio) ────────────────────────────────┐
 │ frontend/dist (estático)  ── /api/* ──►  api/index.py (Python 3.12, stdlib)           │   pymongo   ┌───────────────────┐
 │                                          quita "/api" y delega en handler.get_router() │ ──────────► │ MongoDB Atlas M0  │
 └───────────────────────────────────────────────────────────────────────────────────────┘             └───────────────────┘
         Mismo router, validaciones y casos de uso que la Lambda: solo cambia el adaptador de repositorio.
```

| Pieza | Tecnología |
| :-- | :-- |
| Backend | AWS Lambda Python 3.12 (`arm64`), mini-framework HTTP propio sin dependencias |
| Base de datos | DynamoDB `todo-tasks` (PK `id` String, `PAY_PER_REQUEST`); MongoDB Atlas M0 para la demo en Vercel |
| Endpoint | API Gateway v2 (HTTP API) con CORS, throttling y ruta `$default` |
| IaC | Terraform (`aws ~> 6.0`, `archive ~> 2.7`, lockfile multiplataforma) |
| Frontend | Vite 8 + React 19 + TypeScript 6.0 + Tailwind CSS 4 (Playfair Display + Lora) |
| Calidad | pytest + moto + mongomock · Vitest + Testing Library · ruff · ESLint + Prettier · CI en GitLab y GitHub |

## 🗂️ Estructura del proyecto

```text
.
├── lambda/                         # Código de la Lambda (raíz del ZIP desplegado)
│   ├── handler.py                  # Entrypoint AWS y raíz de composición (get_router / get_service)
│   ├── domain/                     # Entidad Task, validaciones, errores tipados, puerto TaskRepository
│   ├── application/                # Casos de uso: CRUD, filtro por estado, búsqueda
│   ├── infrastructure/             # Adaptadores DynamoDB y MongoDB + factory (STORAGE_BACKEND)
│   └── interfaces/                 # Router HTTP, JSON, CORS, mapeo de errores, adaptador API Gateway v2
├── api/index.py                    # Entrypoint de Vercel: quita /api y delega en el mismo router
├── scripts/
│   ├── init_dynamodb.py            # Crea todo-tasks en DynamoDB Local (idempotente)
│   └── local_api_server.py         # Emulador local de API Gateway v2 -> lambda_handler
├── terraform/                      # DynamoDB, IAM mínimo privilegio, Lambda, HTTP API, outputs
├── tests/                          # unit/ (dominio, servicio, router, arquitectura) e integration/ (moto, mongomock)
├── frontend/                       # Vite + React + TS + Tailwind
│   └── src/{types,services,hooks,components,__tests__}
├── docs/adrs/                      # Decisiones de arquitectura (001–003)
├── docs/screenshots/               # Capturas reales de escritorio y móvil
├── docker-compose.yml              # DynamoDB Local persistente + API local + herramientas Python 3.12
├── .gitlab-ci.yml · .github/workflows/ci.yml   # Pipelines espejo
└── vercel.json                     # Build de frontend/ + /api/* -> api/index.py + fallback SPA
```

**Regla de dependencias entre capas** (comprobada por `tests/unit/test_architecture.py` sobre el AST):

- `domain` no importa ninguna otra capa ni ningún driver;
- `application` solo depende de `domain`;
- `infrastructure` e `interfaces` son las capas externas.

Como `lambda` es palabra reservada de Python, su contenido se importa con paquetes de primer nivel (`domain`, `application`…), exactamente igual que dentro del ZIP.

## 🚀 Instalación y arranque local

**Requisitos:** Docker Desktop (con Docker Compose), Node.js ≥ 20.19 (probado con 24) y Git. Python **no** es necesario en el host: la API y las herramientas se ejecutan en contenedores `python:3.12-slim`.

| Servicio | URL |
| :-- | :-- |
| API local (emulador de API Gateway v2) | `http://localhost:8000` |
| Frontend (Vite) | `http://localhost:5173` |
| DynamoDB Local | `http://localhost:8001` |

**1. Clonar el repositorio**

```bash
git clone https://github.com/mfariaaires/1-4-50-aws-lambda-vite.git
cd 1-4-50-aws-lambda-vite
```

**2. Levantar DynamoDB Local y la API.** No hay que editar nada: `docker-compose.yml` ya define el entorno.

```bash
docker compose up -d
curl http://localhost:8000/health
# {"status": "ok", "storageBackend": "dynamodb", "version": "1.0.0"}
```

El servicio `api` instala `requirements.txt`, crea la tabla `todo-tasks` con `scripts/init_dynamodb.py` y arranca `scripts/local_api_server.py`. La primera vez tarda unos segundos en descargar dependencias (`docker compose logs -f api`).

**3. Arrancar el frontend** (la plantilla `frontend/.env.example` ya apunta a `http://localhost:8000`)

PowerShell:

```powershell
cd frontend
Copy-Item .env.example .env
npm ci
npm run dev
```

Bash:

```bash
cd frontend
cp .env.example .env
npm ci
npm run dev
```

Abre **http://localhost:5173**.

**4. Persistencia y parada**

```bash
docker compose restart dynamodb-local   # las tareas se conservan (volumen dynamodb-data)
docker compose down                     # para los contenedores y conserva los datos
docker compose down -v                  # borra también los volúmenes (datos incluidos)
```

> **Sin el contenedor `api`** (Python 3.12 en el host): ejecuta `docker compose up -d dynamodb-local` y, desde la raíz, copia la plantilla (`cp .env.example .env` o `Copy-Item .env.example .env`). Después: `pip install -r requirements.txt`, `python scripts/init_dynamodb.py` y `python scripts/local_api_server.py`. El servidor carga ese `.env`, que apunta a DynamoDB Local (`DYNAMODB_ENDPOINT_URL=http://localhost:8001`). **Sin `.env`, `boto3` apuntaría a AWS real.**

## 🧪 Uso

### Capturas (backend local + DynamoDB Local)

| Escritorio (1280×900) | Móvil (390×844) |
| :--: | :--: |
| ![Vista de escritorio con tareas pendientes y completadas, barra de progreso y filtros](docs/screenshots/desktop.png) | ![Vista móvil responsive](docs/screenshots/mobile.png) |

### Contrato de la API

| Método | Ruta | Éxito | Acción |
| :-- | :-- | :--: | :-- |
| `GET` | `/tasks?status=all\|pending\|completed&q=texto` | `200` | Lista (array JSON) ordenada por `createdAt` descendente |
| `POST` | `/tasks` | `201` | Crea (`title` obligatorio, `completed` opcional) |
| `GET` | `/tasks/{id}` | `200` | Obtiene una tarea |
| `PUT` | `/tasks/{id}` | `200` | Actualización parcial de `title` y/o `completed` |
| `DELETE` | `/tasks/{id}` | `200` | `{ "deleted": true, "id": "<uuid>" }` |
| `GET` | `/health` | `200` | Estado y almacenamiento activo |
| `OPTIONS` | `/*` | `204` | Preflight CORS |

| Código | `error.code` | Cuándo |
| :--: | :-- | :-- |
| 400 | `INVALID_JSON` | Cuerpo ausente, JSON malformado, que no es un objeto o **bytes UTF-8 inválidos** |
| 400 | `INVALID_ID` / `INVALID_QUERY` | `id` que no es UUID / `status` desconocido |
| 422 | `VALIDATION_ERROR` | `title` vacío, con más de 200 caracteres o que no es texto; `completed` no booleano; `PUT` sin campos |
| 404 | `NOT_FOUND` / `ROUTE_NOT_FOUND` | Tarea inexistente / ruta desconocida |
| 405 | `METHOD_NOT_ALLOWED` | Método no soportado (incluye el header `Allow`) |
| 500 | `INTERNAL_ERROR` | Fallo inesperado; nunca expone trazas ni credenciales |

Todas las respuestas, también las de error, incluyen `Content-Type: application/json; charset=utf-8` y los headers CORS (`Access-Control-Allow-Origin`, configurable con `CORS_ALLOW_ORIGIN`).

### Ejemplos reales con `curl`

Respuestas obtenidas ejecutando estos comandos contra la API local con una tabla vacía.

**Crear (201)**

```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "Revisar arquitectura serverless"}'
```

```json
{
  "id": "d76ad272-08c7-4e82-9bcf-960887191c77",
  "title": "Revisar arquitectura serverless",
  "completed": false,
  "createdAt": "2026-12-08T22:22:38.664Z",
  "updatedAt": "2026-12-08T22:22:38.664Z"
}
```

**Listar (200, array JSON plano)**

```bash
curl http://localhost:8000/tasks
```

```json
[
  {
    "id": "744bea55-0a2d-4cdb-aa6a-6d842c6d6997",
    "title": "Configurar el despliegue en Vercel",
    "completed": true,
    "createdAt": "2026-12-08T22:22:40.420Z",
    "updatedAt": "2026-12-08T22:22:40.420Z"
  },
  {
    "id": "d76ad272-08c7-4e82-9bcf-960887191c77",
    "title": "Revisar arquitectura serverless",
    "completed": false,
    "createdAt": "2026-12-08T22:22:38.664Z",
    "updatedAt": "2026-12-08T22:22:38.664Z"
  }
]
```

Con filtros: `curl "http://localhost:8000/tasks?status=pending&q=arquitectura"`.

**Actualizar (200)**

```bash
curl -X PUT http://localhost:8000/tasks/d76ad272-08c7-4e82-9bcf-960887191c77 \
  -H "Content-Type: application/json" \
  -d '{"completed": true}'
```

```json
{
  "id": "d76ad272-08c7-4e82-9bcf-960887191c77",
  "title": "Revisar arquitectura serverless",
  "completed": true,
  "createdAt": "2026-12-08T22:22:38.664Z",
  "updatedAt": "2026-12-08T22:22:40.806Z"
}
```

**Error de validación (422)**

```bash
curl -X POST http://localhost:8000/tasks \
  -H "Content-Type: application/json" \
  -d '{"title": "   "}'
```

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "El título es obligatorio y no puede estar vacío.",
    "details": {
      "field": "title",
      "reason": "empty"
    }
  }
}
```

**Eliminar (200)**

```bash
curl -X DELETE http://localhost:8000/tasks/d76ad272-08c7-4e82-9bcf-960887191c77
```

```json
{
  "deleted": true,
  "id": "d76ad272-08c7-4e82-9bcf-960887191c77"
}
```

> En PowerShell, usa `curl.exe` en lugar de `curl` (que es un alias de `Invoke-WebRequest`) y escapa las comillas del JSON, o ejecuta los ejemplos desde Git Bash o WSL.

## ✅ Verificación

**Backend** (Python 3.12 en contenedor; ejecuta `ruff check .`, `ruff format --check .` y `pytest --cov`):

```bash
docker compose --profile tools run --rm dev
```

Umbrales de cobertura (los mismos que en CI):

```bash
docker compose --profile tools run --rm dev sh -c "pip install -q -r requirements-dev.txt && pytest -q --cov && coverage report --fail-under=70 && coverage report --include='lambda/domain/*,lambda/application/*' --fail-under=80"
```

**Frontend** (desde `frontend/`):

```bash
npx prettier --check .
npm run lint
npx tsc --noEmit
npm test          # vitest run --coverage
npm run build
```

**Terraform** (imagen oficial, sin credenciales de AWS):

PowerShell:

```powershell
docker run --rm -v "${PWD}/terraform:/workspace" -w /workspace hashicorp/terraform:1.7.5 fmt -check -recursive
docker run --rm -v "${PWD}/terraform:/workspace" -w /workspace hashicorp/terraform:1.7.5 init -backend=false
docker run --rm -v "${PWD}/terraform:/workspace" -w /workspace hashicorp/terraform:1.7.5 validate
```

Bash:

```bash
docker run --rm -v "$(pwd)/terraform:/workspace" -w /workspace hashicorp/terraform:1.7.5 fmt -check -recursive
docker run --rm -v "$(pwd)/terraform:/workspace" -w /workspace hashicorp/terraform:1.7.5 init -backend=false
docker run --rm -v "$(pwd)/terraform:/workspace" -w /workspace hashicorp/terraform:1.7.5 validate
```

### Resultados reales

| Suite | Tests | Cobertura |
| :-- | :--: | :-- |
| Backend (pytest, Python 3.12.16) | **144 passed** | **99,11 % global** (489 sentencias, 3 sin cubrir; 74 ramas, 2 parciales) · **100,00 % dominio + aplicación** |
| Frontend (Vitest) | **35 passed** (22 cliente API + 13 UI) | **97,68 % líneas** · 96,08 % sentencias · 88,88 % ramas · 97,59 % funciones |
| Linters | — | `ruff check` y `ruff format --check` OK · ESLint (`strictTypeChecked`, 0 avisos) · Prettier OK · `tsc --noEmit` OK |
| Terraform | — | `fmt -check` OK · `init -backend=false` OK · `validate` → `Success! The configuration is valid.` |

Los pipelines `.gitlab-ci.yml` y `.github/workflows/ci.yml` ejecutan los mismos 4 jobs: lint de Python, tests de Python con umbrales de cobertura, frontend completo y Terraform.

## 🧭 Decisiones técnicas

1. **API Gateway v2 (HTTP API) en lugar de Function URL** ([ADR 001](docs/adrs/001-api-gateway-v2-vs-function-url.md)). El enunciado documenta el `403` de la Function URL pública. HTTP API añade throttling, CORS gestionado y una ruta **`$default`** que envía rutas y métodos desconocidos a la Lambda, de modo que los 404/405 usan el mismo sobre JSON que en local.
   *Trade-off:* 1 $ por millón de peticiones frente a 0 $ de la Function URL, y CORS definido en dos sitios (API Gateway en AWS, el router fuera de AWS), unificado con una única variable de origen.
2. **Patrón Repository con adaptador MongoDB** ([ADR 002](docs/adrs/002-repository-pattern-dynamodb-mongodb.md)). **El acceso y la facturación de AWS están restringidos geográficamente desde Venezuela**, lo que impide operar una cuenta activa para ejecutar `terraform apply`. El flujo oficial sigue siendo 100 % AWS: `STORAGE_BACKEND=dynamodb` por defecto, Lambda Python 3.12 y `terraform/` completo y validado, probado con DynamoDB Local persistente y `moto`. **MongoDB Atlas M0** se añade solo como adaptador intercambiable para publicar una demo real y persistente en Vercel, sin duplicar lógica y sin almacenamiento efímero.
   *Trade-off:* el puerto común expone `list_all()`, así que DynamoDB hace un `Scan` y el filtro se aplica en la aplicación (adecuado para una lista personal, no para multiusuario).
3. **Sin framework web en la Lambda** ([ADR 003](docs/adrs/003-dynamodb-pay-per-request-cost-analysis.md)). Medido en Python 3.12: ZIP de **13 KB** frente a ~5 MB de FastAPI + Mangum (~400×) y **~400 ms menos de INIT** por arranque en frío (1,40×).
   *Trade-off:* el router se mantiene a mano (~140 sentencias, 100 % cubiertas). Además `boto3` sigue suponiendo el 71 % del INIT.
4. **DynamoDB `PAY_PER_REQUEST`** (ADR 003). Coste total estimado de la pila (DynamoDB + Lambda arm64 + HTTP API, sin capa gratuita): **0,28 $/mes con 100 k peticiones, 2,84 $ con 1 M y 28,44 $ con 10 M**. Bajo demanda es entre ~3 y ~6 veces más barato que aprovisionar para el pico y cuesta 0 en reposo.
   *Trade-off:* con tráfico sostenido y autoescalado ideal, el aprovisionado ahorra hasta un 42 % (equilibrio en el **28,9 % de utilización**). El factor de coste dominante es el `Scan`, que crece con la tabla.
5. **Filtro y búsqueda en el cliente.** El frontend carga la lista una vez y filtra en memoria, así que la búsqueda es instantánea y el contador de progreso siempre refleja el total real. La API mantiene `status` y `q` para otros clientes.
   *Trade-off:* no escala a miles de tareas por usuario sin paginación.
6. **Lambda `arm64` con 256 MB.** La duración cuesta un 20 % menos que en x86 y el código es Python puro. Más CPU acorta un INIT dominado por `boto3`.

## 🔍 Revisión crítica: ajustes durante el desarrollo asistido

Hallazgos reales detectados al verificar cada fase y cómo se resolvieron:

| Hallazgo | Ajuste |
| :-- | :-- |
| Finales de línea CRLF en Windows frente a LF en contenedores y CI | `.gitattributes` (`* text=auto eol=lf`) y `line-ending = "lf"` en ruff y Prettier |
| `lambda` es palabra reservada (`import lambda.handler` no compila) | Imports de primer nivel iguales al ZIP; `pythonpath` en pytest y `sys.path` en los puntos de entrada |
| `UpdateItem` hace *upsert* por defecto y `Scan` devuelve como máximo 1 MB por página | `ConditionExpression` `attribute_exists`/`attribute_not_exists`, `ReturnValues=ALL_OLD` para el 404 y `Scan` paginado con `LastEvaluatedKey` |
| API Gateway responde a lo desconocido con su propio `{"message":"Not Found"}` | Ruta `$default` hacia la Lambda: 404/405 con el sobre JSON del proyecto |
| Nombre accesible de los filtros leído como `Todas3` (detectado por Testing Library) | Espacio real entre la etiqueta y el contador en `TaskFilters` |
| Test intermitente (~3 de cada 8): tres tareas creadas en el mismo milisegundo y desempate por UUID aleatorio | El test de integración compara sin depender del orden; la ordenación se prueba con un reloj fijo (20/20 ejecuciones en verde) |
| Canarios de fuga con forma de URI con credenciales en los tests | Marcador neutro `LEAK-CANARY-7F3A` para no disparar escáneres de secretos |
| `typescript-eslint` no soporta TypeScript 7; jsdom ≥ 30 exige Node 24.15 | TypeScript **6.0.3** y jsdom **29.1.1** fijados |
| Job `python-lint` instalaba todo `requirements-dev.txt` | Instala solo `ruff==0.17.6` (versión sincronizada en los tres archivos) |
| Bytes UTF-8 inválidos se guardaban con `�` (`errors="replace"`) y respuesta `201` | Decodificación estricta en el router: `400 INVALID_JSON` sin persistir nada (8 tests nuevos) |
| `LOG_LEVEL` se leía en el código pero no estaba documentada | Añadida a `.env.example` |
| Con `--window-size`, Chrome headless en Windows maqueta a un mínimo de 504 px (falso fallo responsive en la captura móvil) | Capturas con emulación real de dispositivo por DevTools Protocol |

## ☁️ Despliegue

### AWS con Terraform (flujo oficial)

> No se ha ejecutado `terraform apply` porque no hay cuenta activa de AWS (restricción geográfica, ver [ADR 002](docs/adrs/002-repository-pattern-dynamodb-mongodb.md)). La configuración está validada con `terraform validate` en CI.

Con credenciales configuradas fuera del repositorio (`aws configure`, `AWS_PROFILE` o SSO):

```bash
cd terraform
cp terraform.tfvars.example terraform.tfvars   # ajusta cors_allow_origin al dominio del frontend
terraform init
terraform plan
terraform apply                                # DynamoDB + IAM + Lambda + HTTP API
terraform output -raw api_url                  # URL pública de la API
```

Para el frontend apuntando a AWS, define `VITE_API_URL=<api_url>` en `frontend/.env` (o en las variables del hosting) y ejecuta `npm run build`. Para borrar todo: `terraform destroy`.

### Demo pública en Vercel (frontend + `api/index.py` + MongoDB Atlas)

1. **MongoDB Atlas:** crea un clúster **M0 (Free)** y un usuario de base de datos. En *Network Access* permite `0.0.0.0/0`, porque las funciones de Vercel no tienen IP fija; es una concesión de seguridad asumida y la protegen el usuario y la contraseña dedicados. Copia la cadena `mongodb+srv://...`.
2. **Vercel → Add New Project → importar** el repositorio de GitHub `mfariaaires/1-4-50-aws-lambda-vite`, con la raíz del repositorio como *Root Directory*. `vercel.json` ya define la instalación y el build de `frontend/`, la salida en `frontend/dist`, la función `api/index.py` (con `lambda/**` incluido) y los rewrites `/api/*` y fallback SPA.
3. **Variables de entorno** (Production):

   | Variable | Valor |
   | :-- | :-- |
   | `STORAGE_BACKEND` | `mongodb` |
   | `MONGODB_URI` | cadena `mongodb+srv://` de Atlas (secreto: solo en Vercel) |
   | `MONGODB_DB_NAME` | `todo` |
   | `CORS_ALLOW_ORIGIN` | `https://<tu-proyecto>.vercel.app` |
   | `VITE_API_URL` | *no definir*: el build de producción usa `/api` en el mismo dominio |

4. **Deploy** y comprobación: `https://<tu-proyecto>.vercel.app/api/health` debe responder `{"status": "ok", "storageBackend": "mongodb", ...}`.

**URL pública:** _pendiente de publicar en la Fase 6_ <!-- VERCEL_PUBLIC_URL -->

## 📚 Documentación adicional

- [ADR 001 — API Gateway v2 frente a Function URL](docs/adrs/001-api-gateway-v2-vs-function-url.md)
- [ADR 002 — Patrón Repository con DynamoDB y MongoDB](docs/adrs/002-repository-pattern-dynamodb-mongodb.md)
- [ADR 003 — Análisis de coste `PAY_PER_REQUEST` y arranque en frío](docs/adrs/003-dynamodb-pay-per-request-cost-analysis.md)
- [`REQUERIMIENTO.md`](REQUERIMIENTO.md) — enunciado original del proyecto

<!-- BEGIN cc:que-se-valora -->
¡Hola! Soy tu tutor y estoy aquí para ayudarte a entender qué busco cuando corrijo tu proyecto "Aws Lambda Vite". No te preocupes, no es tan complicado como parece. Aquí te dejo una sección para tu README que te lo explica de forma sencilla:

---

## 📋 Qué se valora

Cuando revise tu proyecto, me fijaré principalmente en que **funcione y cumpla con todo lo que se pide en el enunciado**, esto es, con diferencia, lo que más pesa en la evaluación. También le doy un peso importante a la **calidad de tu código y cómo has estructurado el proyecto**, para ver que está bien organizado y es fácil de entender. El **video demo** también es importante, ya que me permite ver tu proyecto en acción y cómo lo presentas. Finalmente, aunque con un peso menor, valoro que **documentes tus decisiones y expliques por qué hiciste las cosas de cierta manera**.

Recuerda que el detalle de lo que se pide está en el enunciado del proyecto, y la evaluación no penalizará nada que no se haya solicitado explícitamente allí.
<!-- END cc:que-se-valora -->

---

**Firma de la desarrolladora:** *Ing. Marlene Faria Aires*
*Máster en Ingeniería de Software en la era de la IA - 2026*
