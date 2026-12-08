# ADR 003 — DynamoDB `PAY_PER_REQUEST` y Lambda ligera en `arm64`: análisis de coste y arranque en frío

- **Estado:** Aceptada
- **Fecha:** 2026-12-08
- **Archivos afectados:** `terraform/dynamodb.tf`, `terraform/lambda.tf`, `terraform/variables.tf`, `requirements.txt`

## Contexto

Es una aplicación de tareas con tráfico **bajo e impredecible** (demo, uso personal o picos puntuales) y sin presupuesto fijo. Hay que decidir:

1. el modo de capacidad de la tabla `todo-tasks`: **bajo demanda** (`PAY_PER_REQUEST`) o **aprovisionado** (RCU/WCU);
2. el peso del paquete de la Lambda y su arquitectura de CPU, que determinan el coste por invocación y el arranque en frío.

### Precios usados (us-east-1)

| Concepto | Precio | Fuente |
| :-- | --: | :-- |
| DynamoDB bajo demanda: escritura (WRU) | 0,625 $ / millón | Confirmado en la página de precios de AWS (diciembre de 2026) |
| DynamoDB bajo demanda: lectura (RRU) | 0,125 $ / millón | Confirmado (diciembre de 2026) |
| DynamoDB aprovisionado: WCU | 0,00065 $ / WCU-hora | Tarifa de referencia; **verificar en la calculadora de AWS** |
| DynamoDB aprovisionado: RCU | 0,00013 $ / RCU-hora | Tarifa de referencia; **verificar** |
| Lambda: peticiones | 0,20 $ / millón | Confirmado |
| Lambda x86: duración | 0,0000166667 $ / GB-s | Confirmado |
| Lambda arm64: duración | 0,0000133334 $ / GB-s | Referencia (20 % menos que x86); **verificar** |
| API Gateway HTTP API | 1,00 $ / millón (primeros 300 M) | Confirmado |

Los importes de este documento son **sin capa gratuita**. Para reproducir el cálculo con precios actualizados se puede usar [AWS Pricing Calculator](https://calculator.aws/).

### Supuestos del modelo

- **Mezcla de tráfico:** 70 % `GET /tasks` (un `Scan`) y 30 % escrituras (`POST`/`PUT`/`DELETE`, 1 WRU cada una porque el ítem ocupa menos de 1 KB).
- **Tabla de 500 tareas × ~250 B ≈ 125 KB.** Un `Scan` con consistencia eventual consume 0,5 RRU por cada 4 KB leídos: ⌈125 000 / 4 096⌉ × 0,5 = **15,5 RRU por listado**.
- **Mes de 730 h.** Capacidad aprovisionada mínima de 1 RCU / 1 WCU.
- **Aprovisionado en dos variantes:** dimensionado para un **pico 10×** la media sin autoescalado (tráfico a ráfagas), y con **autoescalado ideal** (capacidad ≈ 2× la media, es decir, 50 % de utilización).
- **Lambda:** 256 MB y 30 ms de duración media en caliente (supuesto; Lambda factura por milisegundo).

## Análisis cuantitativo

### 1. DynamoDB: bajo demanda frente a aprovisionado (coste mensual)

| Peticiones/mes | Bajo demanda | Aprovisionado, pico 10× sin autoescalado | Aprovisionado, autoescalado ideal (2×) |
| --: | --: | --: | --: |
| 100.000 | **0,15 $** | 0,95 $ (5 RCU / 1 WCU) | 0,57 $ (1 RCU / 1 WCU, el mínimo) |
| 1.000.000 | **1,54 $** | 4,93 $ (42 RCU / 2 WCU) | 1,33 $ (9 RCU / 1 WCU) |
| 10.000.000 | **15,44 $** | 44,89 $ (413 RCU / 12 WCU) | 9,30 $ (83 RCU / 3 WCU) |
| 100.000.000 | **154,38 $** | 446,41 $ (4.129 RCU / 115 WCU) | 89,30 $ (826 RCU / 23 WCU) |

**Punto de equilibrio.** Una unidad aprovisionada usada al 100 % cuesta 0,00013 $ / 3.600 s ≈ 3,6 × 10⁻⁸ $ por lectura-segundo, frente a 1,25 × 10⁻⁷ $ por RRU bajo demanda. El aprovisionado solo sale más barato si la **utilización media supera el ~28,9 %** de la capacidad reservada (el mismo umbral, 28,9 %, en escrituras).

Lectura de la tabla:

- Con tráfico **a ráfagas o bajo** (el caso de este proyecto), bajo demanda es entre **~3 y ~6 veces más barato** que aprovisionar para el pico (de 6,3× a 100 k a 2,9× a 100 M), y **nunca cuesta nada si no hay tráfico**. El aprovisionado mínimo cuesta al menos 0,57 $/mes (1+1 unidades) o 2,85 $/mes (5+5) aunque nadie use la aplicación.
- Con tráfico **sostenido y predecible** y un autoescalado bien ajustado, el aprovisionado pasa a ser más barato a partir de ~1 M de peticiones/mes, con un **42 % de ahorro a 100 M** (89,30 $ frente a 154,38 $). Esa ventaja exige mantener la utilización por encima del 29 % y asumir *throttling* durante los minutos que tarda el autoescalado en reaccionar.
- La capa gratuita permanente de DynamoDB incluye 25 RCU + 25 WCU **aprovisionadas** y 25 GB. Cubriría a coste 0 el escenario de 100 k (5 RCU) y el de 1 M con autoescalado (9 RCU), pero no el de 1 M dimensionado para un pico 10× (42 RCU). Se descarta como base del diseño porque obliga a gestionar capacidad y a aceptar *throttling* en ráfagas, a cambio de ahorrar céntimos.

### 2. El factor dominante: el `Scan` crece con la tabla

`GET /tasks` lee la tabla completa (ver ADR 002), así que el coste de lectura escala con el número de ítems y no solo con el tráfico. Con 1 M de peticiones/mes bajo demanda:

| Tareas en la tabla | RRU por listado | Coste DynamoDB/mes |
| --: | --: | --: |
| 100 | 3,5 | 0,49 $ |
| 500 | 15,5 | 1,54 $ |
| 5.000 | 153 | 13,57 $ |
| 50.000 | 1.526 | 133,71 $ |

Para una lista personal (cientos de tareas) es despreciable. **Si la aplicación pasara a ser multiusuario**, la corrección no es cambiar de modo de capacidad sino de modelo de datos: clave de partición `userId` y `Query`, para que cada listado lea solo las tareas de su usuario.

### 3. Coste total de la pila (bajo demanda + Lambda arm64 + HTTP API)

| Peticiones/mes | DynamoDB | Lambda (peticiones + duración) | API Gateway | **Total** |
| --: | --: | --: | --: | --: |
| 100.000 | 0,15 $ | 0,03 $ | 0,10 $ | **0,28 $** |
| 1.000.000 | 1,54 $ | 0,30 $ | 1,00 $ | **2,84 $** |
| 10.000.000 | 15,44 $ | 3,00 $ | 10,00 $ | **28,44 $** |
| 100.000.000 | 154,38 $ | 30,00 $ | 100,00 $ | **284,38 $** |

- Más de la mitad del coste corresponde a DynamoDB (por el `Scan`) y un tercio a API Gateway. **La Lambda es la pieza más barata.**
- La capa gratuita de Lambda (1 M de peticiones y 400.000 GB-s al mes) cubre por sí sola los dos primeros escenarios: a 256 MB y 30 ms, los 400.000 GB-s equivalen a ~53 M de invocaciones de duración.

### 4. Lambda: arquitectura `arm64` y memoria

- **arm64 (Graviton):** el código es Python puro, sin extensiones nativas en el ZIP, así que no hay coste de migración. La duración cuesta **20 % menos** que en x86: 0,10 $ frente a 0,13 $ por millón de invocaciones de 30 ms a 256 MB.
- **256 MB:** en Lambda la CPU es proporcional a la memoria. El arranque en frío está dominado por la inicialización de `boto3` (ver siguiente apartado), que es trabajo de CPU, así que 256 MB acorta el *INIT* frente a 128 MB con un coste absoluto mínimo. Según el cambio de facturación anunciado por AWS en 2025, la fase *INIT* de los runtimes gestionados también se factura: un arranque en frío de ~1 s a 256 MB en arm64 cuesta ~3,33 $ por **millón** de arranques.

### 5. Peso del paquete y arranque en frío (medido)

**Tamaño del artefacto** (medido, Python 3.12):

| Paquete | ZIP | Descomprimido | Contenido |
| :-- | --: | --: | :-- |
| **Esta Lambda** (`archive_file` de Terraform) | **13.177 B (~13 KB)** | 31.278 B | 13 archivos `.py`, sin dependencias: `boto3` lo aporta el runtime y `pymongo` nunca se importa con `dynamodb` |
| Alternativa típica: FastAPI 0.165 + Mangum (+ pydantic 2.14) | 5.279.113 B (~5,0 MB) | 14.706.797 B | 12 paquetes |

El ZIP propio es **~400 veces más pequeño**. Lambda descarga e inicializa menos código en cada arranque en frío y el despliegue (`source_code_hash`) es inmediato.

**Arranque en frío.** Medición en `python:3.12-slim`: proceso nuevo por muestra, A/B intercalado, 15 muestras por variante y medianas con cuartiles.

| Variante (proceso nuevo) | Mediana | p25–p75 |
| :-- | --: | --: |
| A. `import handler` (router propio, sin dependencias) | 282 ms | 270–289 ms |
| B. `import fastapi, mangum` + app mínima | 953 ms | 929–1.034 ms |
| C. A + crear router + recurso `boto3` de DynamoDB (*INIT* real de esta Lambda) | 985 ms | 945–1.064 ms |
| D. B + recurso `boto3` de DynamoDB (*INIT* equivalente con framework) | 1.382 ms | 1.341–1.444 ms |

- **Solo el framework:** B/A = **3,4×** más lento de importar.
- **INIT completo:** D/C = **1,40×**; prescindir del framework ahorra **~400 ms por arranque en frío**.
- **`boto3` supone el 71 % del INIT propio** (703 de 985 ms). Es un coste que no se puede evitar con el backend DynamoDB y el principal punto de mejora futura (por ejemplo, usar `boto3.client` en lugar de `resource`; está sin medir).
- **Advertencia sobre las cifras absolutas:** se midieron en Docker Desktop sobre Windows, con CPU compartida, y una prueba sin intercalar varió entre 41 y 233 ms. Lo fiable son **las proporciones** (A/B y C/D se midieron intercaladas en las mismas condiciones), no los milisegundos, que en Lambda serán distintos.
- El enrutado propio cuesta **13 µs por petición** en caliente (`GET /health`, sin E/S, 20.000 iteraciones): despreciable frente a la latencia de DynamoDB.

## Decisión

1. **`billing_mode = "PAY_PER_REQUEST"`** en `aws_dynamodb_table.todo_tasks`.
2. **Lambda `arm64`, 256 MB y 10 s de timeout**, empaquetada con `archive_file` **solo con el código propio**: sin frameworks web y sin dependencias en el ZIP.
3. **Ningún framework web en el backend:** el mini-router de `interfaces/http_router.py` (~130 sentencias, 100 % cubiertas por tests) cubre el contrato completo.

## Alternativas consideradas

| Alternativa | Motivo del descarte |
| :-- | :-- |
| Capacidad aprovisionada fija | 3–6 veces más cara con tráfico a ráfagas y con coste mínimo aunque no haya uso; riesgo de *throttling* en picos. |
| Aprovisionada con autoescalado | Solo compensa con utilización sostenida por encima del ~29 % y tráfico predecible, que no es el caso. Se reevaluará si se cumplen las condiciones de revisión. |
| Capa gratuita aprovisionada (25 RCU/WCU) | Coste 0 en volúmenes bajos, pero acopla el diseño a un límite de capacidad y a gestionar *throttling* para ahorrar céntimos. |
| Lambda x86_64 | 20 % más cara en duración sin ninguna ventaja para Python puro. |
| FastAPI/Flask + Mangum | ZIP ~400 veces mayor y +400 ms de INIT medido, para funcionalidad que el router propio ya cubre. |
| Lambda de 128 MB | Menos CPU para un INIT dominado por `boto3`; el ahorro absoluto por invocación es mínimo. |

## Consecuencias

**Positivas**

- **Coste cero en reposo y proporcional al uso:** ~2,84 $ por millón de peticiones en toda la pila, sin capa gratuita.
- **Sin planificación de capacidad ni *throttling*** por infradimensionamiento.
- **Arranque en frío ~400 ms menor** que con un framework y artefacto de 13 KB.

**Negativas / riesgos asumidos**

- Con tráfico alto y estable, bajo demanda puede costar **hasta un ~73 % más** que el aprovisionado con buen autoescalado (154,38 $ frente a 89,30 $ a 100 M/mes).
- El coste de lectura crece con el tamaño de la tabla por el `Scan` (×10 ítems ≈ ×10 coste de lectura).
- `boto3` sigue dominando el arranque en frío.

**Condiciones para revisar esta decisión**

- Tráfico sostenido y predecible con una utilización media estimada por encima del 29 % → evaluar aprovisionado con autoescalado o capacidad reservada.
- Tabla de más de ~5.000 ítems o uso multiusuario → cambiar el modelo de datos a `userId` + `Query` antes de tocar el modo de capacidad.
- Arranques en frío percibidos como lentos → medir `boto3.client` frente a `resource` y considerar *SnapStart* para Python si aplica.
