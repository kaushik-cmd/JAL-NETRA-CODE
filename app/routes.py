from flask import Blueprint, render_template, Response, jsonify
from flask_login import login_required, current_user
from .camera import Camera
from .models import Detection, db
from datetime import datetime, timedelta
from . import socketio
import json

main = Blueprint('main', __name__)
camera = Camera()

@main.route('/')
@login_required
def index():
    # Get statistics
    stats = {
        'total_detections': Detection.query.count(),
        'today_detections': Detection.query.filter(
            Detection.timestamp >= datetime.now().replace(hour=0, minute=0, second=0)
        ).count()
    }
    
    # Get recent detections
    recent_detections = Detection.query.order_by(Detection.timestamp.desc()).limit(10).all()
    
    return render_template('index.html', stats=stats, recent_detections=recent_detections)

def gen_frames():
    while True:
        frame = camera.get_frame()
        if frame is not None:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

@main.route('/video_feed')
@login_required
def video_feed():
    return Response(gen_frames(),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@socketio.on('connect')
def handle_connect():
    if not current_user.is_authenticated:
        return False
    socketio.emit('status', {'message': 'Connected'})

@socketio.on('toggle_detection')
def handle_toggle_detection():
    if not current_user.is_authenticated:
        return
    camera.detection_enabled = not camera.detection_enabled
    socketio.emit('status', {
        'message': f"Detection {'enabled' if camera.detection_enabled else 'disabled'}"
    })

@socketio.on('toggle_tracking')
def handle_toggle_tracking():
    if not current_user.is_authenticated:
        return
    camera.tracking_enabled = not camera.tracking_enabled
    socketio.emit('status', {
        'message': f"Tracking {'enabled' if camera.tracking_enabled else 'disabled'}"
    })

@socketio.on('capture_snapshot')
def handle_capture_snapshot():
    if not current_user.is_authenticated:
        return
    success = camera.capture_snapshot()
    socketio.emit('status', {
        'message': 'Snapshot captured' if success else 'Failed to capture snapshot'
    })

# Emit FPS updates periodically
def emit_fps():
    while True:
        socketio.sleep(1)
        if camera.is_running:
            socketio.emit('fps_update', {'fps': camera.current_fps})

# Start FPS emission task
socketio.start_background_task(emit_fps)

# Handle new detections
@socketio.on('new_detection')
def handle_new_detection(data):
    if not current_user.is_authenticated:
        return
    
    detection = Detection(
        timestamp=datetime.now(),
        object_type=data['object_type'],
        confidence=data['confidence'],
        location_data=json.dumps(data.get('location', {}))
    )
    db.session.add(detection)
    db.session.commit()
    
    socketio.emit('detection_alert', {
        'object_type': detection.object_type,
        'confidence': detection.confidence,
        'timestamp': detection.timestamp.strftime('%H:%M:%S')
    }) 