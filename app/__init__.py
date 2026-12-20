
import os

from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_wtf.csrf import CSRFProtect

from config import Config

db = SQLAlchemy()
login_manager = LoginManager()
csrf = CSRFProtect()


@login_manager.user_loader
def load_user(user_id):
    from app.models import User
    return db.session.get(User, int(user_id))


def create_app():

    app = Flask(__name__)

    app.config.from_object(Config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to continue."

    # Register authentication blueprint
    from app.auth.routes import auth
    app.register_blueprint(auth)
    from app.dashboard.routes import dashboard
    app.register_blueprint(dashboard)
    
    from app.analysis.routes import analysis
    app.register_blueprint(analysis)
    # Register owner blueprint
    from app.owner.routes import owner
    app.register_blueprint(owner)
 

    # Create database tables
    with app.app_context():
        from app import models
        db.create_all()

    return app
