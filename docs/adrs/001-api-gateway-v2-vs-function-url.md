# ADR 001 — Exponer la Lambda con API Gateway v2 (HTTP API) en lugar de Function URL

- **Estado:** Aceptada
- **Fecha:** 2026-12-08
- **Archivos afectados:** `terraform/apigateway.tf`, `terraform/lambda.tf`, `lambda/interfaces/http_router.py`

## Contexto

El frontend (Vite, desplegado en Vercel) necesita un endpoint HTTPS público para consumir la API CRUD que ejecuta la función Lambda `todo-serverless-api` (Python 3.12). Los requisitos son:

1. **CORS** para un origen distinto (el dominio de Vercel o `localhost:5173` en desarrollo).
2. **Errores uniformes**: todas las respuestas de error deben usar el sobre `{ "error": { "code", "message", "details" } }`, incluidas las rutas y los métodos no soportados (404/405).
3. **Pago por uso** sin coste fijo mensual y sin servidores que mantener.
4. **Control básico de abuso**, porque el endpoint es público y sin autenticación.

El enunciado del proyecto documenta que la primera aproximación, una **Lambda Function URL** pública, devolvía `403 Forbidden` por las restricciones de acceso público que AWS ha ido endureciendo en Lambda, y que la migración a API Gateway v2 resolvió el problema. En este proyecto no hay una cuenta de AWS activa (el acceso y la facturación de AWS están restringidos geográficamente desde Venezuela; ver [ADR 002](002-repository-pattern-dynamodb-mongodb.md)), así que ese `403` no se ha reproducido: se trata como una **restricción documentada**, no como una medición propia.

## Decisión

Se expone la Lambda con **Amazon API Gateway v2 (HTTP API)**, definida en `terraform/apigateway.tf`:

| Elemento | Configuración | Motivo |
| :-- | :-- | :-- |
| API | `aws_apigatewayv2_api`, `protocol_type = "HTTP"` | Tipo de API Gateway más barato y de menor latencia. |
| Integración | `AWS_PROXY`, `payload_format_version = "2.0"` | El evento v2 (`rawPath`, `requestContext.http.method`) es el que traduce `request_from_apigw_v2`. |
| Rutas explícitas | `GET /health`, `GET /tasks`, `POST /tasks`, `GET/PUT/DELETE /tasks/{id}` | Documentan el contrato público en la propia infraestructura. |
| **Ruta `$default`** | Captura cualquier otra combinación de método y ruta y la envía a la misma Lambda | Sin ella, API Gateway responde a lo desconocido con su propio `{"message":"Not Found"}`. Con ella, el router de la Lambda devuelve `404 ROUTE_NOT_FOUND` o `405 METHOD_NOT_ALLOWED` (con header `Allow`) con el mismo sobre que en local y en Vercel. |
| Stage | `$default` con `auto_deploy = true` | Sin prefijo de stage en `rawPath`: el router recibe `/tasks` y no `/prod/tasks`. |
| Throttling | `throttling_rate_limit = 20`, `throttling_burst_limit = 50` (variables) | Pone un techo al coste y al abuso de un endpoint público sin autenticación. |
| Permiso | `aws_lambda_permission` con `source_arn = "<execution_arn>/*/*"` | Solo esta API puede invocar la función. |
| **CORS unificado** | `cors_configuration` con `allow_origins = [var.cors_allow_origin]`, métodos `GET, POST, PUT, DELETE, OPTIONS` y headers `content-type, authorization` | API Gateway responde él mismo los preflight `OPTIONS` y sus headers CORS **sustituyen** a los que devuelve la Lambda. La misma variable `cors_allow_origin` alimenta `CORS_ALLOW_ORIGIN` de la Lambda, así que hay una única fuente de verdad para el origen permitido. |

Fuera de AWS (servidor local y Vercel) no hay API Gateway delante, así que el propio router aplica CORS y responde `OPTIONS` con `204`, con la misma lista de métodos y headers.

## Alternativas consideradas

| Alternativa | Ventajas | Inconvenientes | Resultado |
| :-- | :-- | :-- | :-- |
| **Lambda Function URL** | Sin coste adicional y sin recurso intermedio; CORS configurable en la propia URL | `403` documentado por las restricciones de acceso público. Sin throttling por ruta ni rutas explícitas en la infraestructura. Las rutas desconocidas dependen solo del código. | Descartada |
| **API Gateway REST API (v1)** | Planes de uso, API keys, validación de peticiones e integración nativa con AWS WAF | ~3,5× más cara por petición que HTTP API y más configuración (recursos, métodos, deployments). Funcionalidades que este proyecto no necesita. | Descartada |
| **Application Load Balancer** | Útil cuando hay más destinos detrás (ECS, EC2) | Coste fijo por hora aunque no haya tráfico, lo que rompe el modelo de pago por uso. | Descartada |
| **HTTP API solo con `ANY /{proxy+}`** | Configuración mínima | El contrato no queda visible en Terraform y no se puede aplicar throttling por ruta en el futuro. | Descartada en favor de rutas explícitas + `$default` |

## Consecuencias

**Positivas**

- Contrato de errores idéntico en los tres entornos (AWS, local y Vercel). Los tests de `tests/unit/test_http_router.py`, `tests/integration/test_lambda_handler.py` y `tests/integration/test_vercel_api.py` lo verifican sobre el mismo router.
- Coste lineal y sin mínimo: 1,00 $ por millón de peticiones en us-east-1 (primeros 300 M/mes). El cálculo completo está en el [ADR 003](003-dynamodb-pay-per-request-cost-analysis.md).
- El throttling del stage pone un límite explícito al tráfico malicioso.
- `terraform output api_url` devuelve directamente la URL base que consume el frontend (`VITE_API_URL`).

**Negativas / riesgos asumidos**

- **Coste extra frente a Function URL** (gratuita): 1 $ por millón de peticiones.
- **Dos lugares que definen CORS** (API Gateway en AWS; el router en local y Vercel). Se mitiga con una única variable de origen y la misma lista de métodos y headers en ambos.
- **La ruta `$default` invoca la Lambda para peticiones basura** (escaneos de rutas inexistentes), lo que cuesta una invocación por petición. Lo acota el throttling del stage.
- **HTTP API no se integra con AWS WAF** (REST API sí). Si en el futuro hiciera falta WAF, autenticación por API key o planes de uso, habría que pasar a REST API o poner CloudFront + WAF delante.

## Verificación

- `terraform fmt -check`, `terraform init -backend=false` y `terraform validate` → `Success! The configuration is valid.` (contenedor `hashicorp/terraform:1.7.5`, también en los pipelines de CI).
- El comportamiento de la ruta `$default` (404/405 con sobre JSON) está cubierto por los tests del router, que es el código al que API Gateway delega esas peticiones.
