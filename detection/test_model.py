from ultralytics import YOLO
from config.config import YOLO_MODEL

def test_model_loading():
    try:
        model = YOLO(YOLO_MODEL)
        print("✅ YOLO model loaded successfully")
        return True
    except Exception as e:
        print(f"❌ YOLO model loading failed: {e}")
        return False

if __name__ == "__main__":
    test_model_loading() 