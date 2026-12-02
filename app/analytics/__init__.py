"""Las páginas sin gráficos no necesitan cargar pandas ni NumPy."""


def dashboard_metrics(tasks, habits, goals):
    from .dashboard import dashboard_metrics as summarize

    return summarize(tasks, habits, goals)


def build_analysis(tasks, habits, goals):
    from .metrics import build_analysis as analyze

    return analyze(tasks, habits, goals)

__all__ = ["build_analysis", "dashboard_metrics"]
