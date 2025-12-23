import cv2
import torch
import os
import logging
from datetime import datetime
from ultralytics import YOLO
from . import db
from .models import Detection
import time

logger = logging.getLogger(__name__)

def init_yolo():
    """Initialize YOLO model with error handling and configuration"""
    try:
        # Get model path from environment or use default
        model_path = os.getenv('YOLO_MODEL_PATH', 'yolov8x.pt')
        
        # Check if model exists, if not download it
        if not os.path.exists(model_path):
            logger.info(f"Downloading YOLO model from {model_path}")
            model = YOLO(model_path)
        else:
            logger.info(f"Loading YOLO model from {model_path}")
            model = YOLO(model_path)
        
        # Configure model settings
        model.conf = float(os.getenv('CONFIDENCE_THRESHOLD', 0.25))
        model.iou = float(os.getenv('IOU_THRESHOLD', 0.45))
        
        # Test if CUDA is available and configure accordingly
        if torch.cuda.is_available() and os.getenv('USE_GPU', 'true').lower() == 'true':
            logger.info("CUDA is available, using GPU")
            model = model.to('cuda')
        else:
            logger.info("CUDA not available, using CPU")
            model = model.to('cpu')
            
        return model
        
    except Exception as e:
        logger.error(f"Failed to initialize YOLO model: {str(e)}")
        raise

def process_detection(frame, model):
    """Process frame through YOLO model and return detections"""
    try:
        # Convert frame to RGB (YOLO expects RGB)
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        # Run detection
        results = model(frame_rgb, stream=True)
        
        detections = []
        for result in results:
            boxes = result.boxes
            for box in boxes:
                # Get box coordinates
                x1, y1, x2, y2 = box.xyxy[0].cpu().numpy()
                
                # Get confidence and class
                confidence = float(box.conf)
                class_id = int(box.cls)
                class_name = model.names[class_id]
                
                detection = {
                    'bbox': [int(x1), int(y1), int(x2), int(y2)],
                    'confidence': confidence,
                    'class_id': class_id,
                    'class_name': class_name,
                    'timestamp': datetime.now().isoformat()
                }
                
                # Save detection if confidence threshold is met
                if confidence >= float(os.getenv('DETECTION_CONFIDENCE_THRESHOLD', 0.5)):
                    save_detection(frame, detection)
                    detections.append(detection)
        
        return detections
        
    except Exception as e:
        logger.error(f"Error processing detection: {str(e)}")
        return []

def save_detection(frame, detection):
    """Save detection results and image"""
    try:
        # Create detection record
        detection_record = Detection(
            object_type=detection['class_name'],
            confidence=float(detection['confidence']),
            timestamp=datetime.now(),
            location_data={
                'bbox': detection['bbox'],
                'class_id': detection['class_id']
            }
        )
        
        # Save image
        detection_dir = os.path.join('static', 'detections')
        os.makedirs(detection_dir, exist_ok=True)
        
        image_filename = f"detection_{int(time.time())}_{detection['class_name']}.jpg"
        image_path = os.path.join(detection_dir, image_filename)
        
        # Extract and save the region of interest
        x1, y1, x2, y2 = map(int, detection['bbox'])
        roi = frame[y1:y2, x1:x2]
        cv2.imwrite(image_path, roi)
        
        # Update detection record with image path
        detection_record.image_path = image_path
        
        # Save to database
        db.session.add(detection_record)
        db.session.commit()
        
        logger.info(f"Saved detection: {detection['class_name']} ({detection['confidence']:.2f})")
        return True
        
    except Exception as e:
        logger.error(f"Error saving detection: {str(e)}")
        if 'db' in locals() and db.session.is_active:
            db.session.rollback()
        return False 