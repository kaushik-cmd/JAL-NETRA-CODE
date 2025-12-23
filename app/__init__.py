from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_socketio import SocketIO
import logging
import os
from sqlalchemy import text

from dotenv import load_dotenv

# Load environment variables (.env first, then .env.local overrides if present)
# Resolve package root (one directory above this file)
PACKAGE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
load_dotenv(os.path.join(PACKAGE_ROOT, '.env'))
load_dotenv(os.path.join(PACKAGE_ROOT, '.env.local'), override=True)

# Initialize extensions
db = SQLAlchemy()
socketio = SocketIO(cors_allowed_origins="*", async_mode='threading')
login_manager = LoginManager()

@login_manager.user_loader
def load_user(user_id):
    from .models import User
    return User.query.get(int(user_id))

def create_app():
    app = Flask(__name__)
    
    # Configure logging first
    logging.basicConfig(
        level=getattr(logging, os.getenv('LOG_LEVEL', 'INFO')),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(os.getenv('LOG_FILE', 'app.log')),
            logging.StreamHandler()
        ]
    )
    logger = logging.getLogger(__name__)
    
    # Load configuration
    app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
    if not app.config['SECRET_KEY']:
        raise ValueError("No SECRET_KEY set in environment variables")
    
    # Database configuration
    # Allow overriding the full database URI via environment for easy local runs (e.g., sqlite)
    db_uri = os.getenv('SQLALCHEMY_DATABASE_URI')
    if not db_uri:
        db_user = os.getenv('DB_USER', 'postgres')
        db_password = os.getenv('DB_PASSWORD', 'root')
        db_host = os.getenv('DB_HOST', 'localhost')
        db_port = os.getenv('DB_PORT', '5432')
        db_name = os.getenv('DB_NAME', 'drone_surveillance')
        db_uri = f"postgresql://{db_user}:{db_password}@{db_host}:{db_port}/{db_name}"

    try:
        app.config['SQLALCHEMY_DATABASE_URI'] = db_uri
        app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

        # Database connection pooling settings (only meaningful for some DB backends)
        app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
            'pool_size': int(os.getenv('DB_POOL_SIZE', '10')),
            'max_overflow': int(os.getenv('DB_MAX_OVERFLOW', '20')),
            'pool_timeout': 30,
            'pool_recycle': 1800,
        }
    except Exception as e:
        logger.error(f"Error configuring database: {str(e)}")
        raise
    
    # Initialize extensions with app context
    with app.app_context():
        db.init_app(app)
        socketio.init_app(app)
        login_manager.init_app(app)
        login_manager.login_view = 'auth.login'
        
        # Import parts of our application
        from .models import User
        from .routes import main, auth
        
        try:
            # Test database connection
            logger.info("Testing database connection...")
            db.session.execute(text('SELECT 1'))
            db.session.commit()
            logger.info("Database connection successful")
            
            # Create tables
            logger.info("Creating database tables...")
            db.create_all()
            logger.info("Database tables created successfully")
            
            # Register blueprints
            app.register_blueprint(main.bp)
            app.register_blueprint(auth.bp)
            
            # Create admin user if it doesn't exist
            admin_username = os.getenv('ADMIN_USERNAME', 'admin')
            if not User.query.filter_by(username=admin_username).first():
                admin = User(username=admin_username)
                admin.set_password(os.getenv('ADMIN_PASSWORD', 'admin'))
                db.session.add(admin)
                db.session.commit()
                logger.info(f"Admin user '{admin_username}' created successfully")
                
        except Exception as e:
            logger.error(f"Error during database initialization: {str(e)}")
            raise
    
    return app 