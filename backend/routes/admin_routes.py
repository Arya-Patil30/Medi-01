import os
import json
from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
from models import (
    db, User, Doctor, HealthcareFacility, GovernmentScheme,
    InsuranceInfo, Appointment, MedicalReport, AuditLog
)
from auth_helper import admin_required
from services.medical_ai_service import process_medical_report, DEMO_SCENARIOS
from services.ocr_service import extract_text_from_file
from services.firebase_service import save_doc_to_firestore

admin_bp = Blueprint('admin_bp', __name__)

@admin_bp.route('/stats', methods=['GET'])
@admin_required
def get_admin_stats(current_user):
    total_users = User.query.count()
    total_patients = User.query.filter_by(role='patient').count()
    total_doctors = Doctor.query.count()
    total_appointments = Appointment.query.count()
    total_facilities = HealthcareFacility.query.count()
    total_reports = MedicalReport.query.count()
    total_schemes = GovernmentScheme.query.count()
    total_insurance = InsuranceInfo.query.count()

    recent_logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).limit(15).all()

    return jsonify({
        'stats': {
            'total_users': total_users,
            'total_patients': total_patients,
            'total_doctors': total_doctors,
            'total_appointments': total_appointments,
            'total_facilities': total_facilities,
            'total_reports': total_reports,
            'total_schemes': total_schemes,
            'total_insurance': total_insurance
        },
        'recent_audit_logs': [l.to_dict() for l in recent_logs]
    }), 200


@admin_bp.route('/users', methods=['GET'])
@admin_required
def get_all_users(current_user):
    users = User.query.order_by(User.created_at.desc()).all()
    # Note: Medical records are protected. We return high-level profile info, not raw reports.
    return jsonify({
        'count': len(users),
        'users': [u.to_dict() for u in users]
    }), 200


@admin_bp.route('/users/<int:user_id>/toggle-status', methods=['PUT'])
@admin_required
def toggle_user_status(current_user, user_id):
    target_user = User.query.get_or_404(user_id)
    if target_user.id == current_user.id:
        return jsonify({'error': 'Cannot deactivate own admin account'}), 400

    target_user.is_active = not target_user.is_active
    
    log = AuditLog(
        user_id=current_user.id,
        action='USER_STATUS_TOGGLED',
        target_table='users',
        record_id=target_user.id,
        ip_address=request.remote_addr,
        details=f"Admin set user {target_user.email} active status to: {target_user.is_active}"
    )
    db.session.add(log)
    db.session.commit()

    return jsonify({
        'message': f"User status set to {'Active' if target_user.is_active else 'Inactive'}",
        'user': target_user.to_dict()
    }), 200


@admin_bp.route('/audit-logs', methods=['GET'])
@admin_required
def get_audit_logs(current_user):
    page = request.args.get('page', 1, type=int)
    limit = request.args.get('limit', 50, type=int)
    logs = AuditLog.query.order_by(AuditLog.timestamp.desc()).paginate(page=page, per_page=limit, error_out=False)

    return jsonify({
        'total': logs.total,
        'pages': logs.pages,
        'current_page': logs.page,
        'logs': [l.to_dict() for l in logs.items]
    }), 200


@admin_bp.route('/facilities', methods=['POST'])
@admin_required
def create_facility(current_user):
    data = request.get_json() or {}
    facility = HealthcareFacility(
        name=data.get('name'),
        facility_type=data.get('facility_type', 'clinic'),
        address=data.get('address'),
        village_town=data.get('village_town'),
        district=data.get('district', 'Pune'),
        pin_code=data.get('pin_code'),
        latitude=float(data.get('latitude', 18.5204)),
        longitude=float(data.get('longitude', 73.8567)),
        phone=data.get('phone', ''),
        emergency_helpline=data.get('emergency_helpline', '108'),
        opening_hours=data.get('opening_hours', '24x7'),
        verified=bool(data.get('verified', True)),
        services_summary=data.get('services_summary', '')
    )
    db.session.add(facility)
    db.session.commit()

    log = AuditLog(
        user_id=current_user.id,
        action='FACILITY_CREATED',
        target_table='healthcare_facilities',
        record_id=facility.id,
        ip_address=request.remote_addr,
        details=f"Created facility: {facility.name}"
    )
    db.session.add(log)
    db.session.commit()

    return jsonify({'message': 'Facility created successfully', 'facility': facility.to_dict()}), 201


@admin_bp.route('/facilities/<int:facility_id>', methods=['PUT', 'DELETE'])
@admin_required
def manage_facility(current_user, facility_id):
    facility = HealthcareFacility.query.get_or_404(facility_id)
    if request.method == 'DELETE':
        db.session.delete(facility)
        log = AuditLog(
            user_id=current_user.id,
            action='FACILITY_DELETED',
            target_table='healthcare_facilities',
            record_id=facility_id,
            ip_address=request.remote_addr,
            details=f"Deleted facility id {facility_id}"
        )
        db.session.add(log)
        db.session.commit()
        return jsonify({'message': 'Facility deleted successfully'}), 200

    data = request.get_json() or {}
    for field in ['name', 'facility_type', 'address', 'village_town', 'district', 'pin_code', 'phone', 'emergency_helpline', 'opening_hours', 'services_summary']:
        if field in data:
            setattr(facility, field, data[field])
    if 'verified' in data:
        facility.verified = bool(data['verified'])
    if 'latitude' in data:
        facility.latitude = float(data['latitude'])
    if 'longitude' in data:
        facility.longitude = float(data['longitude'])

    log = AuditLog(
        user_id=current_user.id,
        action='FACILITY_UPDATED',
        target_table='healthcare_facilities',
        record_id=facility.id,
        ip_address=request.remote_addr,
        details=f"Updated facility: {facility.name}"
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({'message': 'Facility updated successfully', 'facility': facility.to_dict()}), 200


@admin_bp.route('/schemes', methods=['GET', 'POST'])
@admin_required
def create_or_list_schemes(current_user):
    if request.method == 'GET':
        schemes = GovernmentScheme.query.order_by(GovernmentScheme.id.asc()).all()
        return jsonify({
            'count': len(schemes),
            'schemes': [s.to_dict() for s in schemes]
        }), 200

    data = request.get_json() or {}
    scheme = GovernmentScheme(
        scheme_name=data.get('scheme_name'),
        scheme_name_hi=data.get('scheme_name_hi'),
        scheme_name_mr=data.get('scheme_name_mr'),
        scheme_code=data.get('scheme_code') or f"SCH-{GovernmentScheme.query.count() + 101}",
        authority_level=data.get('authority_level', 'Central'),
        state_name=data.get('state_name', 'All India'),
        description=data.get('description', ''),
        description_hi=data.get('description_hi'),
        description_mr=data.get('description_mr'),
        eligibility_criteria=data.get('eligibility_criteria', ''),
        key_benefits=data.get('key_benefits', ''),
        required_documents=data.get('required_documents', ''),
        official_portal_url=data.get('official_portal_url', 'https://beneficiary.nha.gov.in'),
        helpline_number=data.get('helpline_number', '14555'),
        last_verified_date=data.get('last_verified_date', '2026-04-01'),
        is_active=bool(data.get('is_active', True))
    )
    db.session.add(scheme)
    db.session.commit()

    log = AuditLog(
        user_id=current_user.id,
        action='SCHEME_CREATED',
        target_table='government_schemes',
        record_id=scheme.id,
        ip_address=request.remote_addr,
        details=f"Created government scheme: {scheme.scheme_name}"
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({'message': 'Scheme created successfully', 'scheme': scheme.to_dict()}), 201


@admin_bp.route('/insurance', methods=['GET', 'POST'])
@admin_required
def create_or_list_insurance(current_user):
    if request.method == 'GET':
        policies = InsuranceInfo.query.order_by(InsuranceInfo.id.asc()).all()
        return jsonify({
            'count': len(policies),
            'insurance_policies': [p.to_dict() for p in policies]
        }), 200

    data = request.get_json() or {}
    policy = InsuranceInfo(
        provider_name=data.get('provider_name', 'Public Sector Health Insurer'),
        policy_name=data.get('policy_name'),
        policy_type=data.get('policy_type', 'Health Insurance'),
        coverage_amount=data.get('coverage_amount', 'Up to ₹5,00,000'),
        key_benefits=data.get('key_benefits', ''),
        common_exclusions=data.get('common_exclusions', ''),
        claim_process_steps=data.get('claim_process_steps', ''),
        official_link=data.get('official_link', 'https://irdai.gov.in'),
        last_verified_date=data.get('last_verified_date', '2026-04-01')
    )
    db.session.add(policy)
    db.session.commit()

    log = AuditLog(
        user_id=current_user.id,
        action='INSURANCE_CREATED',
        target_table='insurance_information',
        record_id=policy.id,
        ip_address=request.remote_addr,
        details=f"Created insurance policy: {policy.policy_name}"
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({'message': 'Insurance policy created successfully', 'policy': policy.to_dict()}), 201


@admin_bp.route('/insurance/<int:insurance_id>', methods=['PUT', 'DELETE'])
@admin_required
def manage_insurance(current_user, insurance_id):
    policy = InsuranceInfo.query.get_or_404(insurance_id)
    if request.method == 'DELETE':
        db.session.delete(policy)
        log = AuditLog(
            user_id=current_user.id,
            action='INSURANCE_DELETED',
            target_table='insurance_information',
            record_id=insurance_id,
            ip_address=request.remote_addr,
            details=f"Deleted insurance policy id {insurance_id}"
        )
        db.session.add(log)
        db.session.commit()
        return jsonify({'message': 'Insurance policy deleted successfully'}), 200

    data = request.get_json() or {}
    for field in ['provider_name', 'policy_name', 'policy_type', 'coverage_amount',
                  'key_benefits', 'common_exclusions', 'claim_process_steps', 'official_link', 'last_verified_date']:
        if field in data:
            setattr(policy, field, data[field])
    log = AuditLog(
        user_id=current_user.id,
        action='INSURANCE_UPDATED',
        target_table='insurance_information',
        record_id=policy.id,
        ip_address=request.remote_addr,
        details=f"Updated insurance policy: {policy.policy_name}"
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({'message': 'Insurance policy updated successfully', 'policy': policy.to_dict()}), 200


@admin_bp.route('/schemes/<int:scheme_id>', methods=['PUT', 'DELETE'])
@admin_required
def manage_scheme(current_user, scheme_id):
    scheme = GovernmentScheme.query.get_or_404(scheme_id)
    if request.method == 'DELETE':
        scheme.is_active = False
        log = AuditLog(
            user_id=current_user.id,
            action='SCHEME_DEACTIVATED',
            target_table='government_schemes',
            record_id=scheme_id,
            ip_address=request.remote_addr,
            details=f"Deactivated scheme id {scheme_id}"
        )
        db.session.add(log)
        db.session.commit()
        return jsonify({'message': 'Scheme deactivated successfully'}), 200

    data = request.get_json() or {}
    for field in ['scheme_name', 'scheme_name_hi', 'scheme_name_mr', 'scheme_code', 'authority_level',
                  'state_name', 'description', 'description_hi', 'description_mr', 'eligibility_criteria',
                  'key_benefits', 'required_documents', 'official_portal_url', 'helpline_number', 'last_verified_date']:
        if field in data:
            setattr(scheme, field, data[field])
    if 'is_active' in data:
        scheme.is_active = bool(data['is_active'])

    log = AuditLog(
        user_id=current_user.id,
        action='SCHEME_UPDATED',
        target_table='government_schemes',
        record_id=scheme.id,
        ip_address=request.remote_addr,
        details=f"Updated scheme: {scheme.scheme_name}"
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({'message': 'Scheme updated successfully', 'scheme': scheme.to_dict()}), 200


@admin_bp.route('/doctors', methods=['POST'])
@admin_required
def create_doctor(current_user):
    data = request.get_json() or {}
    import json
    slots = data.get('available_time_slots', ["09:00 AM", "11:00 AM", "02:30 PM", "05:00 PM"])
    slots_json = json.dumps(slots) if isinstance(slots, list) else slots

    doctor = Doctor(
        name=data.get('name'),
        specialization_id=int(data.get('specialization_id', 1)),
        qualification=data.get('qualification', 'MBBS'),
        experience_years=int(data.get('experience_years', 5)),
        hospital_affiliation=data.get('hospital_affiliation', 'General Hospital'),
        consultation_fee=int(data.get('consultation_fee', 300)),
        available_days=data.get('available_days', 'Mon, Tue, Wed, Thu, Fri'),
        available_time_slots=slots_json,
        location=data.get('location', 'City Center'),
        district=data.get('district', 'Pune'),
        pin_code=data.get('pin_code', '411001'),
        languages_spoken=data.get('languages_spoken', 'English, Hindi, Marathi'),
        bio=data.get('bio', ''),
        verified=bool(data.get('verified', True))
    )
    db.session.add(doctor)
    db.session.commit()

    log = AuditLog(
        user_id=current_user.id,
        action='DOCTOR_CREATED',
        target_table='doctors',
        record_id=doctor.id,
        ip_address=request.remote_addr,
        details=f"Added doctor: {doctor.name}"
    )
    db.session.add(log)
    db.session.commit()
    return jsonify({'message': 'Doctor added successfully', 'doctor': doctor.to_dict()}), 201


def compute_patient_urgency(patient_id):
    reports = MedicalReport.query.filter_by(patient_id=patient_id).all()
    if not reports:
        return 'Routine'
    severities = [r.severity.lower() for r in reports if r.severity]
    if any('critical' in s for s in severities):
        return 'Critical'
    if any('severe' in s for s in severities):
        return 'Severe'
    if any('moderate' in s for s in severities):
        return 'Moderate'
    return 'Routine'


@admin_bp.route('/patients', methods=['GET'])
@admin_required
def get_all_enrolled_patients(current_user):
    """
    Returns directory of all enrolled patients with their demographic summary,
    number of reports, latest medical finding, and computed clinical urgency level.
    """
    patients = User.query.filter_by(role='patient').order_by(User.created_at.desc()).all()
    patient_list = []

    for p in patients:
        profile = p.patient_profile
        reports = MedicalReport.query.filter_by(patient_id=p.id).order_by(MedicalReport.uploaded_at.desc()).all()
        appts = Appointment.query.filter_by(patient_id=p.id).order_by(Appointment.appointment_date.desc()).all()
        urgency = compute_patient_urgency(p.id)
        latest_rep = reports[0].to_dict() if reports else None
        latest_appt = appts[0].to_dict() if appts else None

        patient_list.append({
            'id': p.id,
            'full_name': p.full_name,
            'email': p.email,
            'phone': p.phone or (profile.emergency_contact_phone if profile else ''),
            'is_active': p.is_active,
            'gender': profile.gender if profile else 'Not Specified',
            'date_of_birth': profile.date_of_birth if profile else '',
            'blood_group': profile.blood_group if profile else 'Unknown',
            'village_town': profile.village_town if profile else '',
            'district': profile.district if profile else 'Sangli',
            'chronic_conditions': profile.chronic_conditions if profile else 'None recorded',
            'allergies': profile.allergies if profile else 'None recorded',
            'emergency_contact_name': profile.emergency_contact_name if profile else '',
            'emergency_contact_phone': profile.emergency_contact_phone if profile else '',
            'enrolled_at': p.created_at.isoformat() if p.created_at else None,
            'urgency': urgency,
            'reports_count': len(reports),
            'appointments_count': len(appts),
            'latest_report': latest_rep,
            'latest_appointment': latest_appt
        })

    urgency_weights = {'Critical': 1, 'Severe': 2, 'Moderate': 3, 'Routine': 4}
    patient_list.sort(key=lambda x: urgency_weights.get(x['urgency'], 5))

    stats = {
        'total_enrolled': len(patient_list),
        'critical_count': sum(1 for p in patient_list if p['urgency'] == 'Critical'),
        'severe_count': sum(1 for p in patient_list if p['urgency'] == 'Severe'),
        'moderate_count': sum(1 for p in patient_list if p['urgency'] == 'Moderate'),
        'routine_count': sum(1 for p in patient_list if p['urgency'] == 'Routine'),
    }

    return jsonify({
        'stats': stats,
        'count': len(patient_list),
        'patients': patient_list
    }), 200


@admin_bp.route('/patients/<int:patient_id>/history', methods=['GET'])
@admin_required
def get_admin_patient_history(current_user, patient_id):
    patient = User.query.get_or_404(patient_id)
    profile = patient.patient_profile
    reports = MedicalReport.query.filter_by(patient_id=patient_id).order_by(MedicalReport.uploaded_at.desc()).all()
    appts = Appointment.query.filter_by(patient_id=patient_id).order_by(Appointment.appointment_date.desc()).all()
    urgency = compute_patient_urgency(patient_id)

    return jsonify({
        'patient': patient.to_dict(),
        'profile': profile.to_dict() if profile else None,
        'urgency': urgency,
        'reports': [r.to_dict() for r in reports],
        'appointments': [a.to_dict() for a in appts]
    }), 200


@admin_bp.route('/reports/upload-for-patient', methods=['POST'])
@admin_required
def upload_report_for_patient(current_user):
    """
    Enables Administrator to load / upload clinical lab reports or test data
    directly into an enrolled patient's persistent medical records.
    """
    patient_id = request.form.get('patient_id', type=int) or (request.json.get('patient_id') if request.is_json else None)
    if not patient_id:
        return jsonify({'error': 'Enrolled patient ID is required.'}), 400

    target_patient = User.query.get(patient_id)
    if not target_patient or target_patient.role != 'patient':
        return jsonify({'error': 'Target patient not found or is not an enrolled patient.'}), 404

    json_data = request.get_json(silent=True) or {}
    title = json_data.get('title') or request.form.get('title')
    modality = json_data.get('modality') or json_data.get('report_type') or request.form.get('modality') or request.form.get('report_type')
    scenario_id = json_data.get('scenario_id') or request.form.get('scenario_id')
    manual_text = json_data.get('text') or json_data.get('extracted_text') or request.form.get('text', '')
    bone_part_hint = json_data.get('bone_part') or request.form.get('bone_part')
    raw_manual_data = json_data.get('manual_data') or request.form.get('manual_data')
    manual_dict = raw_manual_data if isinstance(raw_manual_data, dict) else None
    if isinstance(raw_manual_data, str) and raw_manual_data.strip():
        try:
            manual_dict = json.loads(raw_manual_data)
        except Exception:
            manual_dict = None
    file = request.files.get('file') if not request.is_json else None

    extracted_text = manual_text or ""
    file_path = None
    filename_hint = title or ""
    is_radiograph = False
    is_image_upload = False
    visual_bone_part = None
    visual_anatomy = None
    vision_result = None
    file_info = None

    # If scenario_id provided, load authentic clinical scenario data
    if scenario_id and scenario_id in DEMO_SCENARIOS:
        scenario = DEMO_SCENARIOS[scenario_id]
        extracted_text = scenario['text']
        filename_hint = scenario['filename']
        modality = scenario['modality']
        if not title:
            title = scenario['title']
        file_path = f"admin_loaded_{scenario['filename']}"

    elif file:
        import logging
        from services.radiology_service import (
            is_radiograph_image,
            interpret_medical_image_evidence,
            SUPPORTED_IMAGE_EXTENSIONS,
        )
        from services.ocr_service import extract_text_from_file_detailed
        from services.image_utils import (
            parse_optional_positive_int,
            verify_uploaded_file_bytes,
            log_upload_stage_event,
        )
        import uuid
        filename = f"admin_loaded_patient_{patient_id}_{uuid.uuid4().hex[:8]}_{secure_filename(file.filename)}"
        full_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
        os.makedirs(current_app.config['UPLOAD_FOLDER'], exist_ok=True)
        if hasattr(file, 'stream') and hasattr(file.stream, 'seek'):
            try:
                file.stream.seek(0)
            except Exception:
                pass
        file.save(full_path)
        file_path = filename
        filename_hint = f"{file.filename} {title or ''}".strip()

        ext_dot = os.path.splitext(full_path or '')[1].lower()
        upload_mime = (
            request.form.get('original_mime_type')
            or getattr(file, 'mimetype', None)
            or 'unknown'
        )
        original_size = parse_optional_positive_int(request.form.get('original_file_size'))
        expected_upload_size = parse_optional_positive_int(request.form.get('upload_file_size'))
        size_ok, received_size, size_err = verify_uploaded_file_bytes(
            full_path,
            original_size=original_size,
            expected_upload_size=expected_upload_size,
            mime_type=upload_mime,
            file_ext=ext_dot,
            stage='admin_file_save',
        )
        if not size_ok:
            try:
                if os.path.exists(full_path):
                    os.remove(full_path)
            except Exception:
                pass
            return jsonify(size_err), 400

        ocr_detail = extract_text_from_file_detailed(full_path)
        if ocr_detail.get('error'):
            log_upload_stage_event(
                logging.ERROR,
                ocr_detail.get('processing_stage') or 'admin_ocr_and_decode',
                ocr_detail.get('message') or str(ocr_detail.get('error')),
                original_size=original_size,
                expected_upload_size=expected_upload_size,
                received_size=received_size,
                mime_type=upload_mime,
                file_ext=ext_dot,
                extra=f"error_code={ocr_detail.get('error_code')}",
            )
            try:
                if os.path.exists(full_path):
                    os.remove(full_path)
            except Exception:
                pass
            return jsonify({
                'error': ocr_detail.get('error_code') or 'File Processing Error',
                'message': ocr_detail.get('message') or ocr_detail.get('error'),
            }), 400

        is_image_upload = ext_dot in SUPPORTED_IMAGE_EXTENSIONS
        if is_image_upload:
            vision_result = interpret_medical_image_evidence(full_path)
            is_radiograph = bool(
                vision_result.get('status') == 'ok'
                and vision_result.get('image_category') in ('xray', 'mri', 'ct_scan', 'ultrasound')
            ) or is_radiograph_image(full_path)
            if vision_result.get('status') == 'ok':
                reg = vision_result.get('anatomical_region')
                visual_anatomy = {
                    'region': reg,
                    'confidence': vision_result.get('confidence', 0.0),
                    'confidence_label': vision_result.get('confidence_label', 'low'),
                    'quality': {
                        'quality': vision_result.get('image_quality', 'moderate'),
                        'issues': vision_result.get('quality_notes', []),
                    },
                    'source': 'gemini_vision',
                }
                if not bone_part_hint and reg and reg != 'uncertain':
                    visual_bone_part = reg

        file_text = ocr_detail.get('text') or ''
        if file_text:
            extracted_text = f"{extracted_text}\n{file_text}".strip()

        file_info = {
            'filename': file.filename,
            'format': ocr_detail.get('file_format') or os.path.splitext(file.filename or '')[1].lstrip('.').upper(),
            'page_count': ocr_detail.get('page_count', 1),
            'pages_processed': ocr_detail.get('pages_processed', 1),
            'digital_pages': ocr_detail.get('digital_pages', 0),
            'ocr_pages': ocr_detail.get('ocr_pages', 0),
            'size_bytes': os.path.getsize(full_path) if os.path.exists(full_path) else 0,
        }

    # Process through Medical AI Service
    analysis = process_medical_report(
        text=extracted_text,
        filename=filename_hint,
        user_specified_modality=modality,
        manual_data=manual_dict,
        is_radiograph=is_radiograph,
        bone_part_hint=bone_part_hint,
        visual_bone_part=visual_bone_part,
        visual_anatomy=visual_anatomy,
        file_info=file_info,
        vision_result=vision_result,
        is_image_upload=is_image_upload,
    )

    detected_modality = analysis.get('modality', modality or 'blood_test')
    severity = analysis.get('severity', 'Normal')
    affected_organ = analysis.get('affected_organ') or 'general'
    condition_name = analysis.get('condition_name', title or 'Medical Investigation')
    specialist_recommended = analysis.get('specialist_recommended', 'General Physician')
    parameters = analysis.get('parameters', [])
    multilingual_summary = analysis.get('simple_explanation', {})

    report = MedicalReport(
        patient_id=target_patient.id,
        title=title or condition_name,
        report_type=analysis.get('modality_display', detected_modality.capitalize()),
        modality=detected_modality,
        severity=severity,
        affected_organ=affected_organ,
        condition_name=condition_name,
        specialist_recommended=specialist_recommended,
        file_path=file_path,
        extracted_text=extracted_text,
        structured_data=json.dumps(parameters),
        multilingual_summary=json.dumps(multilingual_summary),
        analysis_json=json.dumps(analysis),
        disclaimer=analysis.get('disclaimer')
    )
    db.session.add(report)
    db.session.flush()

    log = AuditLog(
        user_id=current_user.id,
        action='ADMIN_PATIENT_REPORT_LOADED',
        target_table='medical_reports',
        record_id=report.id,
        ip_address=request.remote_addr,
        details=f"Admin {current_user.full_name} loaded {detected_modality.upper()} report for patient {target_patient.full_name}: {condition_name} ({severity})"
    )
    db.session.add(log)
    db.session.commit()

    report_dict = report.to_dict()
    save_doc_to_firestore('medical_reports', report.id, report_dict)

    return jsonify({
        'message': f"Report successfully loaded for enrolled patient {target_patient.full_name}.",
        'patient': target_patient.to_dict(),
        'report': report_dict
    }), 201


@admin_bp.route('/load-patient-data', methods=['POST'])
@admin_required
def load_patient_dataset(current_user):
    """
    1-Click loading of verified clinical benchmark datasets directly into any selected enrolled patient.
    """
    data = request.get_json() or {}
    patient_id = data.get('patient_id')
    scenario_id = data.get('scenario_id', 'blood_diabetic_panel')

    if not patient_id:
        return jsonify({'error': 'Patient ID is required.'}), 400

    target_patient = User.query.get(patient_id)
    if not target_patient or target_patient.role != 'patient':
        return jsonify({'error': 'Enrolled patient not found.'}), 404

    scenario = DEMO_SCENARIOS.get(scenario_id)
    if not scenario:
        return jsonify({'error': 'Clinical scenario dataset not found.', 'available': list(DEMO_SCENARIOS.keys())}), 400

    analysis = process_medical_report(
        text=scenario['text'],
        filename=scenario['filename'],
        user_specified_modality=scenario['modality']
    )

    report = MedicalReport(
        patient_id=target_patient.id,
        title=scenario['title'],
        report_type=analysis.get('modality_display', scenario['modality'].capitalize()),
        modality=analysis.get('modality', scenario['modality']),
        severity=analysis.get('severity', 'Normal'),
        affected_organ=analysis.get('affected_organ', 'heart'),
        condition_name=analysis.get('condition_name', scenario['title']),
        specialist_recommended=analysis.get('specialist_recommended', 'General Physician'),
        file_path=f"demo_{scenario['filename']}",
        extracted_text=scenario['text'],
        structured_data=json.dumps(analysis.get('parameters', [])),
        multilingual_summary=json.dumps(analysis.get('simple_explanation', {})),
        analysis_json=json.dumps(analysis),
        disclaimer=analysis.get('disclaimer')
    )
    db.session.add(report)
    db.session.flush()

    log = AuditLog(
        user_id=current_user.id,
        action='ADMIN_DATASET_LOADED',
        target_table='medical_reports',
        record_id=report.id,
        ip_address=request.remote_addr,
        details=f"Admin loaded dataset {scenario_id} for enrolled patient {target_patient.full_name}"
    )
    db.session.add(log)
    db.session.commit()

    report_dict = report.to_dict()
    save_doc_to_firestore('medical_reports', report.id, report_dict)

    return jsonify({
        'message': f"Clinical dataset '{scenario['title']}' loaded successfully for {target_patient.full_name}.",
        'patient': target_patient.to_dict(),
        'report': report_dict
    }), 201


