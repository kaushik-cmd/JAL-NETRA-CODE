import cv2

class DetectionVisualizer:
    @staticmethod
    def draw_detection(frame, detection):
        """Draw detection boxes and labels on frame"""
        x1, y1, x2, y2 = detection['bbox']
        color = (0, 255, 0) if detection['class_name'] == 'person' else (255, 0, 0)
        
        # Draw box
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, 3)
        
        # Draw label
        label = f"{detection['class_name']} {detection['confidence']:.2f}"
        cv2.putText(frame, label, (x1, y1 - 10), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2) 