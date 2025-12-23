import psycopg2
from config.config import DB_CONFIG

def test_db_connection():
    try:
        # Test basic connection
        conn = psycopg2.connect(**DB_CONFIG)
        print("✅ Database connection successful")
        conn.close()
        return True
    except Exception as e:
        print(f"❌ Database connection failed: {e}")
        return False

if __name__ == "__main__":
    test_db_connection() 