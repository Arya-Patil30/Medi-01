"""
Gunicorn production configuration for Medikiosk (Render & Docker).
Runs database schema initialization and initial empty-DB seeding strictly once
in the master process before worker processes are forked.
"""

import os
import sys

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

bind = f"0.0.0.0:{os.environ.get('PORT', '5000')}"
# Keep single multi-threaded worker by default so ONNX/OCR fits comfortably in 512MB Render containers
workers = int(os.environ.get('WEB_CONCURRENCY', '1'))
worker_class = 'gthread'
threads = int(os.environ.get('GUNICORN_THREADS', '4'))
timeout = 120
keepalive = 5


def on_starting(server):
    """
    Executed once in the Gunicorn master/arbiter process before workers spawn.
    Eliminates multi-worker sqlite3.OperationalError: table already exists races.
    """
    from app import create_app
    from services.db_manager import init_and_migrate_schema, seed_database_safe

    app = create_app()
    init_and_migrate_schema(app)
    seed_database_safe(app, only_if_empty=True)
