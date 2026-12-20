
from flask import Blueprint, render_template
from flask_login import login_required, current_user

from app.models import Scan

dashboard = Blueprint("dashboard", __name__)


@dashboard.route("/dashboard")
@login_required
def index():

    # TOTAL SCANS
    total_scans = Scan.query.filter_by(
        user_id=current_user.id
    ).count()

    # APPROVED SCANS (GO / ACCEPT)
    go_count = Scan.query.filter(
        Scan.user_id == current_user.id,
        Scan.final_decision.in_(["GO", "ACCEPT"])
    ).count()

    # FLAGGED SCANS
    flag_count = Scan.query.filter_by(
        user_id=current_user.id,
        final_decision="FLAG"
    ).count()

    # BLOCKED SCANS
    block_count = Scan.query.filter_by(
        user_id=current_user.id,
        final_decision="BLOCK"
    ).count()

    # LAST SCAN INFORMATION
    last_scan = (
        Scan.query
        .filter_by(user_id=current_user.id)
        .order_by(Scan.created_at.desc())
        .first()
    )

    return render_template(
        "dashboard.html",
        total_scans=total_scans,
        go_count=go_count,
        flag_count=flag_count,
        block_count=block_count,
        last_scan=last_scan
    )


@dashboard.route("/history")
@login_required
def history():

    scans = (
        Scan.query
        .filter_by(user_id=current_user.id)
        .order_by(Scan.created_at.desc())
        .all()
    )

    return render_template(
        "history.html",
        scans=scans
    )
