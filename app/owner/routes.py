
import hashlib
import mimetypes
import os

from flask import (
    Blueprint,
    current_app,
    render_template,
    request,
    redirect,
    url_for,
    flash
)

from flask_login import login_required, current_user

from app import db
from app.models import ProtectedMaterial, User, Scan
from app.analysis.rights_checker import calculate_perceptual_hash


owner = Blueprint("owner", __name__, url_prefix="/owner")


# ==========================================
# DEFAULT BULK BRAND DATABASE
# ==========================================

DEFAULT_BRANDS = [

    # Tamil Nadu Hotels and Restaurants
    ("Annapoorna", "Hotel & Restaurant", "ANNAPOORNA, SRI ANNAPOORNA"),
    ("A2B", "Hotel & Restaurant", "A2B, ADYAR ANANDA BHAVAN"),
    ("Sangeetha", "Hotel & Restaurant", "SANGEETHA"),
    ("Saravana Bhavan", "Hotel & Restaurant", "SARAVANA BHAVAN"),
    ("Murugan Idli Shop", "Hotel & Restaurant", "MURUGAN IDLI SHOP"),
    ("Dindigul Thalappakatti", "Hotel & Restaurant", "THALAPPAKATTI, DINDIGUL THALAPPAKATTI"),
    ("Junior Kuppanna", "Hotel & Restaurant", "JUNIOR KUPPANNA"),
    ("Buhari", "Hotel & Restaurant", "BUHARI"),
    ("SS Hyderabad Biryani", "Hotel & Restaurant", "SS HYDERABAD BIRYANI"),
    ("Hotel Saravana", "Hotel & Restaurant", "HOTEL SARAVANA"),
    ("Hot Chips", "Hotel & Restaurant", "HOT CHIPS"),
    ("Madras Coffee House", "Hotel & Restaurant", "MADRAS COFFEE HOUSE"),

    # Indian Food and Beverage
    ("Amul", "Food & Beverage", "AMUL"),
    ("Mother Dairy", "Food & Beverage", "MOTHER DAIRY"),
    ("Britannia", "Food & Beverage", "BRITANNIA"),
    ("Parle", "Food & Beverage", "PARLE, PARLE-G"),
    ("Haldirams", "Food & Beverage", "HALDIRAMS"),
    ("ITC", "Food & Beverage", "ITC"),
    ("Tata Consumer", "Food & Beverage", "TATA CONSUMER"),
    ("Paper Boat", "Food & Beverage", "PAPER BOAT"),
    ("MTR", "Food & Beverage", "MTR"),
    ("Aavin", "Food & Beverage", "AAVIN"),
    ("Nandini", "Food & Beverage", "NANDINI"),

    # International Food Chains
    ("KFC", "Restaurant", "KFC, KENTUCKY FRIED CHICKEN"),
    ("McDonald's", "Restaurant", "MCDONALDS, MCDONALD'S"),
    ("Domino's", "Restaurant", "DOMINOS, DOMINO'S"),
    ("Pizza Hut", "Restaurant", "PIZZA HUT"),
    ("Subway", "Restaurant", "SUBWAY"),
    ("Burger King", "Restaurant", "BURGER KING"),
    ("Starbucks", "Restaurant", "STARBUCKS"),
    ("Dunkin", "Restaurant", "DUNKIN, DUNKIN DONUTS"),
    ("Coca-Cola", "Beverage", "COCA-COLA, COKE"),
    ("Pepsi", "Beverage", "PEPSI, PEPSI-COLA"),
    ("Nestle", "Food & Beverage", "NESTLE, NESCAFE, MAGGI"),

    # Indian Business Brands
    ("Tata", "Conglomerate", "TATA"),
    ("Reliance", "Conglomerate", "RELIANCE"),
    ("Jio", "Telecom", "JIO, RELIANCE JIO"),
    ("Airtel", "Telecom", "AIRTEL, BHARTI AIRTEL"),
    ("Adani", "Conglomerate", "ADANI"),
    ("Infosys", "Technology", "INFOSYS"),
    ("Wipro", "Technology", "WIPRO"),
    ("HCL", "Technology", "HCL"),
    ("Flipkart", "E-commerce", "FLIPKART"),
    ("Myntra", "E-commerce", "MYNTRA"),

    # International Technology
    ("Google", "Technology", "GOOGLE, GOOGLE PIXEL"),
    ("Microsoft", "Technology", "MICROSOFT, WINDOWS"),
    ("Samsung", "Electronics", "SAMSUNG, GALAXY"),
    ("Apple", "Technology", "APPLE, IPHONE"),
    ("Amazon", "E-commerce", "AMAZON, AMAZON PRIME"),
    ("Sony", "Electronics", "SONY, PLAYSTATION"),
    ("Intel", "Technology", "INTEL"),
    ("Dell", "Technology", "DELL"),
    ("HP", "Technology", "HP, HEWLETT PACKARD"),
    ("Lenovo", "Technology", "LENOVO"),
    ("Netflix", "Entertainment", "NETFLIX"),

    # Fashion and Sportswear
    ("Nike", "Sportswear", "NIKE, JUST DO IT"),
    ("Adidas", "Sportswear", "ADIDAS, IMPOSSIBLE IS NOTHING"),
    ("Puma", "Sportswear", "PUMA, FOREVER FASTER"),
    ("Zara", "Fashion", "ZARA"),
    ("H&M", "Fashion", "H&M, H AND M"),
    ("Levi's", "Fashion", "LEVIS, LEVI'S"),
    ("Patanjali", "Consumer Goods", "PATANJALI"),
]


# ==========================================
# AUTOMATIC BRAND SEEDING
# ==========================================

def seed_default_brands():

    existing_labels = {
        label.lower()
        for label, in db.session.query(
            ProtectedMaterial.label
        ).filter(
            ProtectedMaterial.media_type == "trademark"
        ).all()
        if label
    }

    added_count = 0

    try:

        for label, category, terms in DEFAULT_BRANDS:

            if label.lower() in existing_labels:
                continue

            material = ProtectedMaterial(
                label=label,
                registered_terms=terms,
                category=category,
                reference_status="DEMO",
                description=(
                    "Preloaded demo brand record for "
                    "automated text screening."
                ),
                media_type="trademark"
            )

            db.session.add(material)

            existing_labels.add(label.lower())
            added_count += 1

        if added_count:
            db.session.commit()

        return added_count

    except Exception:

        db.session.rollback()

        current_app.logger.exception(
            "Bulk brand seeding failed."
        )

        raise


# ==========================================
# OWNER ACCESS CHECK
# ==========================================

@owner.before_request
@login_required
def owner_access():

    if current_user.role != "owner":

        flash(
            "Access denied. Owner permission is required.",
            "error"
        )

        return redirect(url_for("dashboard.index"))


# ==========================================
# PROTECTED MATERIAL REGISTRY
# ==========================================

@owner.route("/protected-materials", methods=["GET", "POST"])
def protected_materials():

    if request.method == "POST":

        label = request.form.get("label", "").strip()
        uploaded_file = request.files.get("protected_file")

        if not label:

            flash("Please enter a material name.", "error")

            return redirect(url_for("owner.protected_materials"))

        if not uploaded_file or not uploaded_file.filename:

            flash("Please select a file.", "error")

            return redirect(url_for("owner.protected_materials"))

        filename = os.path.basename(uploaded_file.filename)

        extension = os.path.splitext(filename)[1].lower().lstrip(".")

        allowed_extensions = current_app.config["ALLOWED_EXTENSIONS"]

        if not filename or extension not in allowed_extensions:

            flash("Unsupported file format.", "error")

            return redirect(url_for("owner.protected_materials"))

        file_data = uploaded_file.read()

        if not file_data:

            flash("The selected file is empty.", "error")

            return redirect(url_for("owner.protected_materials"))

        sha256_hash = hashlib.sha256(file_data).hexdigest()

        perceptual_hash = calculate_perceptual_hash(file_data)

        media_type = (
            mimetypes.guess_type(filename)[0]
            or "application/octet-stream"
        )

        existing = ProtectedMaterial.query.filter_by(
            sha256=sha256_hash
        ).first()

        if existing:

            if not existing.perceptual_hash and perceptual_hash:

                existing.perceptual_hash = perceptual_hash

                db.session.commit()

                flash(
                    "Existing protected material updated with perceptual hash.",
                    "success"
                )

            else:

                flash(
                    "This exact file is already registered.",
                    "error"
                )

            return redirect(url_for("owner.protected_materials"))

        material = ProtectedMaterial(
            label=label,
            sha256=sha256_hash,
            perceptual_hash=perceptual_hash,
            media_type=media_type
        )

        try:

            db.session.add(material)
            db.session.commit()

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Failed to register protected material."
            )

            flash(
                "Could not register the protected material.",
                "error"
            )

            return redirect(url_for("owner.protected_materials"))

        flash(
            "Protected material registered successfully.",
            "success"
        )

        return redirect(url_for("owner.protected_materials"))

    materials = ProtectedMaterial.query.order_by(
        ProtectedMaterial.created_at.desc()
    ).all()

    return render_template(
        "protected_materials.html",
        materials=materials
    )


# ==========================================
# OWNER DASHBOARD
# ==========================================

@owner.route("/dashboard")
def dashboard():

    total_users = User.query.count()

    total_scans = Scan.query.count()

    accept_count = Scan.query.filter(
        Scan.final_decision.in_(["GO", "ACCEPT"])
    ).count()

    flag_count = Scan.query.filter_by(
        final_decision="FLAG"
    ).count()

    block_count = Scan.query.filter_by(
        final_decision="BLOCK"
    ).count()

    recent_scans = Scan.query.order_by(
        Scan.created_at.desc()
    ).limit(10).all()

    return render_template(
        "owner_dashboard.html",
        total_users=total_users,
        total_scans=total_scans,
        accept_count=accept_count,
        go_count=accept_count,
        flag_count=flag_count,
        block_count=block_count,
        recent_scans=recent_scans
    )


# ==========================================
# TRADEMARK REGISTRY
# ==========================================

@owner.route("/trademarks", methods=["GET", "POST"])
def trademarks():

    if request.method == "POST":

        label = request.form.get("label", "").strip()

        registered_terms = request.form.get(
            "registered_terms", ""
        ).strip()

        category = request.form.get(
            "category", ""
        ).strip()

        # New manual entries default to DEMO.
        # Only evidence-backed records should be VERIFIED.
        reference_status = request.form.get(
            "reference_status", "DEMO"
        ).strip().upper()

        description = request.form.get(
            "description", ""
        ).strip()

        if not label or not registered_terms or not category:

            flash(
                "Brand name, registered terms and category are required.",
                "error"
            )

            return redirect(url_for("owner.trademarks"))

        if reference_status not in {"DEMO", "VERIFIED"}:

            flash("Invalid reference status.", "error")

            return redirect(url_for("owner.trademarks"))

        existing = ProtectedMaterial.query.filter(
            db.func.lower(ProtectedMaterial.label) == label.lower(),
            ProtectedMaterial.media_type == "trademark"
        ).first()

        if existing:

            flash(
                "This brand is already registered.",
                "error"
            )

            return redirect(url_for("owner.trademarks"))

        material = ProtectedMaterial(
            label=label,
            registered_terms=registered_terms,
            category=category,
            reference_status=reference_status,
            description=description,
            media_type="trademark"
        )

        try:

            db.session.add(material)
            db.session.commit()

            flash(
                "Trademark registered successfully.",
                "success"
            )

        except Exception:

            db.session.rollback()

            current_app.logger.exception(
                "Trademark registration failed."
            )

            flash(
                "Could not register trademark.",
                "error"
            )

        return redirect(url_for("owner.trademarks"))

    # Automatically add missing default brands.
    added_count = seed_default_brands()

    if added_count:

        flash(
            f"{added_count} default brands added successfully.",
            "success"
        )

    trademark_records = ProtectedMaterial.query.filter_by(
        media_type="trademark"
    ).order_by(
        ProtectedMaterial.created_at.desc()
    ).all()

    return render_template(
        "trademark_registry.html",
        trademarks=trademark_records
    )


# ==========================================
# USER MANAGEMENT
# ==========================================

@owner.route("/users")
def users():

    all_users = User.query.order_by(
        User.created_at.desc()
    ).all()

    user_data = []

    for user in all_users:

        total_scans = Scan.query.filter_by(
            user_id=user.id
        ).count()

        accept_count = Scan.query.filter(
            Scan.user_id == user.id,
            Scan.final_decision.in_(["GO", "ACCEPT"])
        ).count()

        flag_count = Scan.query.filter_by(
            user_id=user.id,
            final_decision="FLAG"
        ).count()

        block_count = Scan.query.filter_by(
            user_id=user.id,
            final_decision="BLOCK"
        ).count()

        user_data.append({
            "user": user,
            "total_scans": total_scans,
            "go_count": accept_count,
            "accept_count": accept_count,
            "flag_count": flag_count,
            "block_count": block_count
        })

    return render_template(
        "owner_users.html",
        user_data=user_data
    )


# ==========================================
# ALL USER SUBMISSIONS
# ==========================================

@owner.route("/submissions")
def submissions():

    all_scans = Scan.query.order_by(
        Scan.created_at.desc()
    ).all()

    return render_template(
        "owner_submissions.html",
        scans=all_scans
    )
