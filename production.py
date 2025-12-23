import eventlet
eventlet.monkey_patch()

import os
import logging
from app import create_app, socketio
from app.camera import Camera

# Configure logging for production
logging.basicConfig(level=logging.INFO,
                   format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
                   handlers=[
                       logging.FileHandler('prod.log'),
                       logging.StreamHandler()
                   ])
logger = logging.getLogger(__name__)

def main():
    # Force production settings
    os.environ['FLASK_ENV'] = 'production'
    os.environ['DEBUG'] = 'false'
    
    app = create_app()
    
    # Initialize camera
    camera = Camera()
    logger.info("Initializing camera for production...")
    if not camera.initialize(app=app):
        logger.warning("Camera failed to initialize. Service will run without camera feed.")
    else:
        camera.start()
        logger.info("Camera started successfully.")

    port = int(os.environ.get('PORT', 5000))
    logger.info(f"Starting production server on http://0.0.0.0:{port}")
    
    try:
        # socketio.run with eventlet installed and debug=False is production-ready
        socketio.run(app, host='0.0.0.0', port=port, debug=False, use_reloader=False)
    except Exception as e:
        logger.error(f"Server crashed: {e}")
    finally:
        logger.info("Shutting down production server...")
        if camera:
            camera.stop()

if __name__ == '__main__':
    main()
