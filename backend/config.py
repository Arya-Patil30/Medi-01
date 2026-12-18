import os
from datetime import timedelta
from dotenv import load_dotenv

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, '.env'))

def _normalize_db_url(raw_url):
    if raw_url and raw_url.startswith('postgres://'):
        return raw_url.replace('postgres://', 'postgresql://', 1)
    return raw_url


class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'medikiosk-secure-jwt-secret-key-2026')
    JWT_SECRET_KEY = os.getenv('JWT_SECRET_KEY', 'medikiosk-jwt-signature-key-2026')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(days=7)

    # Defaults to SQLite for immediate, zero-friction setup; configurable via DATABASE_URL
    SQLALCHEMY_DATABASE_URI = _normalize_db_url(
        os.getenv('DATABASE_URL', f"sqlite:///{os.path.join(BASE_DIR, 'medikiosk.db')}")
    )
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_pre_ping': True,
        **({'connect_args': {'timeout': 30, 'check_same_thread': False}}
           if os.getenv('DATABASE_URL', 'sqlite:///').startswith('sqlite') else {})
    }
    
    # Upload folder for medical reports
    UPLOAD_FOLDER = os.path.join(BASE_DIR, 'uploads')
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB max upload
    ALLOWED_EXTENSIONS = {'pdf', 'png', 'jpg', 'jpeg', 'webp', 'bmp', 'tiff', 'tif', 'dcm'}

    # Firebase Cloud Firestore Configuration
    FIREBASE_CREDENTIALS = os.getenv('FIREBASE_CREDENTIALS', os.path.join(BASE_DIR, 'firebase-key.json'))
    FIREBASE_STORAGE_BUCKET = os.getenv('FIREBASE_STORAGE_BUCKET', None)

    # Server-side Vision AI Settings (never forwarded to client)
    GEMINI_VISION_MODEL = os.getenv('GEMINI_VISION_MODEL', 'gemini-3-flash-preview')
