# LifeTrack

Aplicación web local para organizar tareas, seguir hábitos, registrar objetivos medibles y analizar los registros reales. No carga datos de ejemplo ni genera recomendaciones predictivas.

## Alcance de esta versión

- Experiencia móvil D2: Hoy, rutina editable en dos pasos, checklist con motivos e historial y vista semanal. Consulta el [contrato para D1/D3](docs/D2_HANDOFF.md).

- Tareas: crear, buscar, filtrar, editar, completar, reabrir y eliminar; cada cambio de finalización queda en historial.
- Hábitos: frecuencia diaria o días concretos, registros de cumplimiento, racha actual y máxima, y porcentaje de consistencia.
- Objetivos: valor inicial, valor objetivo, unidad, mediciones y evolución persistente.
- Calendario mensual: vencimientos, hábitos programados y fechas objetivo.
- Dashboard y análisis: indicadores de SQLite procesados con Pandas y NumPy, y visualizaciones interactivas Plotly.

Incluye registro, inicio/cierre de sesión, cambio de contraseña y eliminación de cuenta. Cada cuenta consulta y modifica únicamente sus propios registros, incluidos calendario y análisis. No hay sincronización externa. El diagnóstico, reparto entre tres desarrolladores y plan de evolución están en [docs/EVOLUTION.md](docs/EVOLUTION.md).

## Instalación y ejecución

Se requiere Python 3.11 o superior. En PowerShell, abre la carpeta del proyecto. Comprueba primero el intérprete:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Abre `http://127.0.0.1:5000`; detén el servidor con Ctrl+C. En siguientes sesiones solo ejecuta el último comando. No es necesario activar el entorno ni cambiar la política de PowerShell. Si `python` no existe, instala Python 3.11 o superior antes de crear `.venv`.

`ModuleNotFoundError: No module named 'flask'` indica que el intérprete usado no encuentra Flask. Instala con el comando de `.venv` anterior y ejecuta con ese mismo Python; no uses un `pip` global. Puedes verificarlo con `.\.venv\Scripts\python.exe -m pip check`. En desarrollo, la clave se genera una sola vez en `instance/secret.key` (ignorado por Git); conserva ese archivo privado para mantener las sesiones entre reinicios.

La base de datos SQLite se crea automáticamente como `lifetrack.sqlite3`; no se versiona.

## Actualizar una instalación anterior

Detén las instancias anteriores antes de actualizar. El primer arranque agrega cuentas y propiedad sin borrar registros; antes de modificar una base antigua genera `lifetrack.sqlite3.backup-<fecha UTC>`. Si falla la migración, el arranque falla y revierte los cambios del esquema. No ejecutes simultáneamente varias instancias durante esta transición.

Los registros antiguos quedan sin propietario y no son visibles para cuentas nuevas. Si existen, el operador local debe verificar su titular, registrar esa cuenta y asignarlos explícitamente:

```powershell
.\.venv\Scripts\python.exe -m flask --app run:app assign-legacy --username USUARIO --confirm
```

Este comando asigna **todos** los registros sin propietario a la cuenta indicada. No lo uses para archivos con datos de personas distintas. Para restaurar una copia, detén el servidor y conserva primero el archivo actual; restaura la copia con el código anterior a la migración. Las copias contienen datos privados y deben conservarse o eliminarse según las necesidades del propietario.

## Pruebas

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Las pruebas emplean una base de datos SQLite temporal y aislada. Consulta el resultado real del comando en tu entorno; este repositorio no declara resultados no ejecutados.

Verificación de la etapa 1 (23/11/2026), en Windows con Python 3.11.9: `pip check` sin incompatibilidades, 40 pruebas Pytest aprobadas, compilación de Python sin errores y arranque de `run.py` confirmado en localhost. Las comprobaciones de apariencia (`node --test tests/appearance.test.cjs`, si dispones de Node) aprobaron 2 pruebas de cambio de tema y contraste. Se revisaron acceso/registro y navegación móvil a 390 y 320 píxeles; los gráficos con datos no se revisaron visualmente. Las pruebas cubren aislamiento, migración, copia/rollback, sesiones y carga única de Plotly. No se ha probado un despliegue público ni teléfonos físicos.

Entrega D2 (25/11/2026): 69 pruebas Python y 4 de JavaScript aprobadas. Se comprobó el recorrido de rutina/checklist/semana y los gráficos en navegador móvil con datos sintéticos aislados, sin agregarlos a la base normal. Consulta [D2_HANDOFF.md](docs/D2_HANDOFF.md) para los contratos y lo que continúa con D1/D3.

## Fórmulas y supuestos

- Tareas completadas: tareas cuyo estado actual es `completed`.
- Cumplimiento de tareas: `tareas completadas / total de tareas registradas × 100`.
- Días aplicables a un hábito: días desde su inicio hasta hoy (sin días futuros) que coincidan con su frecuencia.
- Cumplimiento de hábito: `check-ins completados / días aplicables × 100`. Un día aplicable sin registro cuenta como incumplimiento.
- Racha: número de días aplicables consecutivos completados. Los días no programados no rompen una racha; uno programado sin check-in sí.
- Progreso de objetivo: `(valor actual − valor inicial) / (valor objetivo − valor inicial) × 100`. La fórmula funciona con metas crecientes y decrecientes. Los objetivos con valor inicial igual al objetivo se rechazan.

Las recomendaciones aparecen únicamente cuando existe evidencia comparable. Una menor cantidad de tareas completadas no se presenta como una causa, solo como un cambio observado.

## Arquitectura

La fábrica de aplicación registra blueprints HTTP. Los modelos SQLAlchemy representan persistencia; los servicios validan y aplican reglas de negocio; `app/analytics` contiene transformaciones de datos y cálculos sin efectos de escritura; las plantillas solo presentan resultados.

| Criterio | Evidencia en el código |
| --- | --- |
| Paradigmas | Entidades y servicios orientados a objetos; métricas y transformaciones con funciones sin escritura. |
| Diseño | Application Factory, modelos, servicios, rutas, analítica, plantillas y pruebas separados. |
| Datos | DataFrames de Pandas, limpieza de fechas, agrupaciones y `numpy.mean` para métricas agregadas. |
| Resultados | Pytest, base aislada, estados vacíos y gráficos Plotly basados en persistencia. |
| Documentación | Este README y `docs/PROJECT_REPORT.md`. |
| Exposición | Fórmulas, flujo de datos, decisiones y limitaciones documentados. |

## Seguridad y limitaciones

Las mutaciones mediante formularios requieren token CSRF, la validación ocurre en el servidor y SQLAlchemy parametriza las consultas. La clave de sesión debe proporcionarse mediante `LIFETRACK_SECRET_KEY` fuera del código. La configuración por defecto existe solo para iniciar localmente y no debe usarse en producción.

Las contraseñas se almacenan con scrypt mediante Werkzeug (dependencia existente de Flask). Los intentos fallidos de acceso se limitan por dirección de origen a diez en quince minutos; los contadores expiran y se limpian al iniciar sesión. Cambiar la contraseña invalida las sesiones existentes. El borrado de cuenta requiere contraseña y confirmación, y elimina sus historiales; no purga copias del operador. No se guardan contraseñas ni datos de formularios en logs.

Para configurar un futuro despliegue: `LIFETRACK_ENV=production`, una `LIFETRACK_SECRET_KEY` privada de al menos 32 caracteres, HTTPS y un servidor WSGI adecuado. El arranque rechaza producción sin clave, con DEBUG o sin CSRF. Las cookies Secure requieren HTTPS. `run.py` es únicamente el servidor local de desarrollo; aún no se ha probado un despliegue público ni un limitador distribuido. No se configura un proxy de confianza automáticamente.

Hay cuestionario de rutina, checklist diaria y recordatorio dentro de Hoy. No hay notificaciones con la aplicación cerrada, PWA instalable ni planificación automática. Las fechas propuestas quedan registradas sin modificar el calendario original. Plotly y Bootstrap se solicitan desde CDN; la aplicación todavía requiere red para esos recursos. No se almacena información privada en un Service Worker.

## Fuentes técnicas

- [Flask documentation](https://flask.palletsprojects.com/)
- [SQLAlchemy ORM documentation](https://docs.sqlalchemy.org/)
- [pandas documentation](https://pandas.pydata.org/docs/)
- [NumPy documentation](https://numpy.org/doc/)
- [Plotly Python documentation](https://plotly.com/python/)
- [pytest documentation](https://docs.pytest.org/)
