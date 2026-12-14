import os
from flask import Flask, jsonify, request
from flask_cors import CORS
from config import Config
from models import db
from services.db_manager import (
    configure_sqlite_engine,
    init_and_migrate_schema,
    seed_database_safe,
)

# Import Blueprints
from routes.auth_routes import auth_bp
from routes.appointment_routes import appointment_bp
from routes.report_routes import report_bp
from routes.anatomy_routes import anatomy_bp
from routes.facility_routes import facility_bp
from routes.scheme_routes import scheme_bp
from routes.assistant_routes import assistant_bp
from routes.admin_routes import admin_bp
from routes.doctor_routes import doctor_bp
from routes.firebase_routes import firebase_bp
from routes.blood_routes import blood_bp
from services.firebase_service import init_firebase

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Enable CORS for frontend Vite dev and production across all routes and error responses
    CORS(
        app,
        resources={r"/*": {"origins": "*"}},
        supports_credentials=True,
        allow_headers=["Content-Type", "Authorization", "Accept", "X-Requested-With"],
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        max_age=3600,
    )

    @app.after_request
    def ensure_cors_headers(response):
        origin = request.headers.get('Origin')
        if origin and 'Access-Control-Allow-Origin' not in response.headers:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Access-Control-Allow-Credentials'] = 'true'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, Authorization, Accept, X-Requested-With'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PUT, PATCH, DELETE, OPTIONS'
            response.vary.add('Origin')
        return response

    # Initialize extensions
    db.init_app(app)

    # Register Blueprints
    app.register_blueprint(auth_bp, url_prefix='/api/auth')
    app.register_blueprint(appointment_bp, url_prefix='/api')
    app.register_blueprint(report_bp, url_prefix='/api/reports')
    app.register_blueprint(doctor_bp, url_prefix='/api/doctor')
    app.register_blueprint(anatomy_bp, url_prefix='/api/anatomy')
    app.register_blueprint(facility_bp, url_prefix='/api/facilities')
    app.register_blueprint(scheme_bp, url_prefix='/api')
    app.register_blueprint(assistant_bp, url_prefix='/api/assistant')
    app.register_blueprint(admin_bp, url_prefix='/api/admin')
    app.register_blueprint(firebase_bp, url_prefix='/api/firebase')
    app.register_blueprint(blood_bp)

    # Centralized Error Handlers
    @app.errorhandler(400)
    def bad_request(error):
        return jsonify({'error': 'Bad Request', 'message': str(error)}), 400

    @app.errorhandler(401)
    def unauthorized(error):
        return jsonify({'error': 'Unauthorized', 'message': str(error)}), 401

    @app.errorhandler(403)
    def forbidden(error):
        return jsonify({'error': 'Forbidden', 'message': str(error)}), 403

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({'error': 'Resource Not Found', 'message': str(error)}), 404

    @app.errorhandler(405)
    def method_not_allowed(error):
        return jsonify({'error': 'Method Not Allowed', 'message': str(error)}), 405

    @app.errorhandler(413)
    def request_entity_too_large(error):
        return jsonify({
            'error': 'File Too Large',
            'message': 'Uploaded file exceeds the 16 MB size limit. Please upload a smaller PDF or compressed image.'
        }), 413

    @app.errorhandler(500)
    def internal_server_error(error):
        return jsonify({'error': 'Internal Server Error', 'message': 'An unexpected error occurred. Please try again.'}), 500

    @app.route('/api/health', methods=['GET'])
    def health_check():
        return jsonify({
            'status': 'healthy',
            'platform': 'Medikiosk Smart Healthcare Access & 3D Anatomy Platform',
            'version': '1.0.0',
            'build': '2026-12-14-v3',
            'anatomical_validator': True,
        }), 200

    # Ensure upload directory exists
    os.makedirs(app.config.get('UPLOAD_FOLDER', 'uploads'), exist_ok=True)

    # Configure SQLite WAL/busy_timeout pragmas without running DDL in worker startup
    configure_sqlite_engine(app)

    # Only create schema automatically for isolated in-memory test suites
    db_uri = app.config.get('SQLALCHEMY_DATABASE_URI', '')
    if app.config.get('TESTING') or ':memory:' in db_uri:
        with app.app_context():
            db.create_all()

    with app.app_context():
        init_firebase()

    @app.cli.command('db-init')
    def db_init_command():
        """Idempotently initialize tables and apply non-destructive migrations."""
        init_and_migrate_schema(app)
        print("Database schema initialized and migrated safely.")

    @app.cli.command('seed-db')
    def seed_db_command():
        """Safely seed reference and demo data without overwriting existing records."""
        init_and_migrate_schema(app)
        seed_database_safe(app, only_if_empty=False)
        print("Database seeding check completed safely.")

    return app


app = create_app()

if __name__ == '__main__':
    # Run safe single-process DB init/seed once in local development before reloader forks
    if os.environ.get('WERKZEUG_RUN_MAIN') != 'true':
        init_and_migrate_schema(app)
        seed_database_safe(app, only_if_empty=False)

    port = int(os.environ.get('PORT', 5000))
    print(f"Starting Medikiosk Backend on port {port}...")
    app.run(host='0.0.0.0', port=port, debug=True)
