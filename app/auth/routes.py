
import secrets

from flask import (
    Blueprint,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from flask_login import (
    login_user,
    logout_user,
    login_required,
    current_user
)

from app import db
from app.models import User


auth = Blueprint("auth", __name__)


# ==========================================
# ROLE-BASED DASHBOARD REDIRECTION
# ==========================================

def get_dashboard_url(user):

    if user.role == "owner":
        return url_for("owner.dashboard")

    return url_for("dashboard.index")


# ==========================================
# REGISTER
# ==========================================

@auth.route("/register", methods=["GET", "POST"])
def register():

    if current_user.is_authenticated:
        return redirect(get_dashboard_url(current_user))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not email or not password or not confirm_password:
            flash("Please fill in all fields.", "error")

        elif "@" not in email or "." not in email.split("@")[-1]:
            flash("Please enter a valid email address.", "error")

        elif len(password) < 8:
            flash("Password must contain at least 8 characters.", "error")

        elif password != confirm_password:
            flash("Passwords do not match.", "error")

        elif User.query.filter_by(email=email).first():
            flash("An account with this email already exists.", "error")

        else:

            user = User(
                email=email,
                role="user",
                api_key=secrets.token_urlsafe(32)
            )

            user.set_password(password)

            db.session.add(user)
            db.session.commit()

            flash("Account created successfully. Please sign in.", "success")

            return redirect(url_for("auth.login"))

    return render_template("register.html")


# ==========================================
# LOGIN
# ==========================================

@auth.route("/login", methods=["GET", "POST"])
def login():

    if current_user.is_authenticated:
        return redirect(get_dashboard_url(current_user))

    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and user.check_password(password):

            login_user(user)

            flash("Welcome back!", "success")

            return redirect(get_dashboard_url(user))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


# ==========================================
# LOGOUT
# ==========================================

@auth.route("/logout")
@login_required
def logout():

    logout_user()

    flash("You have been signed out.", "success")

    return redirect(url_for("auth.login"))
