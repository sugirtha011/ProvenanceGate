
from datetime import datetime, timezone

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from app import db


# ==========================================
# 1. USER MODEL
# ==========================================

class User(UserMixin, db.Model):

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)

    email = db.Column(
        db.String(150),
        unique=True,
        nullable=False
    )

    password_hash = db.Column(
        db.String(256),
        nullable=False
    )

    role = db.Column(
        db.String(20),
        default="user",
        nullable=False
    )

    api_key = db.Column(
        db.String(128),
        unique=True,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

    scans = db.relationship(
        "Scan",
        backref="user",
        lazy=True
    )

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


# ==========================================
# 2. SCAN MODEL
# ==========================================

class Scan(db.Model):

    __tablename__ = "scans"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )

    filename = db.Column(
        db.String(255),
        nullable=False
    )

    media_type = db.Column(
        db.String(50),
        nullable=False
    )

    file_size = db.Column(
        db.Integer,
        nullable=False
    )

    sha256 = db.Column(db.String(64))

    perceptual_hash = db.Column(db.String(128))

    automatic_decision = db.Column(db.String(20))

    final_decision = db.Column(db.String(20))

    provenance_score = db.Column(db.Float, default=0)

    rights_score = db.Column(db.Float, default=0)

    readiness_score = db.Column(db.Float, default=0)

    confidence = db.Column(db.Float, default=0)

    full_report = db.Column(db.Text)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )


# ==========================================
# 3. PROTECTED MATERIAL MODEL
# ==========================================

class ProtectedMaterial(db.Model):

    __tablename__ = "protected_materials"

    id = db.Column(db.Integer, primary_key=True)

    label = db.Column(
        db.String(255),
        nullable=False
    )

    sha256 = db.Column(db.String(64))

    perceptual_hash = db.Column(db.String(128))

    media_type = db.Column(db.String(50))

    # Trademark information
    registered_terms = db.Column(db.Text)

    category = db.Column(db.String(100))

    reference_status = db.Column(
        db.String(30),
        default="DEMO"
    )

    description = db.Column(db.Text)

    # Automatic brand discovery information
    source_urls = db.Column(db.Text)

    discovery_query = db.Column(db.String(255))

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )


# ==========================================
# 4. POLICY MODEL
# ==========================================

class PolicySetting(db.Model):

    __tablename__ = "policy_settings"

    id = db.Column(db.Integer, primary_key=True)

    strictness = db.Column(
        db.String(20),
        default="medium"
    )

    protected_words = db.Column(db.Text)

    allowed_extensions = db.Column(db.Text)

    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc)
    )


# ==========================================
# 5. CONTACT MESSAGE MODEL
# ==========================================

class ContactMessage(db.Model):

    __tablename__ = "contact_messages"

    id = db.Column(db.Integer, primary_key=True)

    name = db.Column(
        db.String(120),
        nullable=False
    )

    email = db.Column(
        db.String(150),
        nullable=False
    )

    message = db.Column(
        db.Text,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )


# ==========================================
# 6. AUDIT RECORD MODEL
# ==========================================

class AuditBlock(db.Model):

    __tablename__ = "audit_blocks"

    id = db.Column(db.Integer, primary_key=True)

    scan_id = db.Column(
        db.Integer,
        db.ForeignKey("scans.id"),
        nullable=True
    )

    previous_hash = db.Column(
        db.String(64),
        nullable=False
    )

    block_hash = db.Column(
        db.String(64),
        unique=True,
        nullable=False
    )

    record_data = db.Column(
        db.Text,
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc)
    )

    scan = db.relationship("Scan", backref="audit_records")
