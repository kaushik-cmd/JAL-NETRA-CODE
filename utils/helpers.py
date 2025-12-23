import os
from datetime import datetime
from config.config import OUTPUT_DIR
import cv2

def save_detection_image(frame, detection):
    """Save detected frame to file"""
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = os.path.join(OUTPUT_DIR, 
                          f"{detection['class_name']}_{timestamp}.jpg")
    cv2.imwrite(filename, frame)
    return filename

def prepare_detection_data(detection, filename):
    """Prepare detection data for database storage"""
    x1, y1, x2, y2 = detection['bbox']
    return {
        'location_id': 1,  # Replace with actual location tracking
        'object_type': detection['class_name'],
        'confidence': detection['confidence'],
        'image_path': filename,
        'drone_altitude': 100.0,  # Replace with actual drone altitude
        'drone_lat': 0.0,  # Replace with actual drone GPS
        'drone_lon': 0.0,  # Replace with actual drone GPS
        'bbox_coordinates': f'(({x1},{y1}),({x2},{y1}),({x2},{y2}),({x1},{y2}),({x1},{y1}))',
        'object_size': (x2 - x1) * (y2 - y1)
    } 