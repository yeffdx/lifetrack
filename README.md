# LifeTrack

LifeTrack es una aplicación web local para organizar tareas, hábitos y objetivos medibles. En **Hoy** puedes indicar cuánto tiempo tienes libre, descontar compromisos y descansos y ver qué actividad cabe en cada intervalo. Si confirmas una franja semanal en **Rutina**, la aplicación la reutiliza los días que elijas. El calendario, la revisión semanal y los gráficos se basan en los registros de tu cuenta.

## Tecnologías

Python, Flask y Jinja para la aplicación, SQLAlchemy y SQLite para la persistencia, Pandas y NumPy para el análisis, y Bootstrap, JavaScript y Plotly para la interfaz. Bootstrap y los gráficos de Plotly cargan recursos desde Internet.

## Instalar en Windows con Visual Studio Code

1. Instala Python 3.11 y Visual Studio Code.
2. En Visual Studio Code, abre la carpeta que contiene `run.py` y `requirements.txt`.
3. Abre una terminal de PowerShell desde **Terminal → Nuevo terminal**. Crea el entorno e instala las dependencias.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Ejecutar

Para usar tu propia cuenta, ejecuta el siguiente comando en la carpeta del proyecto. Abre [LifeTrack local](http://127.0.0.1:5000), elige **Crear cuenta** e indica tus preferencias. SQLite conserva los registros en `lifetrack.sqlite3`. Puedes detener el servidor con `Ctrl+C`.

```powershell
.\.venv\Scripts\python.exe run.py
```

### Cuenta de prueba con datos

Desde la misma carpeta, ejecuta este comando para abrir la demostración. Puede funcionar en una segunda terminal mientras usas tu cuenta habitual.

```powershell
.\.venv\Scripts\python.exe -m flask --app app.demo:create_demo_app run --port 5001
```

| Acceso | Valor |
| --- | --- |
| Dirección | [Abrir la demostración](http://127.0.0.1:5001) |
| Usuario | `demo` |
| Contraseña | `LifeTrack-demo-2026!` |

La demo comienza el **23 de noviembre de 2026 a las 09:00**, hora de Lima, con tareas, un hábito, un objetivo, revisiones y franjas de ejemplo. En **Hoy**, prueba a añadir un compromiso y observa cómo cambian los ratos libres. Abre **Reloj de prueba** para adelantar la hora, cambiar de día o volver a la hora real. Solo la cuenta de ejemplo tiene este control. La fecha de consulta y las nuevas acciones siguen el reloj elegido. Los cambios que guardes se conservan entre arranques en `instance/demo/lifetrack-demo.sqlite3`.

## Estructura

```text
app/
  __init__.py    Fábrica de la aplicación Flask
  analytics/     Métricas, intervalos y recomendaciones
  models/        Entidades de SQLAlchemy
  routes/        Rutas de cuenta, agenda y seguimiento
  services/      Validación y reglas de negocio
  static/        Estilos y JavaScript
  templates/     Vistas Jinja
  clock.py       Fecha y hora de planificación por cuenta
  demo.py        Fábrica de la demostración y datos de ejemplo
  migrations.py  Actualización del esquema SQLite
docs/            Documentación técnica
instance/        Configuración local y base de la demo
tests/           Pruebas de Python y JavaScript
requirements.txt Dependencias de Python
run.py           Inicio de la aplicación local
```
