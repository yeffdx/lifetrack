# LifeTrack: auditoría y evolución incremental

## Diagnóstico previo a los cambios

Inspección realizada el 23 de noviembre de 2026 sobre el repositorio existente:

| Área | Estado encontrado | Acción/etapa |
| --- | --- | --- |
| Ejecución | Flask Factory, SQLAlchemy, SQLite, Pandas, NumPy, Plotly y Pytest; 13 pruebas aprobadas; dependencias compatibles | Conservar framework y dependencias |
| Persistencia | Seis tablas; base local vacía; conexión/sesión compartida globalmente entre fábricas | Sesiones por aplicación y migración aditiva (1) |
| Tareas/hábitos/metas | CRUD de tareas/hábitos, completar/reabrir, check-ins y progreso de metas; historiales persistidos | Conservar reglas y añadir propiedad (1) |
| Autenticación | Inexistente; cualquier visitante consultaba todos los registros | Cuentas y aislamiento (1) |
| Móvil | Bootstrap adaptable; controles pequeños y calendario que ocultaba eventos en móvil | Áreas táctiles y agenda de mes (1) |
| Analítica | Agregación diaria/semanal/mensual; reglas simples; Plotly repetido por gráfico | Carga única de Plotly (1); mejorar evidencia (3) |
| Rutina y tiempo | No existen horas de inicio/fin, duración real, zona horaria por cuenta ni compromisos fijos | Modelado, cuestionario y checklist (2) |
| Notificaciones/PWA | Sin manifest, Service Worker, suscripciones, scheduler ni push | Evaluar y construir conscientemente (2) |
| Recomendaciones | Dos reglas descriptivas; no hay motor de disponibilidad ni aceptación de propuestas | Separar patrones y propuestas (3) |
| Documentación | README y documento académico inicial; sin plan de integración entre integrantes | Este documento |

Limitaciones previas conservadas: la analítica cuenta el estado/última finalización de una tarea, no todos los eventos de su historial; compara las últimas semanas con actividad, incluyendo potencialmente una semana incompleta. El promedio de hábitos pesa igual cada hábito y las recomendaciones no exigen aún una muestra mínima. Ausencia de check-in se trata como incumplimiento. No presentar estas reglas como patrones consolidados ni análisis causal. La etapa 3 deberá resolver estos puntos antes de basar nueva planificación en ellos.

## Arquitectura elegida

Monolito modular por capas: `rutas → servicios → modelos/SQLAlchemy → SQLite`; analítica independiente recibe registros y devuelve indicadores. Es compatible con un flujo MVC (plantillas como vista), pero no necesita introducir controladores o repositorios redundantes. Una organización completamente por funcionalidades requeriría mover módulos funcionales sin beneficio inmediato. La metodología incremental organiza el trabajo, no sustituye esta arquitectura.

Se mantienen las carpetas actuales y se agregan únicamente componentes con comportamiento real:

```text
app/
  __init__.py           fábrica y manejo de errores
  config.py            entorno, cookies, clave privada local/producción
  extensions.py        engine y sesiones independientes por aplicación
  security.py          sesión actual, protección y consultas de propietario
  migrations.py        transición SQLite y asignación local explícita
  models/              entidades existentes y user.py
  services/            reglas existentes y auth.py
  routes/              blueprints existentes y auth.py
  analytics/           transformaciones actuales
  templates/auth/      acceso, registro y administración
  static/              estilos/JavaScript reutilizados
tests/                 reglas, rutas, cuentas, aislamiento y migraciones
```

No se añadieron dependencias. Werkzeug y Click ya forman parte de Flask. SOLID se aplica a responsabilidades y dependencias concretas; DRY a las consultas de propietario, campos de contraseña y creación de gráficos; KISS a sesiones Flask y una transición SQLite acotada. No se introdujeron microservicios ni jerarquías artificiales.

## Implementado en etapa 1

- Registro con usuario normalizado, contraseña confirmada de 12–128 caracteres y hash scrypt. Inicio/cierre de sesión, cambio de contraseña e invalidación de sesiones por versión.
- Cuenta con eliminación confirmada y autenticada de registros e historiales. No requiere correo ni nombre real. No hay recuperación de contraseña por correo.
- Protección de todas las rutas de datos, filtros de propiedad en listados/dashboard/calendario/análisis y comprobación de propietario en mutaciones. Los historiales heredan propiedad por su entidad padre.
- Cookies HttpOnly/SameSite, expiración de sesión de 12 horas, CSRF, límite del cuerpo de solicitud, respuestas privadas `no-store` y errores sin trazas al usuario. Contador persistente de intentos fallidos de login por origen (10/15 minutos).
- Redirecciones internas; sesión SQLAlchemy por aplicación y rollback de validaciones. Consultas relacionadas con carga anticipada y calendario limitado al mes solicitado.
- Copia SQLite antes de migrar, DDL transaccional y arranque idempotente. Se preservan IDs/historiales; `user_id=NULL` queda reservado para datos antiguos, inaccesibles hasta asignación local explícita.
- Agenda móvil que muestra actividades, áreas táctiles de al menos 44 px, formularios con autocomplete, contraseñas reutilizadas y conservación de los tres temas. Plotly carga una vez en análisis y no genera figuras vacías.

Estado: la base multiusuario está implementada. La futura planificación se apoya en cuentas, propiedad y capas separadas; todavía no hay tablas ficticias de horarios/recomendaciones ni APIs vacías.

## Tres desarrolladores y contratos

Los números identifican responsabilidades propuestas, no personas ni aportaciones realizadas.

| Responsable | Módulos propios | Entregables y dependencias |
| --- | --- | --- |
| D1: dominio, persistencia y seguridad | `models`, `services` de cuentas/actividades, `security.py`, migraciones y configuración | Propiedad, sesiones, contratos de formularios/servicios, transacciones y evolución del esquema |
| D2: experiencia móvil e integración | `templates`, `static`, formularios HTTP y pruebas de interfaz | Navegación, cuestionario progresivo, checklist accesible, estados vacíos/carga y visualizaciones; trabaja contra contratos y fixtures de prueba |
| D3: analítica, planificación y ejecución | `analytics`, futuros servicios de reportes/notificaciones y pruebas analíticas | Métricas, patrones, disponibilidad, propuestas y envío programado real; usa registros tipados sin depender de vistas |

Reglas de integración: D1 coordina cambios de `models`/Factory/`config`; D2 coordina `base.html`/CSS/JS y las rutas de presentación; D3 mantiene cálculos y construcción de datos para gráficos. Los tres revisan cambios de contrato y usan ramas por entrega; no editan simultáneamente archivos compartidos. Las dependencias se acuerdan al inicio de cada etapa, antes de completar cada módulo. La asignación no equivale a haber ejecutado trabajo con tres personas.

Contratos vigentes:

- Formularios HTML autenticados, token `_csrf_token` en POST, redirección local al completar, error de validación mostrado y 404 para ID inexistente o ajeno. El cliente nunca decide `user_id`.
- Servicios reciben datos y obtienen propietario del contexto autenticado; las rutas consultan con `owned_query`/`owned_or_404`. No exponer una consulta global de entidades a un frontend.
- La analítica recibe colecciones ya limitadas al propietario. No consulta ni modifica otras cuentas y no aplica cambios de planificación.
- Contratos futuros a acordar (aún no implementados): actividad con inicio/fin/zona IANA, duración estimada y restricciones; revisión por ocurrencia con estado `realizada/omitida/reprogramada/sin_registro`, tiempos reales y motivo categorizado; propuesta con evidencia, fecha y aceptación/rechazo explícitos. No sobrescribir la planificación original al registrar una revisión.

## Plan de tres etapas

| Etapa | D1 | D2 | D3 | Dependencias, aceptación y pruebas mínimas |
| --- | --- | --- | --- | --- |
| 1. Estabilidad, cuentas y móvil | Migración reversible con copia; cuentas/propiedad; sesiones/configuración | Acceso/cuenta y navegación táctil; agenda móvil; mantener temas | Auditar métricas y coste; mantener aislamiento y visualizaciones | Sin dependencias nuevas. Registrar, iniciar/cerrar y cambiar contraseña; ninguna cuenta ve o modifica otra; historial anterior preservado y sin propietario inventado. Pruebas de CSRF, autorización, migración/rollback, rutas y temas |
| 2. Rutina, seguimiento y recordatorio | Perfil editable con zona horaria, disponibilidad y fin de jornada; compromisos/ocurrencias, revisión con motivos | Cuestionario inicial indispensable y ampliable; vista Hoy/checklist, tiempos y motivos; alternativa de recordatorio dentro de la app | Contrato de envío programado, suscripciones y registro de intentos/errores | Partir de cuentas/propiedad. Motivos: traslado, duración subestimada, otro compromiso, descanso/salud y otro con nota opcional. Reprogramar conserva original. Pruebas de días sin registro, duplicados, zona/DST, permisos denegados y entrega real si se implementa push |
| 3. Análisis y propuestas | Persistir versiones de reporte y aceptación transaccional de propuestas | Resumen semanal, preguntas contextuales y edición/aceptación/rechazo | Períodos cerrados, evidencia suficiente, diferencias de duración, motivos, franjas y disponibilidad | Requiere registros de etapa 2. Restar compromisos fijos, descanso, desplazamientos y márgenes; hueco de calendario no equivale a disponibilidad. Probar semanas sin datos/incompletas, conflictos, umbrales, idempotencia y que ninguna propuesta cambie planes sin aceptación |

## Decisión móvil, PWA y notificaciones

Prioridad actual: web mobile-first sobre Flask/Bootstrap, manteniendo escritorio. Una PWA es razonable solo cuando exista valor instalable y una estrategia de caché que no exponga cuentas. No guardar páginas personales en caché compartida ni prometer operación sin conexión porque Bootstrap/Plotly son CDN.

Push requiere HTTPS (localhost sirve para desarrollo), Service Worker, suscripción, claves de envío, scheduler persistente y un emisor que funcione con la pestaña cerrada. Estos componentes no existen todavía. Una comprobación JavaScript al abrir la app no es una notificación programada de fondo. La etapa 2 pedirá permisos tras explicar la utilidad y tendrá recordatorio dentro de la app si se rechazan; las restricciones del navegador/SO deberán probarse en dispositivos objetivo.

## Transición y mantenimiento

Detener instancias antiguas antes de actualizar. `upgrade_schema` inspecciona SQLite; solo la ausencia de `user_id` dispara la transición inicial. Copia con la API SQLite (incluye WAL confirmado), crea tablas nuevas y agrega columnas/índices en una transacción. Si falla, el arranque falla, revierte DDL y deja la copia disponible. No es un sistema general de migraciones: nuevas versiones deben añadir pasos explícitos y pruebas; no borrar/recrear tablas automáticamente.

Registros antiguos no se adjudican al primer usuario. El comando local `assign-legacy --username ... --confirm` es una intervención del operador después de verificar propiedad, no una función HTTP. Asigna todo el conjunto sin dueño; conjuntos de varias personas necesitan una transición específica. La eliminación de una cuenta no elimina otras cuentas ni copias de seguridad. El operador decide retención y restauración de estas copias; proteger DB, clave local y backups con los permisos del sistema. Ninguno se versiona.

Preparación de producción no equivale a despliegue probado: faltan selección de servidor WSGI/HTTPS, política operativa de backups, supervisión y límites de tráfico de registro/origen en un despliegue público. El contador de login actual no sustituye protección perimetral o distribuida. No hay pruebas de carga ni validación en teléfonos físicos. Las sesiones existentes caducan a las 12 horas y el cambio de contraseña invalida todas las versiones anteriores; el cierre de sesión normal elimina la cookie actual.

## Fuentes consultadas

- [Flask: consideraciones de seguridad](https://flask.palletsprojects.com/en/stable/web-security/).
- [Werkzeug: almacenamiento/verificación de contraseñas](https://werkzeug.palletsprojects.com/en/stable/utils/#werkzeug.security.generate_password_hash).
- [SQLAlchemy: inspección del esquema](https://docs.sqlalchemy.org/en/20/core/reflection.html).

## Registro breve de ejecución

- Entrega D2 (25/11/2026): cuestionario, Hoy/checklist, historial y vista semanal conectados a persistencia por cuenta. Detalles y límites en [D2_HANDOFF.md](D2_HANDOFF.md). Amplía las pantallas de etapa 2, sin dar por implementada toda esa etapa ni el motor de D3.

- Base previa: 13 pruebas Pytest aprobadas y `pip check` sin incompatibilidades.
- Verificación final: 40 pruebas Pytest aprobadas, 2 pruebas de apariencia Node aprobadas, `compileall` sin errores y `pip check` sin incompatibilidades. Incluye CSRF malformado, rutas protegidas, aislamiento, cambio de contraseña, borrado de cuenta, migración/historiales/backup/rollback, separación entre aplicaciones y carga única de Plotly.
- `run.py` arrancó con la migración aplicada. Se verificaron acceso, formulario de registro y navegación a 390 y 320 píxeles en navegador; no se crearon cuentas reales ni datos de demostración. Base local: cero usuarios/tareas/hábitos/metas después de las pruebas; `PRAGMA foreign_key_check` sin errores. Copia previa presente: `lifetrack.sqlite3.backup-20261123T230942033082Z`.
- Las rutas privadas se probaron con clientes de Flask y fixtures aislados. No se comprobaron visualmente gráficos con datos, ni teléfonos físicos, instalación PWA, push o despliegue público. Se detuvo el servidor local después de la comprobación.

### Disponibilidad y cuenta de demostración · 29/11/2026

- Hoy calcula la unión de las franjas confirmadas y resta compromisos, descansos y minutos pasados mediante un barrido de extremos. El coste es O(n log n) para n intervalos y el cálculo distingue las dos apariciones de una hora al cambiar el horario estacional.
- Tras ese cálculo, las sugerencias filtran actividades por duración y descanso reservado. Ordenan las candidatas por fecha, prioridad, enfoque y encaje, con una sugerencia distinta por franja. Los pesos son reglas de producto. Las metas numéricas carecen de una duración de sesión y siguen en su vista de seguimiento.
- Cuando falta una estimación explícita, se admite la mediana de tres duraciones positivas de la misma actividad. Las cercas de Tukey comparan el valor reciente con al menos cinco observaciones anteriores. Solo cuentan las revisiones vigentes de los últimos 28 días.
- La demo usa su propia base SQLite, cookie y reloj por cuenta. Las preferencias semanales antiguas se conservan y requieren confirmación para entrar en el cálculo.
- Comprobaciones en Windows con Python 3.11: instalación limpia, arranque, 105 casos Pytest verificados en varias ejecuciones y cinco pruebas Node. Edge cubrió el recorrido de la demo a 320, 390 y 1280 px. La compilación de Python y las verificaciones de sintaxis de JavaScript y espacios de Git finalizaron correctamente.
- En un ensayo con diez años de fechas sintéticas, una programación de lunes a viernes y una finalización cada tres días, el pico temporal de memoria medido con tracemalloc pasó de 126,9 a 0,7 KiB para el resumen de un hábito. Los resultados coincidieron. Las medianas de tiempo fueron 4,47 y 5,21 ms por cálculo, respectivamente. La fábrica arranca sin cargar Pandas, NumPy ni Plotly.
