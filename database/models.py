CREATE_SCHEMA_SQL = """
    CREATE SCHEMA IF NOT EXISTS surveillance;
    
    CREATE TABLE IF NOT EXISTS surveillance.locations (
        location_id SERIAL PRIMARY KEY,
        location_name VARCHAR(100),
        latitude DECIMAL(9,6),
        longitude DECIMAL(9,6),
        area_type VARCHAR(50)
    );
    
    CREATE TABLE IF NOT EXISTS surveillance.detections (
        detection_id SERIAL PRIMARY KEY,
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        location_id INTEGER REFERENCES surveillance.locations(location_id),
        object_type VARCHAR(50),
        confidence DECIMAL(4,3),
        image_path TEXT,
        drone_altitude DECIMAL(10,2),
        drone_coordinates POINT,
        weather_conditions VARCHAR(100)
    );
    
    CREATE TABLE IF NOT EXISTS surveillance.detection_details (
        detail_id SERIAL PRIMARY KEY,
        detection_id INTEGER REFERENCES surveillance.detections(detection_id),
        bbox_coordinates POLYGON,
        object_size DECIMAL(10,2),
        object_speed DECIMAL(10,2),
        direction VARCHAR(50)
    );
""" 