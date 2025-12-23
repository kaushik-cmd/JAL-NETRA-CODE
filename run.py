from app import create_app, socketio, db
from app.camera import Camera
import logging
from sqlalchemy import text
import os

logger = logging.getLogger(__name__)

def test_db_connection(app):
    """Test database connection and tables"""
    try:
        with app.app_context():
            # Try to query the database using proper SQLAlchemy syntax
            db.session.execute(text('SELECT 1'))
            db.session.commit()
            logger.info("Database connection successful")
            return True
    except Exception as e:
        logger.error(f"Database connection failed: {str(e)}")
        return False

if __name__ == '__main__':
    try:
        # Create Flask application
        app = create_app()
        
        # Test database connection
        if not test_db_connection(app):
            logger.error("Failed to connect to database. Please check your database configuration.")
            exit(1)
        
        # Initialize and start camera with app context
        logger.info("Initializing camera...")
        camera = Camera()
        if not camera.initialize(app=app):
            logger.warning("Failed to initialize camera. Application will start without camera.")
            # Continue running without camera
            # exit(1)
        
        camera.start()
        logger.info("Camera started successfully")
        
        # Get port from environment or use default
        port = int(os.getenv('PORT', 5000))
        
        # Run the application with SocketIO support
        logger.info(f"Starting the application on port {port}...")
        logger.info(f"You can access the web interface at:")
        logger.info(f"  - Local: http://localhost:{port}")
        logger.info(f"  - Network: http://your_ip_address:{port}")
        
        socketio.run(app, 
                    host='0.0.0.0',
                    port=port,
                    debug=app.config['DEBUG'],
                    allow_unsafe_werkzeug=True)
    except Exception as e:
        logger.error(f"Error starting application: {e}")
    finally:
        logger.info("Shutting down application...")
        if 'camera' in locals():
            camera.stop() 