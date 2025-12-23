import sys
import os
import unittest
import numpy as np
import cv2

# Add the root directory to Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from maritime_drone_surveillance.detection.detector import MaritimeDetector
from maritime_drone_surveillance.config.config import TARGET_CLASSES

class TestDetection(unittest.TestCase):
    def setUp(self):
        self.detector = MaritimeDetector()
        
    def test_detector_initialization(self):
        """Test if detector initializes properly"""
        self.assertIsNotNone(self.detector.model)
        
    def test_empty_frame(self):
        """Test detection on empty frame"""
        empty_frame = np.zeros((480, 640, 3), dtype=np.uint8)
        detections = self.detector.detect(empty_frame)
        self.assertEqual(len(detections), 0)
        
    def test_detection_format(self):
        """Test detection output format"""
        # Create a test frame with a simple shape
        frame = np.zeros((480, 640, 3), dtype=np.uint8)
        cv2.rectangle(frame, (100, 100), (200, 200), (255, 255, 255), -1)
        
        detections = self.detector.detect(frame)
        
        # Even if no objects are detected, the format should be correct
        self.assertIsInstance(detections, list)
        
        for detection in detections:
            self.assertIsInstance(detection, dict)
            self.assertIn('class_name', detection)
            self.assertIn('confidence', detection)
            self.assertIn('bbox', detection)
            
            # Check confidence is between 0 and 1
            self.assertGreaterEqual(detection['confidence'], 0)
            self.assertLessEqual(detection['confidence'], 1)
            
            # Check bbox format
            self.assertEqual(len(detection['bbox']), 4)
            
            # Check if class name is in target classes
            self.assertIn(detection['class_name'], TARGET_CLASSES.values())

if __name__ == '__main__':
    unittest.main() 