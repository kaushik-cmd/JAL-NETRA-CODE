import os
from datetime import datetime, date, timedelta
from flask import Flask, render_template, request, redirect, url_for, Response, flash, jsonify
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user, current_user
from flask_socketio import SocketIO, emit
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import cv2
import numpy as np
from threading import Thread, Lock
import json
import logging
import sys
from sqlalchemy import desc, create_engine
from sqlalchemy.pool import QueuePool
from werkzeug.utils import secure_filename
import jwt
from functools import wraps
import secrets
from dotenv import load_dotenv
from pathlib import Path
import time

# Load environment variables
load_dotenv()

# Add parent directory to path to import config
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.config import DB_CONFIG

# Initialize Flask app
app = Flask(__name__)

# Security Configuration
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY')
app.config['JWT_SECRET_KEY'] = os.getenv('JWT_SECRET_KEY')

if not app.config['SECRET_KEY'] or not app.config['JWT_SECRET_KEY']:
    raise ValueError("Security keys not set in environment variables!")

# Token Configuration
app.config['JWT_ACCESS_TOKEN_EXPIRES'] = timedelta(minutes=30)
app.config['JWT_REFRESH_TOKEN_EXPIRES'] = timedelta(days=7)

# Configure database URI with connection pooling and SSL
db_uri = f"postgresql://{DB_CONFIG['user']}:{DB_CONFIG['password']}@{DB_CONFIG['host']}:{DB_CONFIG['port']}/{DB_CONFIG['dbname']}"
app.config['SQLALCHEMY_DATABASE_URI'] = db_uri
app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
    'pool_size': int(os.getenv('DB_POOL_SIZE', 10)),
    'max_overflow': int(os.getenv('DB_MAX_OVERFLOW', 20)),
    'pool_timeout': 30,
    'pool_recycle': 1800,
    'connect_args': {
        'sslmode': os.getenv('DB_SSL_MODE', 'require')
    }
}
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Configure logging
log_file = os.getenv('LOG_FILE', 'maritime_surveillance.log')
logging.basicConfig(
    level=getattr(logging, os.getenv('LOG_LEVEL', 'INFO')),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler(log_file),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# Initialize extensions with error handling
try:
    db = SQLAlchemy(app)
    socketio = SocketIO(app)
    login_manager = LoginManager()
    login_manager.init_app(app)
    login_manager.login_view = 'login'
except Exception as e:
    logger.error(f"Failed to initialize extensions: {str(e)}")
    raise

# JWT token required decorator
def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None
        
        # Check if token is in headers
        if 'Authorization' in request.headers:
            auth_header = request.headers['Authorization']
            try:
                token = auth_header.split(" ")[1]
            except IndexError:
                return jsonify({'message': 'Token is missing!'}), 401
        
        if not token:
            return jsonify({'message': 'Token is missing!'}), 401
            
        try:
            # Verify token
            data = jwt.decode(token, app.config['JWT_SECRET_KEY'], algorithms=["HS256"])
            current_user = User.query.filter_by(id=data['user_id']).first()
        except jwt.ExpiredSignatureError:
            return jsonify({'message': 'Token has expired!'}), 401
        except jwt.InvalidTokenError:
            return jsonify({'message': 'Invalid token!'}), 401
            
        return f(current_user, *args, **kwargs)
    
    return decorated

# Database models
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(120), nullable=False)
    refresh_token = db.Column(db.String(500), unique=True, nullable=True)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)
        
    def generate_tokens(self):
        # Generate access token
        access_token = jwt.encode({
            'user_id': self.id,
            'exp': datetime.utcnow() + app.config['JWT_ACCESS_TOKEN_EXPIRES']
        }, app.config['JWT_SECRET_KEY'])
        
        # Generate refresh token
        refresh_token = jwt.encode({
            'user_id': self.id,
            'exp': datetime.utcnow() + app.config['JWT_REFRESH_TOKEN_EXPIRES']
        }, app.config['JWT_SECRET_KEY'])
        
        # Store refresh token in database
        self.refresh_token = refresh_token
        db.session.commit()
        
        return {
            'access_token': access_token,
            'refresh_token': refresh_token,
            'expires_in': app.config['JWT_ACCESS_TOKEN_EXPIRES'].total_seconds()
        }

class Detection(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    object_type = db.Column(db.String(50), nullable=False)
    confidence = db.Column(db.Float, nullable=False)
    image_path = db.Column(db.String(200))
    location_data = db.Column(db.JSON, nullable=True)  # Store additional detection metadata

    def to_dict(self):
        return {
            'id': self.id,
            'timestamp': self.timestamp.isoformat(),
            'object_type': self.object_type,
            'confidence': self.confidence,
            'image_path': self.image_path,
            'location_data': self.location_data
        }

# Camera class with improved error handling
class Camera:
    def __init__(self):
        self.lock = Lock()
        self.cap = None
        self.frame = None
        self.detection_enabled = True
        self.tracking_enabled = False
        self.fps = 0
        self.last_frame_time = 0
        self.running = False
        self.retry_attempts = int(os.getenv('CAMERA_RETRY_ATTEMPTS', 3))
        self.retry_delay = int(os.getenv('CAMERA_RETRY_DELAY', 5))
        self.model = None
        
    def initialize(self, source=None):
        if source is None:
            source = int(os.getenv('CAMERA_INDEX', 0))
            
        for attempt in range(self.retry_attempts):
            try:
                if self.cap is not None:
                    self.cap.release()
                self.cap = cv2.VideoCapture(source)
                if not self.cap.isOpened():
                    raise ValueError(f"Failed to open camera source {source}")
                    
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                logger.info(f"Camera initialized successfully on attempt {attempt + 1}")
                
                # Initialize YOLO model
                self.model = init_yolo()
                return True
            except Exception as e:
                logger.error(f"Camera initialization attempt {attempt + 1} failed: {str(e)}")
                if attempt < self.retry_attempts - 1:
                    time.sleep(self.retry_delay)
                else:
                    raise
        return False

    def start(self):
        if not self.running:
            self.running = True
            Thread(target=self._capture_loop, daemon=True).start()
    
    def stop(self):
        self.running = False
        if self.cap:
            self.cap.release()
    
    def _capture_loop(self):
        while self.running:
            try:
                success, frame = self.cap.read()
                if not success:
                    logger.error("Failed to read frame from camera")
                    continue
                    
                with self.lock:
                    self.frame = frame
                    current_time = cv2.getTickCount()
                    if self.last_frame_time:
                        self.fps = cv2.getTickFrequency() / (current_time - self.last_frame_time)
                    self.last_frame_time = current_time
                    
                    # Process detection if enabled
                    if self.detection_enabled and self.model:
                        detections = process_detection(frame, self.model)
                        
            except Exception as e:
                logger.error(f"Error in capture loop: {str(e)}")
                time.sleep(1)

# Initialize camera
camera = Camera()

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

# Routes
@app.route('/')
@login_required
def index():
    stats = {
        'total_detections': Detection.query.count(),
        'today_detections': Detection.query.filter(
            Detection.timestamp >= datetime.utcnow().date()
        ).count(),
        'active_cameras': 1 if camera.running else 0
    }
    recent_detections = Detection.query.order_by(Detection.timestamp.desc()).limit(10).all()
    return render_template('index.html', stats=stats, recent_detections=recent_detections)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = 'remember' in request.form
        
        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=remember)
            return redirect(url_for('index'))
        flash('Invalid username or password')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

@app.route('/settings')
@login_required
def settings():
    camera_sources = [
        {'id': 0, 'name': 'Default Camera'},
        {'id': 1, 'name': 'USB Camera'}
    ]
    available_models = [
        {'id': 'yolov8n', 'name': 'YOLOv8 Nano'},
        {'id': 'yolov8s', 'name': 'YOLOv8 Small'},
        {'id': 'yolov8m', 'name': 'YOLOv8 Medium'},
        {'id': 'yolov8l', 'name': 'YOLOv8 Large'},
        {'id': 'yolov8x', 'name': 'YOLOv8 XLarge'}
    ]
    return render_template('settings.html',
                         camera_sources=camera_sources,
                         current_source=0,
                         resolution="640x480",
                         fps=30,
                         confidence=50,
                         notifications_enabled=True,
                         sound_enabled=True,
                         alert_confidence=75,
                         available_models=available_models,
                         current_model='yolov8x',
                         storage_path='detected_images',
                         logging_enabled=True)

def generate_frames():
    while True:
        frame = camera.get_frame()
        if frame is None:
            continue
        
        # Encode frame
        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            continue
            
        # Convert to bytes
        frame_bytes = buffer.tobytes()
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')

@app.route('/video_feed')
@login_required
def video_feed():
    return Response(generate_frames(),
                   mimetype='multipart/x-mixed-replace; boundary=frame')

# WebSocket events
@socketio.on('connect')
def handle_connect():
    if not current_user.is_authenticated:
        return False
    emit('status', {'message': 'Connected to server'})

@socketio.on('disconnect')
def handle_disconnect():
    logger.info('Client disconnected')

@socketio.on('toggle_detection')
@login_required
def handle_toggle_detection():
    camera.detection_enabled = not camera.detection_enabled
    emit('status', {
        'message': f'Detection {"enabled" if camera.detection_enabled else "disabled"}'
    })

@socketio.on('toggle_tracking')
@login_required
def handle_toggle_tracking():
    camera.tracking_enabled = not camera.tracking_enabled
    emit('status', {
        'message': f'Tracking {"enabled" if camera.tracking_enabled else "disabled"}'
    })

@socketio.on('capture_snapshot')
@login_required
def handle_capture_snapshot():
    frame = camera.get_frame()
    if frame is not None:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'snapshot_{timestamp}.jpg'
        filepath = os.path.join('detected_images', filename)
        os.makedirs('detected_images', exist_ok=True)
        cv2.imwrite(filepath, frame)
        emit('status', {'message': f'Snapshot saved as {filename}'})

@socketio.on('update_camera_settings')
@login_required
def handle_camera_settings(settings):
    try:
        # Update camera settings
        width, height = map(int, settings['resolution'].split('x'))
        camera.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        camera.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        camera.cap.set(cv2.CAP_PROP_FPS, int(settings['fps']))
        
        emit('settings_updated', {
            'success': True,
            'message': 'Camera settings updated successfully'
        })
    except Exception as e:
        logger.error(f'Error updating camera settings: {str(e)}')
        emit('settings_updated', {
            'success': False,
            'message': f'Error updating camera settings: {str(e)}'
        })

@socketio.on('update_notification_settings')
@login_required
def handle_notification_settings(settings):
    try:
        # Save notification settings to database or config file
        emit('settings_updated', {
            'success': True,
            'message': 'Notification settings updated successfully'
        })
    except Exception as e:
        logger.error(f'Error updating notification settings: {str(e)}')
        emit('settings_updated', {
            'success': False,
            'message': f'Error updating notification settings: {str(e)}'
        })

@socketio.on('update_system_settings')
@login_required
def handle_system_settings(settings):
    try:
        # Update system settings
        os.makedirs(settings['storage_path'], exist_ok=True)
        
        # Update logging level if needed
        if settings.get('enable_logging'):
            logger.setLevel(logging.DEBUG)
        else:
            logger.setLevel(logging.INFO)
            
        emit('settings_updated', {
            'success': True,
            'message': 'System settings updated successfully'
        })
    except Exception as e:
        logger.error(f'Error updating system settings: {str(e)}')
        emit('settings_updated', {
            'success': False,
            'message': f'Error updating system settings: {str(e)}'
        })

def create_admin_user():
    """Create admin user if it doesn't exist"""
    with app.app_context():
        db.create_all()
        if not User.query.filter_by(username='admin').first():
            admin = User(username='admin')
            admin.set_password('admin')  # Change this in production
            db.session.add(admin)
            db.session.commit()
            logger.info('Admin user created')

@app.route('/detections')
@login_required
def detections():
    # Get filter parameters
    page = request.args.get('page', 1, type=int)
    object_type = request.args.get('object_type', '')
    selected_date = request.args.get('date', '')
    min_confidence = request.args.get('confidence', 0, type=float)

    # Build query
    query = Detection.query

    if object_type:
        query = query.filter(Detection.object_type == object_type)
    
    if selected_date:
        selected_date = datetime.strptime(selected_date, '%Y-%m-%d').date()
        query = query.filter(db.func.date(Detection.timestamp) == selected_date)
    
    if min_confidence:
        query = query.filter(Detection.confidence >= min_confidence / 100)

    # Get paginated results
    detections = query.order_by(desc(Detection.timestamp)).paginate(
        page=page, per_page=12, error_out=False
    )

    # Get unique object types for filter dropdown
    object_types = db.session.query(Detection.object_type).distinct().all()
    object_types = [t[0] for t in object_types]

    return render_template('detections.html',
                         detections=detections,
                         object_types=object_types,
                         selected_type=object_type,
                         selected_date=selected_date if selected_date else '',
                         min_confidence=min_confidence)

@app.route('/api/detection/<int:detection_id>')
@login_required
def get_detection(detection_id):
    detection = Detection.query.get_or_404(detection_id)
    return jsonify(detection.to_dict())

# API Routes for JWT Authentication
@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json()
    
    if not data or not data.get('username') or not data.get('password'):
        return jsonify({'message': 'Missing username or password!'}), 400
        
    user = User.query.filter_by(username=data['username']).first()
    
    if not user or not user.check_password(data['password']):
        return jsonify({'message': 'Invalid username or password!'}), 401
        
    return jsonify(user.generate_tokens()), 200

@app.route('/api/refresh', methods=['POST'])
def refresh_token():
    refresh_token = request.headers.get('Authorization')
    
    if not refresh_token:
        return jsonify({'message': 'Refresh token is missing!'}), 401
        
    try:
        refresh_token = refresh_token.split(" ")[1]
        data = jwt.decode(refresh_token, app.config['JWT_SECRET_KEY'], algorithms=["HS256"])
        user = User.query.filter_by(id=data['user_id']).first()
        
        if not user or user.refresh_token != refresh_token:
            return jsonify({'message': 'Invalid refresh token!'}), 401
            
        return jsonify(user.generate_tokens()), 200
        
    except jwt.ExpiredSignatureError:
        return jsonify({'message': 'Refresh token has expired!'}), 401
    except jwt.InvalidTokenError:
        return jsonify({'message': 'Invalid refresh token!'}), 401

@app.route('/api/logout', methods=['POST'])
@token_required
def api_logout(current_user):
    # Clear refresh token
    current_user.refresh_token = None
    db.session.commit()
    return jsonify({'message': 'Successfully logged out!'}), 200

# Example of a protected API route
@app.route('/api/protected', methods=['GET'])
@token_required
def protected(current_user):
    return jsonify({'message': f'Hello {current_user.username}! This is a protected route.'}), 200

# Security Headers
@app.after_request
def add_security_headers(response):
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'
    return response

def init_yolo():
    """Initialize YOLO model with error handling"""
    model_path = os.getenv('YOLO_MODEL_PATH', 'yolov8x.pt')
    if not os.path.exists(model_path):
        raise FileNotFoundError(f"YOLO model not found at {model_path}")
    
    try:
        import torch
        device = "cuda" if torch.cuda.is_available() and os.getenv('USE_GPU', 'true').lower() == 'true' else "cpu"
        model = torch.hub.load('ultralytics/yolov5', 'custom', path=model_path)
        model.to(device)
        logger.info(f"YOLO model loaded successfully on {device}")
        return model
    except Exception as e:
        logger.error(f"Failed to load YOLO model: {str(e)}")
        raise

def process_detection(frame, model):
    """Process frame for object detection with error handling"""
    try:
        # Convert frame to RGB for YOLO
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Run detection
        results = model(frame_rgb, size=640)
        
        # Process results
        detections = []
        for *xyxy, conf, cls in results.xyxy[0]:
            if conf >= float(os.getenv('CONFIDENCE_THRESHOLD', 0.45)):
                detection = {
                    'bbox': [int(x) for x in xyxy],
                    'confidence': float(conf),
                    'class': int(cls),
                    'timestamp': datetime.utcnow()
                }
                detections.append(detection)
                
                # Save detection to database
                save_detection(detection, frame)
                
        return detections
    except Exception as e:
        logger.error(f"Error in object detection: {str(e)}")
        return []

def save_detection(detection, frame):
    """Save detection to database with error handling"""
    try:
        # Save image
        timestamp = detection['timestamp'].strftime('%Y%m%d_%H%M%S')
        filename = f"detection_{timestamp}.jpg"
        filepath = os.path.join('static', 'detections', filename)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        cv2.imwrite(filepath, frame)
        
        # Create detection record
        db_detection = Detection(
            timestamp=detection['timestamp'],
            object_type=str(detection['class']),
            confidence=detection['confidence'],
            image_path=filepath,
            location_data={'bbox': detection['bbox']}
        )
        
        db.session.add(db_detection)
        db.session.commit()
        
        # Emit detection event
        socketio.emit('detection_alert', db_detection.to_dict())
        
    except Exception as e:
        logger.error(f"Error saving detection: {str(e)}")
        db.session.rollback()

if __name__ == '__main__':
    create_admin_user()
    camera.initialize()
    camera.start()
    try:
        socketio.run(app, debug=True)
    finally:
        camera.stop() 