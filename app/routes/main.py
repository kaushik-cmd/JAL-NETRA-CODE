from flask import Blueprint, render_template, jsonify, Response, request, flash
from flask_login import login_required, current_user
from .. import socketio, db
from ..models import Detection
from ..camera import Camera
import cv2
import os
from datetime import datetime
from flask_socketio import emit
import time
import logging

# Initialize logger
logger = logging.getLogger(__name__)

# Initialize blueprint
bp = Blueprint('main', __name__)

# Initialize camera
camera = Camera()

@bp.route('/')
@login_required
def index():
    """Dashboard page"""
    stats = {
        'total_detections': Detection.query.count(),
        'today_detections': Detection.query.filter(
            Detection.timestamp >= datetime.utcnow().date()
        ).count(),
        'active_cameras': 1 if camera.running else 0
    }
    recent_detections = Detection.query.order_by(Detection.timestamp.desc()).limit(10).all()
    return render_template('index.html', stats=stats, recent_detections=recent_detections)

@bp.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    """Settings page"""
    if request.method == 'POST':
        try:
            # Update camera settings
            new_source = request.form.get('camera_source')
            pixel_format = request.form.get('resolution', '1920x1080')
            width, height = pixel_format.split('x')
            fps = request.form.get('fps', '30')
            
            # Update environment variables
            os.environ['CAMERA_INDEX'] = str(new_source)
            os.environ['CAMERA_WIDTH'] = width
            os.environ['CAMERA_HEIGHT'] = height
            os.environ['CAMERA_FPS'] = fps
            os.environ['CONFIDENCE_THRESHOLD'] = str(float(request.form.get('confidence', 45)) / 100)
            
            # Update .env file
            try:
                env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), '.env')
                with open(env_path, 'r') as f:
                    lines = f.readlines()
                
                with open(env_path, 'w') as f:
                    for line in lines:
                        if line.startswith('CAMERA_INDEX='):
                            f.write(f'CAMERA_INDEX={new_source}\n')
                        elif line.startswith('CAMERA_WIDTH='):
                            f.write(f'CAMERA_WIDTH={width}\n')
                        elif line.startswith('CAMERA_HEIGHT='):
                            f.write(f'CAMERA_HEIGHT={height}\n')
                        elif line.startswith('CAMERA_FPS='):
                            f.write(f'CAMERA_FPS={fps}\n')
                        elif line.startswith('CONFIDENCE_THRESHOLD='):
                            f.write(f'CONFIDENCE_THRESHOLD={float(request.form.get("confidence", 45)) / 100}\n')
                        else:
                            f.write(line)
            except Exception as e:
                logger.error(f"Failed to update .env file: {e}")
            
            # Restart camera with new settings
            logger.info("Restarting camera with new settings...")
            camera.stop()
            time.sleep(1)  # specific delay to ensure resource release
            if camera.initialize():
                camera.start()
                flash('Settings saved and camera restarted successfully', 'success')
            else:
                logger.error("Failed to restart camera")
                flash('Settings saved but failed to restart camera', 'error')
                
            return render_template('settings.html',
                         camera_sources=[
                            {'id': 0, 'name': 'Default Camera'},
                            {'id': 1, 'name': 'USB Camera'},
                            {'id': 2, 'name': 'HDMI Capture'}
                        ],
                         current_source=int(new_source),
                         resolution=f"{width}x{height}",
                         fps=int(fps),
                         confidence=int(float(os.environ['CONFIDENCE_THRESHOLD']) * 100),
                         notifications_enabled=True,
                         sound_enabled=True,
                         alert_confidence=75,
                         available_models=[
                            {'id': 'yolov8n', 'name': 'YOLOv8 Nano'},
                            {'id': 'yolov8s', 'name': 'YOLOv8 Small'},
                            {'id': 'yolov8m', 'name': 'YOLOv8 Medium'},
                            {'id': 'yolov8l', 'name': 'YOLOv8 Large'},
                            {'id': 'yolov8x', 'name': 'YOLOv8 XLarge'}
                        ],
                         current_model='yolov8x',
                         storage_path='detected_images',
                         logging_enabled=True)
            
        except Exception as e:
            logger.error(f"Error updating settings: {e}")
            flash(f'Error updating settings: {str(e)}', 'error')
    camera_sources = [
        {'id': 0, 'name': 'Default Camera'},
        {'id': 1, 'name': 'USB Camera'},
        {'id': 2, 'name': 'HDMI Capture'}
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
                         current_source=int(os.getenv('CAMERA_INDEX', 1)),
                         resolution=f"{os.getenv('CAMERA_WIDTH', 1920)}x{os.getenv('CAMERA_HEIGHT', 1080)}",
                         fps=int(os.getenv('CAMERA_FPS', 30)),
                         confidence=int(float(os.getenv('CONFIDENCE_THRESHOLD', 0.45)) * 100),
                         notifications_enabled=True,
                         sound_enabled=True,
                         alert_confidence=75,
                         available_models=available_models,
                         current_model='yolov8x',
                         storage_path='detected_images',
                         logging_enabled=True)

def generate_frames():
    """Generate frames for video feed"""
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

@bp.route('/video_feed')
@login_required
def video_feed():
    """Video feed endpoint"""
    logger.info("Video feed connection request received")
    def generate():
        while True:
            frame = camera.get_frame()
            if frame is None:
                logger.warning("No frame available from camera")
                time.sleep(0.1)  # Short delay before next attempt
                continue
            
            try:
                # Add timestamp to frame
                timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                cv2.putText(frame, timestamp, (10, 30), 
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                
                # Add FPS counter
                fps = camera.fps
                cv2.putText(frame, f'FPS: {fps:.1f}', (10, 70),
                           cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)
                
                # Encode frame
                ret, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                if not ret:
                    logger.error("Failed to encode frame")
                    continue
                    
                # Convert to bytes
                frame_bytes = buffer.tobytes()
                
                # Yield the frame in multipart format
                yield (b'--frame\r\n'
                       b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
                
                # Control frame rate
                time.sleep(1/30)  # Limit to 30 FPS
                
            except Exception as e:
                logger.error(f"Error in video feed generation: {str(e)}")
                time.sleep(0.1)
                continue
    
    return Response(generate(),
                   mimetype='multipart/x-mixed-replace; boundary=frame')

@bp.route('/api/detection/<int:detection_id>')
@login_required
def get_detection(detection_id):
    """Get detection details"""
    detection = Detection.query.get_or_404(detection_id)
    return jsonify(detection.to_dict())

@bp.route('/detections')
@login_required
def detections():
    """Detections gallery page with filtering"""
    try:
        # Get filter parameters
        page = request.args.get('page', 1, type=int)
        object_type = request.args.get('object_type', '')
        date_str = request.args.get('date', '')
        min_confidence = request.args.get('confidence', 0, type=float)

        # Build query
        query = Detection.query

        if object_type:
            query = query.filter(Detection.object_type == object_type)
        
        if date_str:
            try:
                selected_date = datetime.strptime(date_str, '%Y-%m-%d').date()
                query = query.filter(db.func.date(Detection.timestamp) == selected_date)
            except ValueError:
                logger.warning(f"Invalid date format: {date_str}")
        
        if min_confidence:
            query = query.filter(Detection.confidence >= min_confidence / 100)

        # Get paginated results
        detections_page = query.order_by(Detection.timestamp.desc()).paginate(
            page=page, per_page=12, error_out=False
        )

        # Get unique object types for filter dropdown
        object_types = db.session.query(Detection.object_type).distinct().all()
        object_types = [t[0] for t in object_types if t[0]]  # Filter out None values

        return render_template('detections.html',
                            detections=detections_page,
                            object_types=object_types,
                            selected_type=object_type,
                            selected_date=date_str,
                            min_confidence=min_confidence)
    except Exception as e:
        logger.error(f"Error in detections route: {str(e)}")
        return render_template('detections.html',
                            detections=None,
                            object_types=[],
                            selected_type='',
                            selected_date='',
                            min_confidence=0)

# WebSocket events
@socketio.on('connect')
def handle_connect():
    """Handle client connection"""
    if not current_user.is_authenticated:
        return False
    logger.info('Client connected')
    socketio.emit('status', {'message': 'Connected to server'})

@socketio.on('disconnect')
def handle_disconnect():
    """Handle client disconnection"""
    logger.info('Client disconnected')

@socketio.on('toggle_detection')
@login_required
def handle_toggle_detection():
    """Handle detection toggle"""
    camera.detection_enabled = not camera.detection_enabled
    message = f"Detection {'enabled' if camera.detection_enabled else 'disabled'}"
    logger.info(message)
    socketio.emit('status', {'message': message})

@socketio.on('toggle_tracking')
@login_required
def handle_toggle_tracking():
    """Handle tracking toggle"""
    camera.tracking_enabled = not camera.tracking_enabled
    message = f"Tracking {'enabled' if camera.tracking_enabled else 'disabled'}"
    logger.info(message)
    socketio.emit('status', {'message': message})

@socketio.on('capture_snapshot')
@login_required
def handle_capture_snapshot():
    """Handle snapshot capture"""
    frame = camera.get_frame()
    if frame is not None:
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'snapshot_{timestamp}.jpg'
        filepath = os.path.join('static', 'snapshots', filename)
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        cv2.imwrite(filepath, frame)
        message = f'Snapshot saved as {filename}'
        logger.info(message)
        socketio.emit('status', {'message': message}) 