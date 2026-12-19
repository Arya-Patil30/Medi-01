from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import json

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    role = db.Column(db.String(20), default='patient')  # 'patient', 'doctor', 'admin'
    language_pref = db.Column(db.String(10), default='en')  # 'en', 'hi', 'mr'
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    patient_profile = db.relationship('PatientProfile', backref='user', uselist=False, cascade="all, delete-orphan")
    appointments = db.relationship('Appointment', backref='user_patient', lazy='dynamic')
    medical_reports = db.relationship('MedicalReport', backref='user_patient', lazy='dynamic')
    audit_logs = db.relationship('AuditLog', backref='user', lazy='dynamic')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    def to_dict(self):
        return {
            'id': self.id,
            'email': self.email,
            'full_name': self.full_name,
            'phone': self.phone,
            'role': self.role,
            'language_pref': self.language_pref,
            'is_active': self.is_active,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'has_profile': bool(self.patient_profile)
        }


class PatientProfile(db.Model):
    __tablename__ = 'patient_profiles'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), unique=True, nullable=False)
    date_of_birth = db.Column(db.String(20), nullable=True)
    gender = db.Column(db.String(20), nullable=True)
    blood_group = db.Column(db.String(10), nullable=True)
    emergency_contact_name = db.Column(db.String(120), nullable=True)
    emergency_contact_phone = db.Column(db.String(20), nullable=True)
    address = db.Column(db.String(255), nullable=True)
    village_town = db.Column(db.String(100), nullable=True)
    district = db.Column(db.String(100), nullable=True)
    state = db.Column(db.String(100), default='Maharashtra')
    pin_code = db.Column(db.String(10), nullable=True, index=True)
    allergies = db.Column(db.Text, nullable=True)
    chronic_conditions = db.Column(db.Text, nullable=True)
    height_cm = db.Column(db.Float, nullable=True)
    weight_kg = db.Column(db.Float, nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'date_of_birth': self.date_of_birth,
            'gender': self.gender,
            'blood_group': self.blood_group,
            'emergency_contact_name': self.emergency_contact_name,
            'emergency_contact_phone': self.emergency_contact_phone,
            'address': self.address,
            'village_town': self.village_town,
            'district': self.district,
            'state': self.state,
            'pin_code': self.pin_code,
            'allergies': self.allergies,
            'chronic_conditions': self.chronic_conditions,
            'height_cm': self.height_cm,
            'weight_kg': self.weight_kg
        }


class DoctorSpecialization(db.Model):
    __tablename__ = 'doctor_specializations'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    name_hi = db.Column(db.String(100), nullable=True)
    name_mr = db.Column(db.String(100), nullable=True)
    description = db.Column(db.Text, nullable=True)
    icon_name = db.Column(db.String(50), default='Stethoscope')
    
    doctors = db.relationship('Doctor', backref='specialization_obj', lazy='dynamic')

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'name_hi': self.name_hi or self.name,
            'name_mr': self.name_mr or self.name,
            'description': self.description,
            'icon_name': self.icon_name
        }


class Doctor(db.Model):
    __tablename__ = 'doctors'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    name = db.Column(db.String(120), nullable=False)
    specialization_id = db.Column(db.Integer, db.ForeignKey('doctor_specializations.id'), nullable=False)
    qualification = db.Column(db.String(120), nullable=False)
    experience_years = db.Column(db.Integer, default=1)
    hospital_affiliation = db.Column(db.String(200), nullable=False)
    consultation_fee = db.Column(db.Integer, default=300)
    available_days = db.Column(db.String(100), default='Mon, Tue, Wed, Thu, Fri, Sat')
    available_time_slots = db.Column(db.Text, default='["09:00 AM", "10:30 AM", "02:00 PM", "04:30 PM", "06:00 PM"]')
    rating = db.Column(db.Float, default=4.8)
    review_count = db.Column(db.Integer, default=24)
    location = db.Column(db.String(120), nullable=False)
    district = db.Column(db.String(100), default='Pune')
    pin_code = db.Column(db.String(10), nullable=True)
    languages_spoken = db.Column(db.String(150), default='English, Hindi, Marathi')
    bio = db.Column(db.Text, nullable=True)
    phone = db.Column(db.String(50), nullable=True)
    profile_image = db.Column(db.String(255), nullable=True)
    verified = db.Column(db.Boolean, default=True)

    appointments = db.relationship('Appointment', backref='doctor', lazy='dynamic')

    def to_dict(self):
        try:
            slots = json.loads(self.available_time_slots) if self.available_time_slots else []
        except:
            slots = ["09:00 AM", "11:00 AM", "02:30 PM", "05:00 PM"]

        import urllib.parse
        search_query = f"{self.name}, {self.hospital_affiliation}, {self.location}, Sangli, Maharashtra"
        maps_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(search_query)}"

        return {
            'id': self.id,
            'name': self.name,
            'specialization': self.specialization_obj.name if self.specialization_obj else 'General Physician',
            'specialization_hi': self.specialization_obj.name_hi if self.specialization_obj else '',
            'specialization_mr': self.specialization_obj.name_mr if self.specialization_obj else '',
            'specialization_id': self.specialization_id,
            'qualification': self.qualification,
            'experience_years': self.experience_years,
            'hospital_affiliation': self.hospital_affiliation,
            'consultation_fee': self.consultation_fee,
            'available_days': self.available_days,
            'available_time_slots': slots,
            'rating': self.rating,
            'review_count': self.review_count,
            'location': self.location,
            'district': self.district,
            'pin_code': self.pin_code,
            'phone': self.phone or '+91 233 232 4455',
            'google_maps_url': maps_url,
            'languages_spoken': self.languages_spoken,
            'bio': self.bio,
            'profile_image': self.profile_image,
            'verified': self.verified
        }


class Appointment(db.Model):
    __tablename__ = 'appointments'
    
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    doctor_id = db.Column(db.Integer, db.ForeignKey('doctors.id', ondelete='CASCADE'), nullable=False)
    appointment_date = db.Column(db.String(30), nullable=False)  # YYYY-MM-DD
    time_slot = db.Column(db.String(30), nullable=False)
    status = db.Column(db.String(20), default='booked')  # 'booked', 'rescheduled', 'cancelled', 'completed'
    symptoms_description = db.Column(db.Text, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'patient_id': self.patient_id,
            'patient_name': self.user_patient.full_name if self.user_patient else 'Patient',
            'patient_phone': self.user_patient.phone if self.user_patient else '',
            'doctor_id': self.doctor_id,
            'doctor_name': self.doctor.name if self.doctor else 'Doctor',
            'doctor_specialization': self.doctor.specialization_obj.name if (self.doctor and self.doctor.specialization_obj) else '',
            'doctor_location': self.doctor.location if self.doctor else '',
            'doctor_fee': self.doctor.consultation_fee if self.doctor else 0,
            'appointment_date': self.appointment_date,
            'time_slot': self.time_slot,
            'status': self.status,
            'symptoms_description': self.symptoms_description,
            'notes': self.notes,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class MedicalReport(db.Model):
    __tablename__ = 'medical_reports'
    
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    report_type = db.Column(db.String(80), default='General Blood Test')
    modality = db.Column(db.String(50), default='blood_test')
    severity = db.Column(db.String(30), default='Normal')
    affected_organ = db.Column(db.String(50), default='heart')
    condition_name = db.Column(db.String(150), nullable=True)
    specialist_recommended = db.Column(db.String(100), nullable=True)
    file_path = db.Column(db.String(255), nullable=True)
    extracted_text = db.Column(db.Text, nullable=True)
    structured_data = db.Column(db.Text, nullable=True)  # JSON list of parameters with value, range, status
    multilingual_summary = db.Column(db.Text, nullable=True)  # JSON dict with 'en', 'hi', 'mr' explanations
    analysis_json = db.Column(db.Text, nullable=True)  # Complete clinical analysis payload
    disclaimer = db.Column(db.Text, default="Educational analysis only. This automated interpretation does not substitute for professional medical consultation. Always verify with a certified physician.")
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        try:
            params = json.loads(self.structured_data) if self.structured_data else []
        except:
            params = []
        try:
            summary = json.loads(self.multilingual_summary) if self.multilingual_summary else {}
        except:
            summary = {}
        try:
            full_analysis = json.loads(self.analysis_json) if self.analysis_json else {}
        except:
            full_analysis = {}

        data = {
            'id': self.id,
            'patient_id': self.patient_id,
            'title': self.title,
            'report_type': self.report_type,
            'modality': self.modality or full_analysis.get('modality', 'blood_test'),
            'severity': self.severity or full_analysis.get('severity', 'Normal'),
            'affected_organ': self.affected_organ or full_analysis.get('affected_organ', 'heart'),
            'condition_name': self.condition_name or full_analysis.get('condition_name', ''),
            'specialist_recommended': self.specialist_recommended or full_analysis.get('specialist_recommended', ''),
            'file_path': self.file_path,
            'parameters': params,
            'multilingual_summary': summary,
            'analysis': full_analysis,
            'disclaimer': self.disclaimer,
            'uploaded_at': self.uploaded_at.isoformat() if self.uploaded_at else None
        }
        # Merge top-level analysis properties for convenience if present
        if full_analysis:
            for key in [
                'primary_finding', 'simple_explanation', 'comprehensive_explanation',
                'ocr_status', 'pathological_details', 'specialist_qualification',
                'specialist_reason', 'urgency', 'recommended_organ_3d', 'modality_display',
                'care_level', 'consultation_window', 'severity_tier',
                'severity_triage', 'emergency_notice', 'suggested_doctors',
                'bone_part', 'canvas_bone_part', 'anatomical_region', 'organ_display',
                'radiology_assessment', 'validation', 'extracted_report_data',
                'ai_interpretation', 'uncertainty_and_safety', 'file_info', 'request_analysis_id',
                'vision_analysis', 'image_interpretation', 'verification_items'
            ]:
                if key in full_analysis and key not in data:
                    data[key] = full_analysis[key]
        return data


class HealthcareFacility(db.Model):
    __tablename__ = 'healthcare_facilities'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    facility_type = db.Column(db.String(50), nullable=False)  # 'hospital', 'clinic', 'pharmacy', 'diagnostic_lab'
    address = db.Column(db.String(255), nullable=False)
    village_town = db.Column(db.String(100), nullable=False)
    district = db.Column(db.String(100), nullable=False)
    state = db.Column(db.String(100), default='Maharashtra')
    pin_code = db.Column(db.String(10), nullable=False, index=True)
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)
    phone = db.Column(db.String(30), nullable=False)
    emergency_helpline = db.Column(db.String(30), default='108')
    opening_hours = db.Column(db.String(100), default='24x7')
    verified = db.Column(db.Boolean, default=True)
    services_summary = db.Column(db.Text, nullable=True)
    source_verified_date = db.Column(db.String(30), default='2026-03-01')

    services = db.relationship('HealthcareService', backref='facility', lazy='dynamic', cascade="all, delete-orphan")

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'facility_type': self.facility_type,
            'address': self.address,
            'village_town': self.village_town,
            'district': self.district,
            'state': self.state,
            'pin_code': self.pin_code,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'phone': self.phone,
            'emergency_helpline': self.emergency_helpline,
            'opening_hours': self.opening_hours,
            'verified': self.verified,
            'services_summary': self.services_summary,
            'source_verified_date': self.source_verified_date,
            'services': [s.to_dict() for s in self.services]
        }


class HealthcareService(db.Model):
    __tablename__ = 'healthcare_services'
    
    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, db.ForeignKey('healthcare_facilities.id', ondelete='CASCADE'), nullable=False)
    service_name = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(50), nullable=True)  # 'Emergency', 'Radiology', 'Pathology', 'OPD', 'Surgery'
    description = db.Column(db.Text, nullable=True)
    available_24x7 = db.Column(db.Boolean, default=False)
    cost_estimate = db.Column(db.String(50), nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'facility_id': self.facility_id,
            'service_name': self.service_name,
            'category': self.category,
            'description': self.description,
            'available_24x7': self.available_24x7,
            'cost_estimate': self.cost_estimate
        }


class GovernmentScheme(db.Model):
    __tablename__ = 'government_schemes'
    
    id = db.Column(db.Integer, primary_key=True)
    scheme_name = db.Column(db.String(150), nullable=False)
    scheme_name_hi = db.Column(db.String(150), nullable=True)
    scheme_name_mr = db.Column(db.String(150), nullable=True)
    scheme_code = db.Column(db.String(50), unique=True, nullable=False)
    authority_level = db.Column(db.String(50), default='Central')  # 'Central', 'State'
    state_name = db.Column(db.String(100), default='All India')
    description = db.Column(db.Text, nullable=False)
    description_hi = db.Column(db.Text, nullable=True)
    description_mr = db.Column(db.Text, nullable=True)
    eligibility_criteria = db.Column(db.Text, nullable=False)
    key_benefits = db.Column(db.Text, nullable=False)
    required_documents = db.Column(db.Text, nullable=False)
    official_portal_url = db.Column(db.String(255), nullable=False)
    helpline_number = db.Column(db.String(50), default='14555')
    last_verified_date = db.Column(db.String(30), default='2026-03-01')
    is_active = db.Column(db.Boolean, default=True)

    def to_dict(self):
        return {
            'id': self.id,
            'scheme_name': self.scheme_name,
            'scheme_name_hi': self.scheme_name_hi or self.scheme_name,
            'scheme_name_mr': self.scheme_name_mr or self.scheme_name,
            'scheme_code': self.scheme_code,
            'authority_level': self.authority_level,
            'state_name': self.state_name,
            'description': self.description,
            'description_hi': self.description_hi or self.description,
            'description_mr': self.description_mr or self.description,
            'eligibility_criteria': self.eligibility_criteria,
            'key_benefits': self.key_benefits,
            'required_documents': self.required_documents,
            'official_portal_url': self.official_portal_url,
            'helpline_number': self.helpline_number,
            'last_verified_date': self.last_verified_date,
            'is_active': self.is_active
        }


class InsuranceInfo(db.Model):
    __tablename__ = 'insurance_information'
    
    id = db.Column(db.Integer, primary_key=True)
    provider_name = db.Column(db.String(120), nullable=False)
    policy_name = db.Column(db.String(150), nullable=False)
    policy_type = db.Column(db.String(80), default='Health Insurance')
    coverage_amount = db.Column(db.String(50), default='Up to ₹5,00,000')
    key_benefits = db.Column(db.Text, nullable=False)
    common_exclusions = db.Column(db.Text, nullable=False)
    claim_process_steps = db.Column(db.Text, nullable=False)
    official_link = db.Column(db.String(255), nullable=True)
    last_verified_date = db.Column(db.String(30), default='2026-03-01')

    def to_dict(self):
        return {
            'id': self.id,
            'provider_name': self.provider_name,
            'policy_name': self.policy_name,
            'policy_type': self.policy_type,
            'coverage_amount': self.coverage_amount,
            'key_benefits': self.key_benefits,
            'common_exclusions': self.common_exclusions,
            'claim_process_steps': self.claim_process_steps,
            'official_link': self.official_link,
            'last_verified_date': self.last_verified_date
        }


class AnatomyOrgan(db.Model):
    __tablename__ = 'anatomy_organs'
    
    id = db.Column(db.Integer, primary_key=True)
    organ_code = db.Column(db.String(50), unique=True, nullable=False, index=True)  # 'brain', 'heart', 'lungs', 'liver', 'kidneys', 'stomach'
    name_en = db.Column(db.String(80), nullable=False)
    name_hi = db.Column(db.String(80), nullable=False)
    name_mr = db.Column(db.String(80), nullable=False)
    body_system = db.Column(db.String(80), nullable=False)
    location_description_en = db.Column(db.Text, nullable=False)
    location_description_hi = db.Column(db.Text, nullable=False)
    location_description_mr = db.Column(db.Text, nullable=False)
    primary_function_en = db.Column(db.Text, nullable=False)
    primary_function_hi = db.Column(db.Text, nullable=False)
    primary_function_mr = db.Column(db.Text, nullable=False)
    position_x = db.Column(db.Float, default=0.0)
    position_y = db.Column(db.Float, default=0.0)
    position_z = db.Column(db.Float, default=0.0)
    model_type = db.Column(db.String(50), default='procedural')

    diseases = db.relationship('OrganDisease', backref='organ', lazy='dynamic', cascade="all, delete-orphan")

    def to_dict(self):
        return {
            'id': self.id,
            'organ_code': self.organ_code,
            'name_en': self.name_en,
            'name_hi': self.name_hi,
            'name_mr': self.name_mr,
            'body_system': self.body_system,
            'location': {
                'en': self.location_description_en,
                'hi': self.location_description_hi,
                'mr': self.location_description_mr
            },
            'function': {
                'en': self.primary_function_en,
                'hi': self.primary_function_hi,
                'mr': self.primary_function_mr
            },
            'coordinates': {
                'x': self.position_x,
                'y': self.position_y,
                'z': self.position_z
            },
            'diseases': [d.to_dict() for d in self.diseases]
        }


class OrganDisease(db.Model):
    __tablename__ = 'organ_diseases'
    
    id = db.Column(db.Integer, primary_key=True)
    organ_id = db.Column(db.Integer, db.ForeignKey('anatomy_organs.id', ondelete='CASCADE'), nullable=False)
    disease_name_en = db.Column(db.String(120), nullable=False)
    disease_name_hi = db.Column(db.String(120), nullable=False)
    disease_name_mr = db.Column(db.String(120), nullable=False)
    symptoms_en = db.Column(db.Text, nullable=False)
    symptoms_hi = db.Column(db.Text, nullable=False)
    symptoms_mr = db.Column(db.Text, nullable=False)
    causes_en = db.Column(db.Text, nullable=False)
    causes_hi = db.Column(db.Text, nullable=False)
    causes_mr = db.Column(db.Text, nullable=False)
    prevention_en = db.Column(db.Text, nullable=False)
    prevention_hi = db.Column(db.Text, nullable=False)
    prevention_mr = db.Column(db.Text, nullable=False)
    severity_level = db.Column(db.String(30), default='moderate')  # 'mild', 'moderate', 'severe', 'critical'
    educational_disclaimer = db.Column(db.Text, default="Informational guidance only. Not an official medical diagnosis. Seek in-person evaluation from a doctor.")

    def to_dict(self):
        return {
            'id': self.id,
            'organ_id': self.organ_id,
            'name': {
                'en': self.disease_name_en,
                'hi': self.disease_name_hi,
                'mr': self.disease_name_mr
            },
            'symptoms': {
                'en': self.symptoms_en,
                'hi': self.symptoms_hi,
                'mr': self.symptoms_mr
            },
            'causes': {
                'en': self.causes_en,
                'hi': self.causes_hi,
                'mr': self.causes_mr
            },
            'prevention': {
                'en': self.prevention_en,
                'hi': self.prevention_hi,
                'mr': self.prevention_mr
            },
            'severity_level': self.severity_level,
            'educational_disclaimer': self.educational_disclaimer
        }


class Translation(db.Model):
    __tablename__ = 'translations'
    
    id = db.Column(db.Integer, primary_key=True)
    lang_code = db.Column(db.String(10), nullable=False, index=True)  # 'en', 'hi', 'mr'
    namespace = db.Column(db.String(50), default='common')
    translation_key = db.Column(db.String(100), nullable=False)
    translated_text = db.Column(db.Text, nullable=False)

    def to_dict(self):
        return {
            'id': self.id,
            'lang_code': self.lang_code,
            'namespace': self.namespace,
            'translation_key': self.translation_key,
            'translated_text': self.translated_text
        }


class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    action = db.Column(db.String(100), nullable=False)
    target_table = db.Column(db.String(50), nullable=True)
    record_id = db.Column(db.Integer, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    details = db.Column(db.Text, nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'user_email': self.user.email if self.user else 'System',
            'action': self.action,
            'target_table': self.target_table,
            'record_id': self.record_id,
            'ip_address': self.ip_address,
            'details': self.details,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None
        }


# ==============================================================================
# BLOOD DONOR & STOCK FINDER MODELS (TASGAON - BUDHGAON - SANGLI)
# ==============================================================================

class BloodBank(db.Model):
    __tablename__ = 'blood_banks'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(150), nullable=False)
    location = db.Column(db.String(100), nullable=False)  # 'Tasgaon', 'Budhgaon', 'Sangli'
    district = db.Column(db.String(100), default='Sangli')
    address = db.Column(db.String(255), nullable=False)
    phone = db.Column(db.String(50), nullable=False)
    emergency_helpline = db.Column(db.String(50), default='108')
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    operating_hours = db.Column(db.String(100), default='24x7 Emergency Blood Bank')
    verified = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    stocks = db.relationship('BloodStock', backref='blood_bank', lazy='dynamic', cascade='all, delete-orphan')

    def to_dict(self):
        import urllib.parse
        search_query = f"{self.name}, {self.location}, Sangli, Maharashtra"
        maps_url = f"https://www.google.com/maps/search/?api=1&query={urllib.parse.quote(search_query)}"
        return {
            'id': self.id,
            'name': self.name,
            'location': self.location,
            'district': self.district,
            'address': self.address,
            'phone': self.phone,
            'emergency_helpline': self.emergency_helpline,
            'latitude': self.latitude,
            'longitude': self.longitude,
            'operating_hours': self.operating_hours,
            'verified': self.verified,
            'google_maps_url': maps_url,
            'stocks': [s.to_dict() for s in self.stocks]
        }


class BloodStock(db.Model):
    __tablename__ = 'blood_stocks'

    id = db.Column(db.Integer, primary_key=True)
    blood_bank_id = db.Column(db.Integer, db.ForeignKey('blood_banks.id', ondelete='CASCADE'), nullable=False)
    blood_group = db.Column(db.String(10), nullable=False, index=True) # A+, A-, B+, B-, AB+, AB-, O+, O-
    component = db.Column(db.String(50), default='Whole Blood') # Whole Blood, Packed Red Blood Cells, Platelets, Fresh Frozen Plasma
    units_available = db.Column(db.Integer, default=0)
    last_updated = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'blood_bank_id': self.blood_bank_id,
            'blood_group': self.blood_group,
            'component': self.component,
            'units_available': self.units_available,
            'last_updated': self.last_updated.isoformat() if self.last_updated else None
        }


class BloodDonor(db.Model):
    __tablename__ = 'blood_donors'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    blood_group = db.Column(db.String(10), nullable=False, index=True)
    phone = db.Column(db.String(30), nullable=False)
    location = db.Column(db.String(100), nullable=False) # 'Tasgaon', 'Budhgaon', 'Sangli'
    district = db.Column(db.String(100), default='Sangli')
    address = db.Column(db.String(255), nullable=True)
    age = db.Column(db.Integer, default=28)
    gender = db.Column(db.String(20), default='Male')
    last_donation_date = db.Column(db.String(30), nullable=True)
    is_available = db.Column(db.Boolean, default=True)
    verified = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'blood_group': self.blood_group,
            'phone': self.phone,
            'location': self.location,
            'district': self.district,
            'address': self.address,
            'age': self.age,
            'gender': self.gender,
            'last_donation_date': self.last_donation_date,
            'is_available': self.is_available,
            'verified': self.verified,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class BloodRequest(db.Model):
    __tablename__ = 'blood_requests'

    id = db.Column(db.Integer, primary_key=True)
    patient_name = db.Column(db.String(120), nullable=False)
    patient_age = db.Column(db.Integer, nullable=False)
    patient_gender = db.Column(db.String(20), nullable=False)
    required_blood_group = db.Column(db.String(10), nullable=False, index=True)
    units_needed = db.Column(db.Integer, default=1)
    component_type = db.Column(db.String(50), default='Whole Blood')
    hospital_name = db.Column(db.String(200), nullable=False)
    location = db.Column(db.String(100), nullable=False) # 'Tasgaon', 'Budhgaon', 'Sangli'
    urgency = db.Column(db.String(50), default='Urgent within 24h') # 'Immediate Emergency', 'Urgent within 24h', 'Routine Planned'
    reason = db.Column(db.String(255), nullable=True)
    contact_phone = db.Column(db.String(30), nullable=False)
    
    # Parent Records
    father_name = db.Column(db.String(120), nullable=True)
    father_blood_group = db.Column(db.String(10), nullable=True)
    father_phone = db.Column(db.String(30), nullable=True)
    father_willing_donor = db.Column(db.Boolean, default=False)
    
    mother_name = db.Column(db.String(120), nullable=True)
    mother_blood_group = db.Column(db.String(10), nullable=True)
    mother_phone = db.Column(db.String(30), nullable=True)
    mother_willing_donor = db.Column(db.Boolean, default=False)
    
    compatibility_summary = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(30), default='active') # 'active', 'fulfilled', 'cancelled'
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id,
            'patient_name': self.patient_name,
            'patient_age': self.patient_age,
            'patient_gender': self.patient_gender,
            'required_blood_group': self.required_blood_group,
            'units_needed': self.units_needed,
            'component_type': self.component_type,
            'hospital_name': self.hospital_name,
            'location': self.location,
            'urgency': self.urgency,
            'reason': self.reason,
            'contact_phone': self.contact_phone,
            'father': {
                'name': self.father_name,
                'blood_group': self.father_blood_group,
                'phone': self.father_phone,
                'willing_donor': self.father_willing_donor
            },
            'mother': {
                'name': self.mother_name,
                'blood_group': self.mother_blood_group,
                'phone': self.mother_phone,
                'willing_donor': self.mother_willing_donor
            },
            'compatibility_summary': self.compatibility_summary,
            'status': self.status,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
