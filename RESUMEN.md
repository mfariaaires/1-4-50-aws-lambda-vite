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

## 3. Próximo paso inmediato
Ejecutar la **Fase 0 (Auditoría de solo lectura)** en Claude Code desde PowerShell en la raíz del proyecto, revisar sus hallazgos y confirmar el inicio de la Fase 1.