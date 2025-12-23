import sys
import os
import unittest

# Add the root directory to Python path
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from maritime_drone_surveillance.database.database import DatabaseManager
from maritime_drone_surveillance.config.config import DB_CONFIG

class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.db_manager = DatabaseManager()
    
    def test_connection(self):
        """Test database connection"""
        try:
            self.db_manager.init_database()
            self.assertTrue(True)  # If we get here, connection worked
        except Exception as e:
            self.fail(f"Database connection failed: {str(e)}")
    
    def test_insert_detection(self):
        """Test inserting a detection"""
        test_data = {
            'location_id': 1,
            'object_type': 'test_object',
            'confidence': 0.95,
            'image_path': 'test_image.jpg',
            'drone_altitude': 100.0,
            'drone_lat': 0.0,
            'drone_lon': 0.0,
            'bbox_coordinates': '((0,0),(100,0),(100,100),(0,100),(0,0))',
            'object_size': 10000
        }
        
        try:
            self.db_manager.insert_detection(test_data)
            self.assertTrue(True)  # If we get here, insert worked
        except Exception as e:
            self.fail(f"Detection insert failed: {str(e)}")

if __name__ == '__main__':
    unittest.main() 