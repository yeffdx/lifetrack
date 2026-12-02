from flask import Blueprint, render_template
from sqlalchemy.orm import selectinload

from app.analytics import build_analysis
from app.extensions import db
from app.models import Goal, Habit, Task
from app.security import owned_query

analysis_bp = Blueprint("analysis", __name__)


def _chart(figure) -> str:
    figure.update_layout(
        template="plotly_white", margin=dict(l=35, r=20, t=40, b=35), height=290,
        colorway=["#33869a", "#b8792a", "#9970d3", "#bc6479"],
    )
    return figure.to_html(
        full_html=False, include_plotlyjs=False, config={"displayModeBar": False}
    )


def _series_chart(rows, x_key, y_key, name, line=False):
    if not rows:
        return ""
    import plotly.graph_objects as go

    values = {
        "x": [row[x_key] for row in rows],
        "y": [row[y_key] for row in rows], "name": name,
    }
    trace = go.Scatter(**values, mode="lines+markers") if line else go.Bar(**values)
    figure = go.Figure(trace)
    # Las fechas aquí son días/períodos, no instantes con milisegundos.
    figure.update_xaxes(type="category", automargin=True)
    if y_key == "percent":
        figure.update_yaxes(range=[0, 100], ticksuffix="%")
    elif y_key == "count":
        figure.update_yaxes(
            rangemode="tozero", tickformat=",d",
            dtick=1 if max(values["y"]) <= 10 else None,
        )
    return _chart(figure)


@analysis_bp.get("/")
def index():
    analysis = build_analysis(
        list(db.session.scalars(owned_query(Task))),
        list(db.session.scalars(
            owned_query(Habit).options(selectinload(Habit.checkins))
        )),
        list(db.session.scalars(
            owned_query(Goal).options(selectinload(Goal.updates))
        )),
    )
    charts = {
        "tasks": _series_chart(
            analysis["task_completion"], "date", "count", "Tareas", line=True
        ),
        "weekly": _series_chart(
            analysis["weekly_completion"], "period", "count", "Semanal"
        ),
        "monthly": _series_chart(
            analysis["monthly_completion"], "period", "count", "Mensual"
        ),
        "activity": _series_chart(analysis["activity"], "day", "count", "Finalizadas"),
        "habits": _series_chart(
            analysis["habits"], "name", "percent", "Cumplimiento (%)"
        ),
    }
    charts["goals"] = ""
    if analysis["goals"]:
        import plotly.graph_objects as go

        goal_figure = go.Figure([go.Scatter(
            x=goal["dates"], y=goal["values"], mode="lines+markers",
            name=f"{goal['name']} ({goal['unit']})",
        ) for goal in analysis["goals"]])
        charts["goals"] = _chart(goal_figure)
    plotly_url = None
    if any(charts.values()):
        from plotly.offline import get_plotlyjs_version

        plotly_url = f"https://cdn.plot.ly/plotly-{get_plotlyjs_version()}.min.js"
    return render_template(
        "analysis.html", analysis=analysis, charts=charts,
        plotly_url=plotly_url,
    )
