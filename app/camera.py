import cv2
import time
import os
import logging
from threading import Thread, Lock
from .detection import init_yolo, process_detection
from flask import current_app

logger = logging.getLogger(__name__)

class Camera:
    _instance = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(Camera, cls).__new__(cls)
            cls._instance.initialized = False
        return cls._instance

    def __init__(self):
        if self.initialized:
            return
            
        self.lock = Lock()
        self.cap = None
        self.frame = None
        self.detection_enabled = True
        self.running = False
        self.fps = 0
        self.last_frame_time = 0
        self.retry_attempts = int(os.getenv('CAMERA_RETRY_ATTEMPTS', 5))
        self.retry_delay = int(os.getenv('CAMERA_RETRY_DELAY', 2))
        self.model = None
        self.app = None
        self.initialized = True
        
    def initialize(self, app=None):
        """Initialize camera and YOLO model with app context"""
        if app:
            self.app = app
            
        source = int(os.getenv('CAMERA_INDEX', 1))
        logger.debug(f"Attempting to initialize camera with source: {source}")
        
        for attempt in range(self.retry_attempts):
            try:
                if self.cap is not None:
                    self.cap.release()
                    logger.debug("Released previous camera capture")
                
                self.cap = cv2.VideoCapture(source)
                logger.debug(f"Created VideoCapture object for source {source}")
                
                if not self.cap.isOpened():
                    logger.error(f"Failed to open camera source {source} on attempt {attempt + 1}")
                    raise ValueError(f"Failed to open camera source {source}")
                
                # Configure camera properties
                width = int(os.getenv('CAMERA_WIDTH', 1920))
                height = int(os.getenv('CAMERA_HEIGHT', 1080))
                fps = int(os.getenv('CAMERA_FPS', 30))
                
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
                self.cap.set(cv2.CAP_PROP_FPS, fps)
                
                # Test camera by reading a frame
                success, test_frame = self.cap.read()
                if not success:
                    raise ValueError("Camera opened but failed to read frame")
                
                # Initialize YOLO model
                if self.app:
                    with self.app.app_context():
                        self.model = init_yolo()
                else:
                    self.model = init_yolo()
                
                logger.info(f"Camera initialized successfully on attempt {attempt + 1}")
                return True
                
            except Exception as e:
                logger.error(f"Camera initialization attempt {attempt + 1} failed: {str(e)}")
                if attempt < self.retry_attempts - 1:
                    time.sleep(self.retry_delay)
                else:
                    raise
        return False
    
    def _capture_loop(self):
        """Main capture loop with error handling and app context"""
        while self.running:
            try:
                success, frame = self.cap.read()
                if not success:
                    logger.error("Failed to read frame from camera")
                    time.sleep(0.1)
                    continue
                    
                with self.lock:
                    self.frame = frame
                    current_time = cv2.getTickCount()
                    if self.last_frame_time:
                        self.fps = cv2.getTickFrequency() / (current_time - self.last_frame_time)
                    self.last_frame_time = current_time
                    
                    # Process detection if enabled and model is available
                    if self.detection_enabled and self.model and self.app:
                        with self.app.app_context():
                            detections = process_detection(frame, self.model)
                            if detections:
                                logger.debug(f"Found {len(detections)} detections")
                
                # Yield to other threads/greenlets
                time.sleep(0.01)
                            
            except Exception as e:
                logger.error(f"Error in capture loop: {str(e)}")
                time.sleep(1)

    def start(self):
        """Start the camera capture thread"""
        if not self.running:
            self.running = True
            Thread(target=self._capture_loop, daemon=True).start()
            logger.info("Camera capture thread started")
    
    def stop(self):
        """Stop the camera capture thread and release resources"""
        self.running = False
        if self.cap:
            self.cap.release()
        logger.info("Camera stopped and resources released")
    
    def get_frame(self):
        """Get the current frame with thread safety"""
        with self.lock:
            if self.frame is None:
                return None
            return self.frame.copy() 