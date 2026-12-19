import os
import json
import uuid
import logging
from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
from models import db, MedicalReport, AuditLog
from auth_helper import token_required, optional_token
from services.ocr_service import extract_text_from_file, extract_text_from_file_detailed
from services.image_utils import (
    parse_optional_positive_int,
    verify_uploaded_file_bytes,
    log_upload_stage_event,
)
from services.radiology_service import (
    is_radiograph_image,
    detect_radiograph_anatomy_v2,
    interpret_medical_image_evidence,
    SUPPORTED_IMAGE_EXTENSIONS,
)
from services.gemini_vision_service import (
    format_vision_lab_tests_as_text,
    is_gemini_vision_configured,
)
from services.medical_ai_service import process_medical_report, DEMO_SCENARIOS
from services.firebase_service import save_doc_to_firestore
from datetime import datetime

report_bp = Blueprint('report_bp', __name__)

MIMETYPE_EXT_MAP = {
    'application/pdf': 'pdf',
    'image/png': 'png',
    'image/jpeg': 'jpg',
    'image/jpg': 'jpg',
    'image/pjpeg': 'jpg',
    'image/webp': 'webp',
    'image/bmp': 'bmp',
    'image/tiff': 'tiff',
}


def allowed_file(filename):
    return '.' in (filename or '') and filename.rsplit('.', 1)[1].lower() in current_app.config['ALLOWED_EXTENSIONS']


def _resolve_upload_filename(file_storage):
    """Ensures uploaded mobile files/blobs have a valid extension when mimetype is known."""
    raw_name = (getattr(file_storage, 'filename', None) or '').strip()
    if raw_name and allowed_file(raw_name):
        return raw_name
    mimetype = (getattr(file_storage, 'mimetype', None) or '').split(';')[0].strip().lower()
    inferred_ext = MIMETYPE_EXT_MAP.get(mimetype)
    if inferred_ext and inferred_ext in current_app.config['ALLOWED_EXTENSIONS']:
        stem = secure_filename(os.path.splitext(raw_name)[0] if raw_name else '') or 'mobile_report'
        return f"{stem}.{inferred_ext}"
    return raw_name


def infer_xray_bone_part_from_image(file_path):
    """Backwards-compatible wrapper delegating to v2 anatomical classifier."""
    res = detect_radiograph_anatomy_v2(file_path)
    region = res.get('region')
    return None if (not region or region == 'uncertain') else region


@report_bp.route('/upload', methods=['POST'])
@report_bp.route('/analyze', methods=['POST'])
@optional_token
def upload_and_analyze_report(current_user):
    json_data = request.get_json(silent=True) or {}
    title = json_data.get('title') or request.form.get('title', 'Medical Investigation Report')
    report_type = json_data.get('report_type') or request.form.get('report_type')
    modality = json_data.get('modality') or request.form.get('modality')
    bone_part_hint = json_data.get('bone_part') or request.form.get('bone_part')
    firebase_url = json_data.get('firebase_url') or request.form.get('firebase_url')
    manual_text = json_data.get('text', '') or request.form.get('text', '')
    
    raw_manual_data = json_data.get('manual_data') or request.form.get('manual_data')
    manual_dict = None
    if isinstance(raw_manual_data, dict):
        manual_dict = raw_manual_data
    elif isinstance(raw_manual_data, str) and raw_manual_data.strip():
        try:
            manual_dict = json.loads(raw_manual_data)
        except Exception:
            manual_dict = None

    file = request.files.get('file')
    extracted_text = manual_text or ""
    file_path = firebase_url if firebase_url else None
    resolved_filename = _resolve_upload_filename(file) if file else ''
    filename_hint = f"{resolved_filename} {title}".strip() if file else (title or "")
    is_radiograph = False
    is_image_upload = False
    visual_bone_part = None
    visual_anatomy = None
    vision_result = None
    file_info = None

    if file and (file.filename or resolved_filename):
        if not allowed_file(resolved_filename):
            return jsonify({
                'error': 'Unsupported file format',
                'message': 'Unsupported file type. Please upload a PDF, PNG, JPG, JPEG, or WebP report.'
            }), 400
        else:
            os.makedirs(current_app.config['UPLOAD_FOLDER'], exist_ok=True)
            user_prefix = f"user_{current_user.id}_" if current_user else "guest_"
            safe_name = secure_filename(resolved_filename) or 'uploaded_report'
            unique_tag = uuid.uuid4().hex[:8]
            filename = f"{user_prefix}{unique_tag}_{safe_name}"
            full_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)

            # Rewind upload stream if seekable so zero leading bytes are missed
            if hasattr(file, 'stream') and hasattr(file.stream, 'seek'):
                try:
                    file.stream.seek(0)
                except Exception:
                    pass
            file.save(full_path)
            file_path = filename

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
                stage='file_save',
            )
            if not size_ok:
                try:
                    if os.path.exists(full_path):
                        os.remove(full_path)
                except Exception:
                    pass
                return jsonify(size_err), 400

            # Inspect file integrity, page count, and extract digital/OCR text in strict page order
            ocr_detail = extract_text_from_file_detailed(full_path)
            if ocr_detail.get('error'):
                log_upload_stage_event(
                    logging.ERROR,
                    ocr_detail.get('processing_stage') or 'ocr_and_decode',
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
                if vision_result.get('status') in ('corrupted_image', 'error'):
                    log_upload_stage_event(
                        logging.WARNING,
                        'vision_interpretation',
                        vision_result.get('message') or 'Vision stage issue',
                        original_size=original_size,
                        expected_upload_size=expected_upload_size,
                        received_size=received_size,
                        mime_type=upload_mime,
                        file_ext=ext_dot,
                        extra=f"status={vision_result.get('status')}",
                    )
                is_radiograph = bool(
                    vision_result.get('status') == 'ok'
                    and vision_result.get('image_category') in ('xray', 'mri', 'ct_scan', 'ultrasound')
                ) or is_radiograph_image(full_path)
                if vision_result.get('status') == 'ok':
                    v_reg = vision_result.get('anatomical_region')
                    visual_anatomy = {
                        'region': v_reg,
                        'confidence': vision_result.get('confidence', 0.0),
                        'confidence_label': vision_result.get('confidence_label', 'low'),
                        'quality': {
                            'quality': vision_result.get('image_quality', 'moderate'),
                            'issues': vision_result.get('quality_notes', []),
                        },
                        'source': 'gemini_vision',
                    }
                    if not bone_part_hint and v_reg and v_reg != 'uncertain':
                        visual_bone_part = v_reg

            file_text = ocr_detail.get('text') or ''
            vision_lab_text = ''
            if is_image_upload and isinstance(vision_result, dict) and vision_result.get('status') == 'ok':
                vision_lab_text = format_vision_lab_tests_as_text(vision_result)
            elif ext_dot == '.pdf' and (ocr_detail.get('ocr_pages') or len(file_text.strip()) < 60) and is_gemini_vision_configured():
                # Scanned PDF fallback/enrichment via Gemini Vision on embedded page images (up to 5 pages)
                try:
                    import pypdf
                    pdf_reader = pypdf.PdfReader(full_path)
                    merged_tests = []
                    merged_pts = []
                    scanned_page_nums = set(ocr_detail.get('ocr_pages') or range(1, min(len(pdf_reader.pages), 5) + 1))
                    pages_checked = 0
                    for pg_i, pg in enumerate(pdf_reader.pages, start=1):
                        if pg_i not in scanned_page_nums or pages_checked >= 5:
                            continue
                        for im_i, im_file in enumerate(list(getattr(pg, 'images', []) or [])[:2]):
                            tmp_pg_path = f"{full_path}_p{pg_i}_{im_i}.png"
                            try:
                                with open(tmp_pg_path, 'wb') as tf:
                                    tf.write(im_file.data)
                                pg_vis = interpret_medical_image_evidence(tmp_pg_path)
                                if isinstance(pg_vis, dict) and pg_vis.get('status') == 'ok':
                                    if vision_result is None:
                                        vision_result = pg_vis
                                    if pg_vis.get('image_category') in ('lab_report', 'urine_report'):
                                        merged_tests.extend(pg_vis.get('extracted_lab_tests') or [])
                                        merged_pts.extend(pg_vis.get('report_important_points') or [])
                            finally:
                                if os.path.exists(tmp_pg_path):
                                    try:
                                        os.remove(tmp_pg_path)
                                    except Exception:
                                        pass
                        pages_checked += 1
                    if isinstance(vision_result, dict) and (merged_tests or merged_pts):
                        vision_result['extracted_lab_tests'] = merged_tests
                        vision_result['report_important_points'] = merged_pts
                        vision_lab_text = format_vision_lab_tests_as_text(vision_result)
                except Exception:
                    pass

            if vision_lab_text:
                extracted_text = f"{extracted_text}\n{vision_lab_text}".strip()
            if file_text:
                extracted_text = f"{extracted_text}\n{file_text}".strip()

            file_info = {
                'filename': resolved_filename or safe_name,
                'format': ocr_detail.get('file_format') or os.path.splitext(resolved_filename or safe_name)[1].lstrip('.').upper(),
                'mime_type': upload_mime,
                'page_count': ocr_detail.get('page_count', 1),
                'pages_processed': ocr_detail.get('pages_processed', 1),
                'digital_pages': ocr_detail.get('digital_pages', 0),
                'ocr_pages': ocr_detail.get('ocr_pages', 0),
                'size_bytes': received_size,
                'received_size_bytes': received_size,
                'original_size_bytes': original_size if original_size is not None else received_size,
                'upload_size_verified': True,
                'recovered_truncated_stream': bool((ocr_detail.get('image_decode') or {}).get('recovered_truncated')),
            }

    # Process through Medical AI Service (guarantees Vision-first modality & independent safety gate)
    analysis = process_medical_report(
        text=extracted_text,
        filename=filename_hint,
        user_specified_modality=modality or report_type,
        manual_data=manual_dict,
        is_radiograph=is_radiograph,
        bone_part_hint=bone_part_hint,
        visual_bone_part=visual_bone_part,
        visual_anatomy=visual_anatomy,
        file_info=file_info,
        vision_result=vision_result,
        is_image_upload=is_image_upload,
    )

    detected_modality = analysis.get('modality', 'blood_test')
    severity = analysis.get('severity', 'Normal')
    affected_organ = analysis.get('affected_organ') or 'general'
    condition_name = analysis.get('condition_name', 'Medical Report Finding')
    specialist_recommended = analysis.get('specialist_recommended', 'General Physician')
    parameters = analysis.get('parameters', [])
    multilingual_summary = analysis.get('simple_explanation', {})

    # If user is authenticated, save to database and write audit log
    if current_user:
        report = MedicalReport(
            patient_id=current_user.id,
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
            action='REPORT_ANALYZED',
            target_table='medical_reports',
            record_id=report.id,
            ip_address=request.remote_addr,
            details=f"Analyzed {detected_modality.upper()} report (id={analysis.get('request_analysis_id', '')[:8]}, severity={severity})"
        )
        db.session.add(log)
        db.session.commit()

        report_dict = report.to_dict()
        report_dict['comprehensive_explanation'] = analysis.get('comprehensive_explanation')
        report_dict['ocr_status'] = analysis.get('ocr_status', 'success')
        if firebase_url:
            report_dict['firebase_url'] = firebase_url

        # Mirror report record directly to Cloud Firestore
        save_doc_to_firestore('medical_reports', report.id, report_dict)

        return jsonify({
            'message': 'Report processed and analyzed successfully',
            'report': report_dict
        }), 201

    # Guest mode - return complete analysis without saving to persistent DB
    guest_report = {
        'id': None,
        'request_analysis_id': analysis.get('request_analysis_id'),
        'patient_id': None,
        'title': title or condition_name,
        'report_type': analysis.get('modality_display', detected_modality.capitalize()),
        'modality': detected_modality,
        'severity': severity,
        'affected_organ': affected_organ,
        'organ_display': analysis.get('organ_display'),
        'bone_part': analysis.get('bone_part'),
        'canvas_bone_part': analysis.get('canvas_bone_part'),
        'anatomical_region': analysis.get('anatomical_region'),
        'condition_name': condition_name,
        'specialist_recommended': specialist_recommended,
        'file_path': file_path or firebase_url,
        'firebase_url': firebase_url,
        'file_info': analysis.get('file_info') or file_info,
        'parameters': parameters,
        'multilingual_summary': multilingual_summary,
        'analysis': analysis,
        'primary_finding': analysis.get('primary_finding'),
        'simple_explanation': analysis.get('simple_explanation'),
        'comprehensive_explanation': analysis.get('comprehensive_explanation'),
        'ocr_status': analysis.get('ocr_status', 'success'),
        'pathological_details': analysis.get('pathological_details'),
        'radiology_assessment': analysis.get('radiology_assessment'),
        'vision_analysis': analysis.get('vision_analysis'),
        'image_interpretation': analysis.get('image_interpretation'),
        'validation': analysis.get('validation'),
        'extracted_report_data': analysis.get('extracted_report_data'),
        'ai_interpretation': analysis.get('ai_interpretation'),
        'uncertainty_and_safety': analysis.get('uncertainty_and_safety'),
        'verification_items': analysis.get('verification_items', []),
        'specialist_qualification': analysis.get('specialist_qualification'),
        'specialist_reason': analysis.get('specialist_reason'),
        'urgency': analysis.get('urgency'),
        'care_level': analysis.get('care_level'),
        'consultation_window': analysis.get('consultation_window'),
        'severity_tier': analysis.get('severity_tier'),
        'severity_triage': analysis.get('severity_triage'),
        'emergency_notice': analysis.get('emergency_notice'),
        'suggested_doctors': analysis.get('suggested_doctors', []),
        'recommended_organ_3d': analysis.get('recommended_organ_3d'),
        'disclaimer': analysis.get('disclaimer'),
        'uploaded_at': datetime.utcnow().isoformat()
    }
    return jsonify({
        'message': 'Report analyzed successfully (Guest mode: Not saved to database)',
        'report': guest_report
    }), 200


@report_bp.route('', methods=['GET'])
@token_required
def get_user_reports(current_user):
    reports = MedicalReport.query.filter_by(patient_id=current_user.id).order_by(MedicalReport.uploaded_at.desc()).all()
    return jsonify({
        'count': len(reports),
        'reports': [r.to_dict() for r in reports]
    }), 200


@report_bp.route('/<int:report_id>', methods=['GET'])
@token_required
def get_report_detail(current_user, report_id):
    report = MedicalReport.query.get_or_404(report_id)
    if current_user.role == 'patient' and report.patient_id != current_user.id:
        return jsonify({'error': 'Unauthorized to view this report. Access is restricted to the enrolled patient.'}), 403
    elif current_user.role == 'doctor':
        from models import Doctor, Appointment
        doc = Doctor.query.filter_by(user_id=current_user.id).first()
        if doc:
            has_appt = Appointment.query.filter_by(doctor_id=doc.id, patient_id=report.patient_id).first()
            if not has_appt:
                return jsonify({'error': 'Unauthorized. Patient is not enrolled in your clinical practice.'}), 403
    return jsonify({'report': report.to_dict()}), 200


@report_bp.route('/<int:report_id>', methods=['DELETE'])
@token_required
def delete_report(current_user, report_id):
    report = MedicalReport.query.get_or_404(report_id)
    if current_user.role != 'admin' and report.patient_id != current_user.id:
        return jsonify({'error': 'Unauthorized to delete this report'}), 403

    db.session.delete(report)
    db.session.commit()
    return jsonify({'message': 'Report deleted successfully'}), 200


@report_bp.route('/scenarios', methods=['GET'])
def get_demo_scenarios():
    """Returns available authentic clinical scenarios for user demonstration."""
    scenario_list = []
    for s_id, s_data in DEMO_SCENARIOS.items():
        scenario_list.append({
            'id': s_id,
            'title': s_data['title'],
            'modality': s_data['modality'],
            'filename': s_data['filename']
        })
    return jsonify({'scenarios': scenario_list}), 200


def run_scenario_analysis(current_user, scenario_id):
    scenario = DEMO_SCENARIOS.get(scenario_id)
    if not scenario:
        return jsonify({'error': 'Scenario not found', 'valid_ids': list(DEMO_SCENARIOS.keys())}), 404

    analysis = process_medical_report(
        text=scenario['text'],
        filename=scenario['filename'],
        user_specified_modality=scenario['modality']
    )

    detected_modality = analysis.get('modality', scenario['modality'])
    severity = analysis.get('severity', 'Normal')
    affected_organ = analysis.get('affected_organ', 'heart')
    condition_name = analysis.get('condition_name', scenario['title'])
    specialist_recommended = analysis.get('specialist_recommended', 'General Physician')
    parameters = analysis.get('parameters', [])
    multilingual_summary = analysis.get('simple_explanation', {})

    if current_user:
        report = MedicalReport(
            patient_id=current_user.id,
            title=scenario['title'],
            report_type=analysis.get('modality_display', detected_modality.capitalize()),
            modality=detected_modality,
            severity=severity,
            affected_organ=affected_organ,
            condition_name=condition_name,
            specialist_recommended=specialist_recommended,
            file_path=f"demo_{scenario['filename']}",
            extracted_text=scenario['text'],
            structured_data=json.dumps(parameters),
            multilingual_summary=json.dumps(multilingual_summary),
            analysis_json=json.dumps(analysis),
            disclaimer=analysis.get('disclaimer')
        )
        db.session.add(report)
        db.session.commit()

        report_dict = report.to_dict()
        save_doc_to_firestore('medical_reports', report.id, report_dict)

        return jsonify({
            'message': 'Demo report analyzed and saved successfully',
            'report': report_dict
        }), 201

    guest_report = {
        'id': None,
        'patient_id': None,
        'title': scenario['title'],
        'report_type': analysis.get('modality_display', detected_modality.capitalize()),
        'modality': detected_modality,
        'severity': severity,
        'affected_organ': affected_organ,
        'organ_display': analysis.get('organ_display'),
        'bone_part': analysis.get('bone_part'),
        'condition_name': condition_name,
        'specialist_recommended': specialist_recommended,
        'file_path': f"demo_{scenario['filename']}",
        'parameters': parameters,
        'multilingual_summary': multilingual_summary,
        'analysis': analysis,
        'primary_finding': analysis.get('primary_finding'),
        'simple_explanation': analysis.get('simple_explanation'),
        'pathological_details': analysis.get('pathological_details'),
        'specialist_qualification': analysis.get('specialist_qualification'),
        'specialist_reason': analysis.get('specialist_reason'),
        'urgency': analysis.get('urgency'),
        'care_level': analysis.get('care_level'),
        'consultation_window': analysis.get('consultation_window'),
        'severity_tier': analysis.get('severity_tier'),
        'severity_triage': analysis.get('severity_triage'),
        'emergency_notice': analysis.get('emergency_notice'),
        'suggested_doctors': analysis.get('suggested_doctors', []),
        'recommended_organ_3d': analysis.get('recommended_organ_3d'),
        'disclaimer': analysis.get('disclaimer'),
        'uploaded_at': datetime.utcnow().isoformat()
    }
    return jsonify({
        'message': 'Demo report analyzed successfully (Guest mode)',
        'report': guest_report
    }), 200


@report_bp.route('/analyze-scenario/<scenario_id>', methods=['POST', 'GET'])
@optional_token
def analyze_demo_scenario(current_user, scenario_id):
    return run_scenario_analysis(current_user, scenario_id)


@report_bp.route('/demo-sample', methods=['GET'])
@optional_token
def get_legacy_demo_sample(current_user):
    """Maintains backward compatibility with earlier frontend requests."""
    scenario = request.args.get('scenario', 'metabolic_lipid')
    mapping = {
        'metabolic_lipid': 'blood_diabetic_panel',
        'cbc_anemia': 'blood_diabetic_panel',
        'hepatorenal': 'usg_fatty_liver',
        'xray_pneumonia': 'xray_pneumonia',
        'xray_fracture': 'xray_fracture',
        'mri_spine': 'mri_spine',
        'mri_brain': 'mri_brain_stroke',
        'ct_appendicitis': 'ct_appendicitis',
        'usg_fatty_liver': 'usg_fatty_liver',
        'ecg_stemi': 'ecg_stemi'
    }
    target_id = mapping.get(scenario, 'blood_diabetic_panel')
    return run_scenario_analysis(current_user, target_id)
