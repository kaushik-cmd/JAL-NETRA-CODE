# Maritime Drone Surveillance System

A computer vision system for maritime surveillance using drones, built with Python, OpenCV, and YOLOv8.

## Project Structure

```
maritime_drone_surveillance/
├── config/               # Configuration files
├── database/            # Database management
├── detection/           # Object detection modules
├── utils/              # Utility functions
├── tests/              # Test modules
├── tools/              # Helper tools and scripts
├── detected_images/    # Saved detection images
└── main.py            # Main application entry point
```

## Setup

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Configure PostgreSQL:

- Create database 'drone_surveillance'
- Update config/config.py with your database credentials

3. Run the application:

```bash
# Development
python run.py

# Production
python production.py
```

## Features

- Real-time object detection using YOLOv8
- Maritime object tracking (boats, ships, people)
- PostgreSQL database for detection storage
- Camera feed visualization
- Detection history and statistics

## Tools

- view_detections.py: View detection history from database
- tools/camera_test.py: Test camera setup and configuration
