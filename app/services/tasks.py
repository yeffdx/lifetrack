from app.clock import utc_now
from app.extensions import db
from app.models import Task, TaskEvent
from app.security import assert_owner, current_user_id, owned_query
from .validation import ValidationError, estimated_minutes, optional_date, required_text


class TaskService:
    priorities = {"low", "medium", "high"}

    @staticmethod
    def list_tasks(search: str = "", status: str = "") -> list[Task]:
        statement = owned_query(Task).order_by(
            Task.status, Task.due_date.is_(None), Task.due_date, Task.created_at.desc()
        )
        if search.strip():
            statement = statement.where(Task.title.ilike(f"%{search.strip()}%"))
        if status in {"pending", "completed"}:
            statement = statement.where(Task.status == status)
        return list(db.session.scalars(statement))

    @staticmethod
    def create(data: dict) -> Task:
        priority = data.get("priority", "medium")
        if priority not in TaskService.priorities:
            raise ValidationError("La prioridad no es válida.")
        task = Task(
            user_id=current_user_id(),
            title=required_text(data.get("title"), "El título", 160),
            description=(data.get("description") or "").strip() or None,
            priority=priority,
            estimated_minutes=estimated_minutes(data.get("estimated_minutes")),
            due_date=optional_date(data.get("due_date"), "La fecha de vencimiento"),
        )
        db.session.add(task)
        db.session.commit()
        return task

    @staticmethod
    def update(task: Task, data: dict) -> Task:
        assert_owner(task)
        priority = data.get("priority", "medium")
        if priority not in TaskService.priorities:
            raise ValidationError("La prioridad no es válida.")
        task.title = required_text(data.get("title"), "El título", 160)
        task.description = (data.get("description") or "").strip() or None
        task.priority = priority
        if "estimated_minutes" in data:
            task.estimated_minutes = estimated_minutes(data["estimated_minutes"])
        task.due_date = optional_date(data.get("due_date"), "La fecha de vencimiento")
        db.session.commit()
        return task

    @staticmethod
    def toggle_completion(task: Task) -> Task:
        return TaskService.set_completion(task, task.status != "completed")

    @staticmethod
    def set_completion(task: Task, completed: bool, commit: bool = True) -> Task:
        assert_owner(task)
        if (task.status == "completed") == completed:
            return task
        instant = utc_now().replace(tzinfo=None)
        if not completed:
            task.status, task.completed_at, event = "pending", None, "reopened"
        else:
            task.status, task.completed_at, event = "completed", instant, "completed"
        db.session.add(TaskEvent(task=task, event_type=event, occurred_at=instant))
        if commit:
            db.session.commit()
        return task

    @staticmethod
    def delete(task: Task) -> None:
        assert_owner(task)
        db.session.delete(task)
        db.session.commit()
