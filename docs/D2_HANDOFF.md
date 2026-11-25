# D2: interfaz móvil e integración

Se mantiene la web Flask/Bootstrap. No hace falta una app nativa para estos flujos y
así D1 y D3 pueden continuar con el mismo servidor. No se añadieron dependencias.

## Qué funciona

- Accesos móviles a Hoy, Semana y Rutina; el menú mantiene los módulos anteriores.
- Rutina en dos pasos: zona/horarios primero; preferencias y notas opcionales después.
- Checklist de tareas con fecha y hábitos programados. Las vencidas aparecen también hoy.
- Botón Hecha y formulario con motivo, tiempos, comentario y fecha propuesta.
- Historial de correcciones, sin borrar respuestas anteriores.
- Vista semanal con las últimas revisiones, motivos y diferencia de minutos registrados.
- Recordatorio dentro de Hoy al pasar la hora configurada y quedar revisiones pendientes.
- Carga visible al enviar, prevención de doble envío, errores con foco y formularios
  utilizables sin JavaScript. Las respuestas se conservan al fallar la validación.
- Temas claro/oscuro/negro, tareas apiladas en móvil y tablas alternativas a Plotly.

## Mapa para continuar

| Archivo | Responsabilidad |
| --- | --- |
| `app/routes/daily.py` | Formularios HTTP y datos de las pantallas |
| `app/services/routine.py` | Validación del cuestionario y fecha local de la cuenta |
| `app/services/daily.py` | Adaptador a tareas/hábitos, revisiones y datos semanales |
| `app/models/daily.py` | Persistencia mínima de rutina y revisiones |
| `app/templates/daily/` | Pantallas, historial y mensajes |
| `app/static/js/forms.js` | Campos condicionales y estado de envío |
| `app/static/css/app.css` | Estilos compartidos y reglas móviles |

Se añadió soporte de datos porque D2 no podía guardar una checklist solo con HTML.
D1 puede ampliar ese soporte conservando los contratos siguientes. No se cambió la
arquitectura de cuentas ni se añadió un segundo sistema de tareas.

## Contratos HTTP

Todas estas rutas requieren sesión. Los POST necesitan `_csrf_token`. El propietario
sale de la sesión: ningún formulario acepta `user_id` como autoridad.

| Ruta | Entrada/salida |
| --- | --- |
| `GET /today?day=AAAA-MM-DD` | Fecha local por defecto; checklist y acceso a revisión |
| `GET /routine?step=1` o `2` | Cuestionario con datos guardados |
| `POST /routine/1` | `timezone_name`, `review_time`, `day_end`; horas `HH:MM` |
| `POST /routine/2` | `weekdays` (0=lunes), `available_start/end`, `commute_minutes`, `usual_activities`, `personal_goal` |
| `GET/POST /review/<day>/<kind>/<source_id>` | `kind=task/habit`; ver o guardar revisión |
| `GET /week?day=AAAA-MM-DD` | Semana de lunes a domingo que contiene la fecha |

Revisión: `status=performed/skipped/rescheduled`, `revision` (0 en la primera),
`reason=commute/duration/commitment/rest_health/other`, `note`, `planned_minutes`,
`actual_minutes`, `outside_schedule=on`, `proposed_date`. Los minutos vacíos son
desconocidos; 0 es cero declarado. No se estiman tiempos a partir de texto.

Una validación falla con 400 y conserva los campos. Una actividad ajena o no
disponible devuelve 404. Guardar correctamente redirige a Hoy. Una revisión enviada
desde otra pestaña con una versión vieja se rechaza: no sobreescribe la nueva.

## Para D1

- `Routine` pertenece a una cuenta. Las franjas son preferencias, no disponibilidad
  confirmada. Los compromisos escritos no se convierten automáticamente en horarios.
- `DailyService.items(day)` devuelve `DailyItem`: tipo, ID, título, estado actual,
  fecha original y última revisión. Aquí se puede conectar el futuro modelo de ocurrencias.
- Se reutilizan `TaskService.set_completion` y `HabitService.set_checkin`. Con
  `commit=False`, la revisión y el cambio de estado se confirman juntos.
- `DailyReview` guarda instantáneas y versiones. El par ID/fecha de creación distingue
  una actividad de otra si SQLite reutiliza un ID borrado. Una corrección de un día
  anterior no deshace una revisión de tarea más reciente.
- La fecha propuesta se registra, pero no mueve el vencimiento ni crea actividades.
  Aplicar cambios de planificación corresponde al contrato transaccional de D1/D3.
- Borrar la cuenta elimina rutina y revisiones por FK; borrar una tarea conserva
  sus revisiones, consultables en Semana. No restaurar una tarea a partir de la instantánea.
- La migración agrega las dos tablas y copia SQLite antes de ampliar una instalación
  existente. No modifica columnas anteriores ni asigna registros a otras cuentas.

## Para D3

- `DailyService.records(start, end)` obtiene únicamente los registros de la cuenta.
  `latest(records)` agrupa por día/tipo/identidad de origen; evita contar correcciones dos veces.
- El registro guarda día, zona horaria, resultado, motivo, minutos y fecha propuesta.
  `created_at` indica cuándo se guardó, en UTC; no es la hora real de la actividad.
- La pantalla semanal muestra conteos descriptivos. La diferencia de tiempo es
  `sum(real - previsto)` solo donde ambos valores existen, y muestra el tamaño de esa muestra.
- Una fecha sin revisión dice Sin registros. No se deduce incumplimiento ni porcentaje
  sobre actividades cuya planificación histórica completa todavía no existe.
- Faltan ocurrencias con hora de inicio/fin, compromisos estructurados, descanso,
  análisis de patrones, preguntas contextuales y propuestas aceptables/editables.
  Cuando existan, conectar esos datos a las vistas; no generar propuestas para rellenarlas.
- No hay push ni ejecución de fondo. El aviso actual solo aparece al consultar Hoy.

## Comprobación

Fixtures y cuentas sintéticas solo en bases temporales de pruebas. Comandos:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
node --test tests/appearance.test.cjs tests/forms.test.cjs
.\.venv\Scripts\python.exe run.py
```

Verificación final (25/11/2026): 69 pruebas Python y 4 de JavaScript aprobadas.
`compileall`, sintaxis de JavaScript y `pip check` sin errores. Se probó en navegador
el guardado de rutina, registro rápido, motivo/tiempos, resumen semanal, tareas y
gráficos con una cuenta sintética temporal. Revisado a 390 y 320 px, con los tres
temas; no se probó en teléfonos físicos. El servidor de prueba quedó detenido.

La base normal no recibió datos de prueba. Al iniciar una instalación anterior se
agregan las tablas de D2 con copia SQLite previa, como comprueba la prueba de migración.
