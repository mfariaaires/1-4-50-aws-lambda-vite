# ADR 002 — Patrón Repository con adaptadores DynamoDB y MongoDB

- **Estado:** Aceptada
- **Fecha:** 2026-12-08
- **Archivos afectados:** `lambda/domain/`, `lambda/application/`, `lambda/infrastructure/`, `lambda/interfaces/`, `lambda/handler.py`, `api/index.py`

## Contexto

El backend tiene que funcionar sobre **dos almacenamientos**:

1. **AWS DynamoDB** (tabla `todo-tasks`): el flujo oficial, desplegado con Terraform. En local se usa DynamoDB Local.
2. **MongoDB Atlas (Free M0)**: el flujo de la demo pública y gratuita en Vercel.

### Por qué existe el adaptador MongoDB (no figura en el enunciado original)

El enunciado solo pide DynamoDB. El adaptador MongoDB se añade por una restricción externa: **el acceso y la facturación de AWS están restringidos geográficamente desde Venezuela**, lo que impide operar una cuenta activa de AWS en la que ejecutar `terraform apply`. Sin cuenta no se puede publicar la Lambda, y el proyecto se quedaría sin una demo pública verificable.

La respuesta no es abandonar AWS ni rebajar el flujo oficial:

- **El flujo oficial sigue siendo 100 % AWS:** `STORAGE_BACKEND=dynamodb` es el valor por defecto, el entrypoint es `lambda/handler.py` (Python 3.12) y `terraform/` está completo y validado (`fmt -check`, `init -backend=false`, `validate`). Está probado con **DynamoDB Local persistente** (volumen Docker, verificado tras reiniciar el contenedor) y con **`moto`** en los tests de integración.
- **MongoDB Atlas entra únicamente como adaptador intercambiable** bajo el patrón Repository. Su único fin es publicar en Vercel una **demo real y persistente**, sin duplicar lógica de negocio y sin recurrir a almacenamiento efímero (memoria o disco temporal de la función, que se pierde entre invocaciones). Así, la demo pública ejecuta exactamente el mismo router, las mismas validaciones y los mismos casos de uso que la Lambda.

Las reglas de negocio (título de 1–200 caracteres, `completed` booleano estricto, UUID válido, `PUT` parcial sin *upsert*, orden por `createdAt`, filtros y búsqueda), el contrato HTTP y el sobre de errores **tienen que ser idénticos** en ambos despliegues. Duplicar esa lógica en dos backends haría que divergieran con el tiempo.

Hay además una restricción de estructura: el código vive en `lambda/`, y `lambda` es una **palabra reservada de Python** (`import lambda.handler` es un `SyntaxError`).

## Decisión

### 1. Arquitectura en capas (puertos y adaptadores)

```text
interfaces/http_router.py   -> HTTP: rutas, JSON, CORS, 404/405, mapeo de errores
application/task_service.py -> casos de uso: CRUD, filtro por estado, búsqueda
domain/                     -> entidad Task, validaciones, errores tipados, puerto TaskRepository
infrastructure/             -> DynamoDBTaskRepository, MongoDBTaskRepository, factory
handler.py                  -> raíz de composición (get_service / get_router) + lambda_handler
```

- **Puerto** `domain/repository.py::TaskRepository` con cinco operaciones: `add`, `get`, `list_all`, `update` y `delete`. Define la semántica que todos los adaptadores tienen que respetar:
  - `update` **nunca crea**: devuelve `None` si la tarea no existe;
  - `delete` devuelve `False` si no existía;
  - los errores del driver se convierten en `StorageError`, sin filtrar detalles.
- **Adaptadores:**
  - `DynamoDBTaskRepository`: `PutItem` con `attribute_not_exists(id)`; `UpdateItem` con `attribute_exists(id)` (sin *upsert*); `DeleteItem` con `ReturnValues=ALL_OLD` para detectar el 404; `Scan` paginado con `LastEvaluatedKey`. Usa exactamente las 5 acciones que concede la política IAM.
  - `MongoDBTaskRepository`: guarda el UUID como `_id`, para aprovechar el índice primario, y usa `find_one_and_update(upsert=False)`.

### 2. Selección por configuración y carga perezosa

`infrastructure/factory.py` elige el adaptador según `STORAGE_BACKEND` (`dynamodb` por defecto, o `mongodb`). Los drivers se importan **dentro** de la rama correspondiente (en ruff se permite explícitamente con `PLC0415`), de modo que:

- la Lambda en AWS **nunca importa `pymongo`**;
- la función de Vercel **nunca importa `boto3`**;
- el endpoint `/health` no crea el repositorio (`service_provider` es perezoso), así que responde aunque falte `MONGODB_URI`.

### 3. Un único router para los tres puntos de entrada

| Entrada | Adaptación | Lógica compartida |
| :-- | :-- | :-- |
| AWS Lambda | `lambda_handler` traduce el evento de API Gateway v2 | `handler.get_router()` |
| Servidor local | `scripts/local_api_server.py` convierte HTTP real en eventos API Gateway v2 | `lambda_handler` |
| Vercel | `api/index.py` (librería estándar) quita el prefijo `/api` | `handler.get_router()` |

### 4. Imports de nivel superior dentro de `lambda/`

Como `lambda` no puede ser nombre de paquete, su contenido se importa como paquetes de primer nivel (`domain`, `application`, `infrastructure`, `interfaces`, `handler`). Es **la misma estructura que tiene el ZIP desplegado**, donde `lambda/` es la raíz y el handler es `handler.lambda_handler`. Para que coincida en todos los entornos:

- pytest usa `pythonpath = ["lambda", "."]` en `pyproject.toml`;
- `scripts/local_api_server.py` y `api/index.py` insertan `lambda/` en `sys.path`;
- en Vercel, `vercel.json` incluye `lambda/**` en el bundle de la función (`includeFiles`).

### 5. Regla de dependencias verificada automáticamente

`tests/unit/test_architecture.py` recorre el **AST** de cada módulo y falla si:

- `domain/` importa `application`, `infrastructure`, `interfaces`, `handler` o algún driver (`boto3`, `botocore`, `pymongo`, `bson`, `mongomock`, `moto`);
- `application/` importa algo distinto de `domain` y la librería estándar.

Un test de control comprueba que el detector sí encuentra una violación, para que la regla no pueda «pasar» en vacío.

## Alternativas consideradas

| Alternativa | Motivo del descarte |
| :-- | :-- |
| **Un único módulo con `if backend == ...` en cada operación** | Mezcla HTTP, reglas y persistencia; cada cambio de negocio obliga a tocar las dos ramas y no permite probar el dominio sin base de datos. |
| **ORM/ODM por backend** (PynamoDB, MongoEngine, Beanie) | Dos librerías pesadas con modelos distintos para una entidad de cinco campos; más peso en el ZIP y en el arranque en frío (ver ADR 003). |
| **Backend separado para Vercel** (por ejemplo, rutas API de Node) | Duplica validaciones, errores y orden: justo la divergencia que se quiere evitar. |
| **Renombrar `lambda/` a un paquete válido** (`backend/`) | La estructura del proyecto fija `lambda/`, y los imports de primer nivel coinciden exactamente con el contenido del ZIP. |
| **Imports relativos** (`from ..domain import ...`) | Exigen que `lambda` sea un paquete importable, lo que no es posible al ser palabra reservada. |

## Consecuencias

**Positivas**

- **Mismo comportamiento verificado en ambos backends:** `test_lambda_handler.py` (DynamoDB emulado con `moto`) y `test_vercel_api.py` (MongoDB con `mongomock`) recorren el mismo router y comprueban los mismos códigos de error.
- **Testabilidad:** el dominio y la aplicación se prueban con un repositorio en memoria (100 % de cobertura en esas capas, 99,11 % global con 144 tests).
- **Arranque en frío más ligero:** cada despliegue carga solo su driver. Se comprobó cargando `api/index.py` en un Python 3.12 sin dependencias instaladas: ni `pymongo` ni `boto3` aparecen en `sys.modules`.
- **Extensible:** otro almacenamiento solo requiere un adaptador nuevo y una rama en la factory.

**Negativas / riesgos asumidos**

- **Mínimo común denominador:** el puerto expone `list_all()` y el filtro y la búsqueda se hacen en la capa de aplicación. En DynamoDB eso implica un `Scan` completo por listado, cuyo coste crece con el tamaño de la tabla (cuantificado en el ADR 003). Un modelo multiusuario exigiría ampliar el puerto con una consulta por partición (`Query` por `userId`).
- **Dos adaptadores que mantener**, cada uno con sus tests de integración.
- **Manipulación de `sys.path`** en `api/index.py` y en el servidor local, consecuencia directa de la palabra reservada. Queda aislada en los puntos de entrada y documentada.
