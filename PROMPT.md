# PROMPT.md — Plan de Ejecución por Fases

Sigue este plan de desarrollo secuencial respetando `README.md` y `CLAUDE.md`.

**Regla de oro:** Al completar cada fase, ejecuta las verificaciones indicadas, presenta un reporte conciso de lo hecho y **espera mi confirmación explícita antes de comenzar la siguiente fase**.

---

## Fase 0 — Auditoría de Solo Lectura (Sin modificar archivos)
- Leer `README.md`, `CLAUDE.md`, `PROMPT.md` e inspeccionar el estado actual del repositorio (`git status`, archivos existentes).
- Reportar:
  1. Inconsistencias, contradicciones o requisitos faltantes entre los documentos.
  2. Puntos ambiguos en reglas de negocio, rutas o modelo de datos que convenga aclarar.
  3. Valoración del plan por fases y recomendaciones técnicas o arquitectónicas.
- **No crear ni modificar ningún archivo en esta fase.**

---

## Fase 1 — Base del Proyecto, Entorno Local y Arquitectura Backend (Capas + DynamoDB)
- Crear `.gitignore`, `.env.example`, `pyproject.toml`, `requirements.txt`, `requirements-dev.txt` y `docker-compose.yml` (DynamoDB Local con volumen persistente).
- Implementar la arquitectura en capas dentro de `lambda/`:
  - `domain/` (`models.py`, `exceptions.py`, `repository.py`).
  - `application/` (`task_service.py`).
  - `infrastructure/` (`dynamodb_repository.py`, `mongodb_repository.py`, `factory.py`).
  - `interfaces/` (`http_router.py` con soporte completo de API Gateway v2 y CORS).
  - `handler.py` (`lambda_handler`).
- Implementar `scripts/init_dynamodb.py` y `scripts/local_api_server.py`.
- **Verificación de cierre de fase:**
  - Levantar `docker compose up -d`, inicializar tabla `todo-tasks`, arrancar el servidor local y probar CRUD completo + validaciones (`400`/`422`/`404`) + persistencia tras reiniciar el contenedor de DynamoDB Local.
  - Ejecutar `ruff check` y `ruff format --check` en verde.

---

## Fase 2 — Infraestructura como Código (`terraform/`) y Adaptador Vercel (`api/`)
- Crear todos los archivos de `terraform/` (`versions.tf`, `providers.tf`, `variables.tf`, `dynamodb.tf`, `iam.tf`, `lambda.tf`, `apigateway.tf`, `outputs.tf`, `terraform.tfvars.example`).
- Implementar `api/index.py` y `vercel.json` reutilizando el router y la capa de dominio de `lambda/` con soporte para `STORAGE_BACKEND=mongodb`.
- **Verificación de cierre de fase:**
  - Validar `terraform fmt -check`, `terraform init -backend=false` y `terraform validate` en verde (vía `wsl bash -lc "terraform ..."` o contenedor oficial de Terraform).
  - Verificar que `api/index.py` importa y ejecuta correctamente las rutas CRUD sin duplicar lógica de negocio.

---

## Fase 3 — Frontend Editorial (Vite + React + TypeScript + Tailwind)
- Inicializar `frontend/` con Vite + React + TypeScript + Tailwind CSS, fuentes **Playfair Display** y **Lora**, `eslint.config.js`, `.prettierrc`, y lockfile `package-lock.json` commiteado.
- Implementar `taskApi.ts`, `useTasks.ts` y todos los componentes (`Header`, `TaskStats`, `TaskForm`, `TaskFilters`, `TaskItem` con edición inline, `TaskList` con skeleton/error+reintento/empty states, `ErrorBanner`).
- Conectar con el backend local (`VITE_API_URL=http://localhost:8000`) sin URLs hardcodeadas.
- **Verificación de cierre de fase:**
  - Ejecutar `npm run lint`, `npx tsc --noEmit` y `npm run build` en verde.
  - Verificar integración end-to-end contra el backend local + DynamoDB Local.

---

## Fase 4 — Suite de Tests, Cobertura y Pipelines de CI
- Implementar tests backend en `tests/unit/` y `tests/integration/` (`pytest`, `pytest-cov`, `moto`) alcanzando **>80 % en dominio/aplicación** y **>70 % global**.
- Implementar tests frontend en `frontend/src/__tests__/` (`vitest` + Testing Library) cubriendo cliente API y estados de UI (carga, error con reintento, vacío, CRUD y filtros).
- Crear `.gitlab-ci.yml` y `.github/workflows/ci.yml` con jobs de linting, tests, cobertura, build y validación Terraform.
- **Verificación de cierre de fase:**
  - Ejecutar `pytest --cov` y `npm test` (con cobertura) mostrando todos los tests en verde y el porcentaje exacto de cobertura.

---

## Fase 5 — Documentación Final, ADRs y Preparación de Despliegue
- Redactar los 3 ADRs en `docs/adrs/` (incluyendo análisis cuantitativo de costes/latencia).
- Redactar el `README.md` final en español con diagrama ASCII, guía local y AWS, ejemplos reales `curl`, comandos de verificación, métricas reales de cobertura y guía de despliegue en Vercel (dejando listo el espacio para la URL pública tras el deploy).
- Auditar que no existan secretos en el repositorio ni en el historial Git.
- **Verificación de cierre de fase:**
  - Checklist completo de comandos del `README.md`, `git status` limpio y propuesta de commits listos para push a GitLab (`origin`) y GitHub (`github`).

---

## Fase 6 — Despliegue Público en Vercel y Cierre
- Guiar la configuración de variables de entorno en Vercel (`STORAGE_BACKEND=mongodb`, `MONGODB_URI`, `MONGODB_DB_NAME`, `CORS_ALLOW_ORIGIN`) y el despliegue desde GitHub.
- Actualizar el `README.md` con la URL pública verificada de Vercel y comprobar que el pipeline de CI queda en verde tras el push final.