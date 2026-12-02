from flask import (
    Blueprint, flash, g, redirect, render_template, request, session, url_for,
)

from app.csrf import require_csrf
from app.services.auth import AuthService, FOCUS_OPTIONS, REST_OPTIONS
from app.services.validation import ValidationError

auth_bp = Blueprint("auth", __name__, url_prefix="/auth")


@auth_bp.context_processor
def focus_options():
    return {"focus_options": FOCUS_OPTIONS, "rest_options": REST_OPTIONS}


def _start_session(user):
    session.clear()
    session.permanent = True
    session["user_id"] = user.id
    session["session_version"] = user.session_version


@auth_bp.get("/register")
def register():
    if g.user:
        return redirect(url_for("main.dashboard"))
    return render_template("auth/register.html")


@auth_bp.post("/register", endpoint="register_submit")
@require_csrf
def register_submit():
    try:
        user = AuthService.register(request.form)
    except ValidationError as exc:
        flash(str(exc), "error")
        return render_template("auth/register.html"), 400
    _start_session(user)
    return redirect(url_for("main.dashboard"))


@auth_bp.get("/login")
def login():
    if g.user:
        return redirect(url_for("main.dashboard"))
    return render_template("auth/login.html")


@auth_bp.post("/login", endpoint="login_submit")
@require_csrf
def login_submit():
    try:
        user = AuthService.authenticate(
            request.form.get("username", ""), request.form.get("password", ""),
            request.remote_addr,
        )
    except ValidationError as exc:
        flash(str(exc), "error")
        return render_template("auth/login.html"), 400
    _start_session(user)
    return redirect(url_for("main.dashboard"))


@auth_bp.post("/logout")
@require_csrf
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


@auth_bp.route("/account", methods=["GET", "POST"])
def account():
    if request.method == "POST":
        return _change_password()
    return render_template("auth/account.html")


@auth_bp.post("/account/preferences")
@require_csrf
def save_preferences():
    try:
        AuthService.update_focus(g.user, request.form)
    except ValidationError as exc:
        flash(str(exc), "error")
        return render_template("auth/account.html"), 400
    flash("Preferencias de tiempo libre guardadas.", "success")
    return redirect(url_for("auth.account", _anchor="enfoque"))


@require_csrf
def _change_password():
    try:
        AuthService.change_password(g.user, request.form)
    except ValidationError as exc:
        flash(str(exc), "error")
        return render_template("auth/account.html"), 400
    session.clear()
    flash("Contraseña actualizada. Inicia sesión de nuevo.", "success")
    return redirect(url_for("auth.login"))


@auth_bp.post("/account/delete")
@require_csrf
def delete_account():
    try:
        if request.form.get("confirm") != "delete":
            raise ValidationError("Confirma que deseas eliminar tu cuenta y sus datos.")
        AuthService.delete_account(g.user, request.form.get("current_password", ""))
    except ValidationError as exc:
        flash(str(exc), "error")
        return render_template("auth/account.html"), 400
    session.clear()
    flash("Tu cuenta y sus registros se han eliminado.", "success")
    return redirect(url_for("auth.login"))
