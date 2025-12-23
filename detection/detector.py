from ultralytics import YOLO
import cv2
from config.config import YOLO_MODEL, CONFIDENCE_THRESHOLD, TARGET_CLASSES
from datetime import datetime
import os

class MaritimeDetector:
    def __init__(self):
        """Initialize the detector with YOLO model"""
        self.model = YOLO(YOLO_MODEL)
        
    def detect(self, frame):
        """Perform detection on a frame"""
        results = self.model(frame, conf=CONFIDENCE_THRESHOLD)
        detections = []
        
        for r in results:
            for box in r.boxes:
                cls = int(box.cls[0])
                if cls in TARGET_CLASSES:
                    detection = {
                        'class_id': cls,
                        'class_name': TARGET_CLASSES[cls],
                        'confidence': float(box.conf[0]),
                        'bbox': list(map(int, box.xyxy[0])),  # Convert to list for easier handling
                        'timestamp': datetime.now()
                    }
                    detections.append(detection)
        
        return detections

    @staticmethod
    def process_frame(frame, detections):
        """Process frame with detections"""
        processed_frame = frame.copy()
        for detection in detections:
            x1, y1, x2, y2 = detection['bbox']
            cls_name = detection['class_name']
            conf = detection['confidence']
            
            # Draw bounding box
            color = (0, 255, 0) if cls_name == 'person' else (255, 0, 0)
            cv2.rectangle(processed_frame, (x1, y1), (x2, y2), color, 3)
            
            # Add label
            label = f"{cls_name} {conf:.2f}"
            cv2.putText(processed_frame, label, (x1, y1 - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
        
        return processed_frame 