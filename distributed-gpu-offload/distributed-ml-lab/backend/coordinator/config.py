import os
from dotenv import load_dotenv

# Load .env file from root or backend directory
load_dotenv()
load_dotenv(os.path.join(os.path.dirname(__file__), '..', '..', '.env'))

class Settings:
    COORDINATOR_HOST: str = os.getenv("COORDINATOR_HOST", "0.0.0.0")
    COORDINATOR_HTTP_PORT: int = int(os.getenv("COORDINATOR_HTTP_PORT", 8000))
    COORDINATOR_TCP_PORT: int = int(os.getenv("COORDINATOR_TCP_PORT", 5000))
    SHARED_SECRET: str = os.getenv("SHARED_SECRET", "dist_ml_lab_secret_2026")
    HEARTBEAT_INTERVAL: int = int(os.getenv("HEARTBEAT_INTERVAL", 3))
    HEARTBEAT_TIMEOUT: int = int(os.getenv("HEARTBEAT_TIMEOUT", 9))
    DATASETS_DIR: str = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', 'datasets'))

settings = Settings()
