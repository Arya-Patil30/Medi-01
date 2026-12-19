import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pytest
import json
from app import create_app
from models import db
from config import Config

class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = 'sqlite:///:memory:'
    JWT_SECRET_KEY = 'test-secret-key-medikiosk-2026-very-secure-sha256'
    SECRET_KEY = 'test-flask-secret-2026'
    WTF_CSRF_ENABLED = False

@pytest.fixture(scope='module')
def client():
    app = create_app(TestConfig)
    with app.app_context():
        # Seed test database
        from services.seed_data import seed_database
        seed_database()
        with app.test_client() as test_client:
            yield test_client

# 1. Health check
def test_health_check(client):
    res = client.get('/api/health')
    assert res.status_code == 200
    data = res.get_json()
    assert data['status'] == 'healthy'
    assert 'Medikiosk' in data['platform']

# 2. Authentication: Login demo accounts
def test_login_demo_patient(client):
    res = client.post('/api/auth/login', json={
        'email': 'patient@medikiosk.com',
        'password': 'patient123'
    })
    assert res.status_code == 200
    data = res.get_json()
    assert 'token' in data
    assert data['user']['role'] == 'patient'
    assert data['user']['email'] == 'patient@medikiosk.com'

def test_login_demo_admin(client):
    res = client.post('/api/auth/login', json={
        'email': 'admin@medikiosk.com',
        'password': 'admin123'
    })
    assert res.status_code == 200
    data = res.get_json()
    assert 'token' in data
    assert data['user']['role'] == 'admin'

def test_login_invalid_password(client):
    res = client.post('/api/auth/login', json={
        'email': 'patient@medikiosk.com',
        'password': 'wrongpassword'
    })
    assert res.status_code == 401

# 3. Registration
def test_register_new_patient(client):
    res = client.post('/api/auth/register', json={
        'email': 'newpatient@example.com',
        'password': 'securepassword123',
        'full_name': 'Kavita Gaikwad',
        'phone': '+91 98811 22334',
        'village_town': 'Saswad',
        'district': 'Pune',
        'pin_code': '412301',
        'blood_group': 'A+'
    })
    assert res.status_code == 201
    data = res.get_json()
    assert 'token' in data
    assert data['user']['email'] == 'newpatient@example.com'

# 4. Doctors discovery & Specializations
def test_get_doctor_specializations(client):
    res = client.get('/api/doctors/specializations')
    assert res.status_code == 200
    data = res.get_json()
    assert 'specializations' in data
    assert len(data['specializations']) > 0

def test_search_doctors_all(client):
    res = client.get('/api/doctors')
    assert res.status_code == 200
    data = res.get_json()
    assert data['count'] > 0
    assert len(data['doctors']) > 0

def test_filter_doctors_by_specialization(client):
    res = client.get('/api/doctors?specialization=Cardiologist')
    assert res.status_code == 200
    data = res.get_json()
    assert data['count'] > 0
    for doc in data['doctors']:
        assert doc['specialization'] == 'Cardiologist'

# 5. Appointments: Booking & Tracking
def test_book_and_track_appointment(client):
    # Login as patient
    login_res = client.post('/api/auth/login', json={
        'email': 'patient@medikiosk.com',
        'password': 'patient123'
    })
    token = login_res.get_json()['token']
    headers = {'Authorization': f'Bearer {token}'}

    # Get first doctor
    docs_res = client.get('/api/doctors')
    first_doc_id = docs_res.get_json()['doctors'][0]['id']

    # Book appointment
    book_res = client.post('/api/appointments', headers=headers, json={
        'doctor_id': first_doc_id,
        'appointment_date': '2026-10-25',
        'time_slot': '10:30 AM',
        'symptoms_description': 'Mild cough and seasonal fatigue'
    })
    assert book_res.status_code == 201
    appt_id = book_res.get_json()['appointment']['id']

    # Get my appointments
    my_appts = client.get('/api/appointments', headers=headers)
    assert my_appts.status_code == 200
    ids = [a['id'] for a in my_appts.get_json()['appointments']]
    assert appt_id in ids

    # Reschedule appointment
    resched = client.put(f'/api/appointments/{appt_id}/status', headers=headers, json={
        'status': 'rescheduled',
        'appointment_date': '2026-10-28',
        'time_slot': '02:00 PM'
    })
    assert resched.status_code == 200
    assert resched.get_json()['appointment']['status'] == 'rescheduled'

    # Cancel appointment
    cancel = client.put(f'/api/appointments/{appt_id}/status', headers=headers, json={
        'status': 'cancelled'
    })
    assert cancel.status_code == 200
    assert cancel.get_json()['appointment']['status'] == 'cancelled'

# 6. 3D Anatomy: Organs & Educational Diseases
def test_get_anatomy_organs(client):
    res = client.get('/api/anatomy/organs')
    assert res.status_code == 200
    data = res.get_json()
    assert data['count'] >= 6
    organ_codes = [o['organ_code'] for o in data['organs']]
    for expected in ['brain', 'heart', 'lungs', 'liver', 'kidneys', 'stomach', 'bones', 'pancreas', 'intestines']:
        assert expected in organ_codes

def test_get_single_organ_heart(client):
    res = client.get('/api/anatomy/organs/heart')
    assert res.status_code == 200
    data = res.get_json()['organ']
    assert data['name_en'] == 'Heart'
    assert 'diseases' in data
    assert len(data['diseases']) > 0
    # Check multilingual support
    assert 'hi' in data['name_hi'] or len(data['name_hi']) > 0
    assert 'mr' in data['name_mr'] or len(data['name_mr']) > 0

# 7. Healthcare Facilities & Map Discovery
def test_get_facilities_and_filter(client):
    res = client.get('/api/facilities')
    assert res.status_code == 200
    data = res.get_json()
    assert data['count'] > 0

    # Filter by facility type
    hosp_res = client.get('/api/facilities?type=hospital')
    assert hosp_res.status_code == 200
    for fac in hosp_res.get_json()['facilities']:
        assert fac['facility_type'] == 'hospital'

# 8. Government Schemes & Insurance
def test_get_government_schemes(client):
    res = client.get('/api/schemes')
    assert res.status_code == 200
    data = res.get_json()
    assert data['count'] >= 5
    scheme_codes = [s['scheme_code'] for s in data['schemes']]
    assert 'PMJAY' in scheme_codes
    assert 'MJPJAY' in scheme_codes

def test_get_insurance_guidance(client):
    res = client.get('/api/insurance')
    assert res.status_code == 200
    data = res.get_json()
    assert len(data['policies']) > 0

# 9. Multilingual Healthcare Assistant & Guardrails
def test_assistant_general_navigation(client):
    res = client.post('/api/assistant/chat', json={
        'query': 'How do I book an appointment?',
        'lang': 'en'
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data['is_emergency'] is False
    assert '/doctors' in data.get('action_link', '')

def test_assistant_emergency_guardrail_english(client):
    res = client.post('/api/assistant/chat', json={
        'query': 'Patient has severe chest pain and cannot breathe!',
        'lang': 'en'
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data['is_emergency'] is True
    assert '108' in data['response']

def test_assistant_emergency_guardrail_hindi(client):
    res = client.post('/api/assistant/chat', json={
        'query': 'मरीज को सीने में दर्द है और सांस नहीं आ रही',
        'lang': 'hi'
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data['is_emergency'] is True
    assert '108' in data['response']

def test_assistant_prescription_refusal(client):
    res = client.post('/api/assistant/chat', json={
        'query': 'Give me medicine for fever and headache',
        'lang': 'en'
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data['is_emergency'] is False
    assert '/doctors' in data.get('action_link', '')

# 10. Medical Report Analyzer: Sample panel & Multi-modality Scenarios
def test_report_demo_sample(client):
    res = client.get('/api/reports/demo-sample')
    assert res.status_code == 200
    res_data = res.get_json()
    report = res_data.get('report', res_data)
    assert len(report['parameters']) >= 8
    assert 'multilingual_summary' in report
    assert 'en' in report['multilingual_summary']
    assert 'hi' in report['multilingual_summary']
    assert 'mr' in report['multilingual_summary']

def test_multimodality_analysis_scenarios(client):
    # Test Chest X-Ray Scenario
    xray_res = client.post('/api/reports/analyze-scenario/xray_pneumonia')
    assert xray_res.status_code == 200
    xray_data = xray_res.get_json()['report']
    assert xray_data['modality'] == 'xray'
    assert xray_data['affected_organ'] == 'lungs'
    assert xray_data['severity'] in ['Severe', 'Moderate']
    assert 'Pulmonologist' in xray_data['specialist_recommended']

    # Test Brain MRI Stroke Scenario
    mri_res = client.post('/api/reports/analyze-scenario/mri_brain_stroke')
    assert mri_res.status_code == 200
    mri_data = mri_res.get_json()['report']
    assert mri_data['modality'] == 'mri'
    assert mri_data['affected_organ'] == 'brain'
    assert mri_data['severity'] == 'Critical'
    assert 'Neurologist' in mri_data['specialist_recommended']

    # Test Bone Fracture X-Ray
    bone_res = client.post('/api/reports/analyze-scenario/xray_fracture')
    assert bone_res.status_code == 200
    bone_data = bone_res.get_json()['report']
    assert bone_data['affected_organ'] == 'bones'
    assert 'Orthopedic' in bone_data['specialist_recommended']

def test_doctor_recommendations_sangli_region(client):
    # Recommend doctors for knee / bone problem in Tasgaon
    rec_res = client.get('/api/doctors/recommend?affected_organ=bones&location=Tasgaon&severity=Moderate')
    assert rec_res.status_code == 200
    rec_data = rec_res.get_json()
    assert rec_data['count'] > 0
    # First doctor should be in Tasgaon or an Orthopedic specialist
    top_doc = rec_data['doctors'][0]
    assert 'Orthopedic' in top_doc['specialization'] or 'Tasgaon' in top_doc['location']
    assert 'google_maps_url' in top_doc
    assert 'Sangli' in top_doc['google_maps_url'] or 'Tasgaon' in top_doc['google_maps_url']

# 11. Admin Access & RBAC Security
def test_admin_endpoints_require_admin_role(client):
    # Patient token should be rejected with 403 Forbidden
    patient_res = client.post('/api/auth/login', json={
        'email': 'patient@medikiosk.com',
        'password': 'patient123'
    })
    patient_token = patient_res.get_json()['token']
    forbidden_res = client.get('/api/admin/stats', headers={
        'Authorization': f'Bearer {patient_token}'
    })
    assert forbidden_res.status_code == 403

def test_admin_dashboard_stats_and_audit(client):
    admin_res = client.post('/api/auth/login', json={
        'email': 'admin@medikiosk.com',
        'password': 'admin123'
    })
    admin_token = admin_res.get_json()['token']
    stats_res = client.get('/api/admin/stats', headers={
        'Authorization': f'Bearer {admin_token}'
    })
    assert stats_res.status_code == 200
    stats = stats_res.get_json()['stats']
    assert stats['total_users'] > 0
    assert stats['total_doctors'] > 0

# 12. Doctor Portal Endpoints & Role Authorization
def test_doctor_portal_workflow(client):
    # Doctor login
    doc_res = client.post('/api/auth/login', json={
        'email': 'doctor@medikiosk.com',
        'password': 'doctor123'
    })
    assert doc_res.status_code == 200
    doc_token = doc_res.get_json()['token']

    # Get Doctor Dashboard
    dash_res = client.get('/api/doctor/dashboard', headers={
        'Authorization': f'Bearer {doc_token}'
    })
    assert dash_res.status_code == 200
    dash_data = dash_res.get_json()
    assert 'doctor' in dash_data
    assert 'enrolled_patients' in dash_data
    assert 'stats' in dash_data
    assert 'reports' in dash_data
    assert len(dash_data['enrolled_patients']) > 0
    assert dash_data['stats']['total_enrolled_patients'] > 0

    enrolled_patient = dash_data['enrolled_patients'][0]
    p_id = enrolled_patient['id']

    # Doctor views patient history
    hist_res = client.get(f'/api/doctor/patients/{p_id}/history', headers={
        'Authorization': f'Bearer {doc_token}'
    })
    assert hist_res.status_code == 200
    hist_data = hist_res.get_json()
    assert 'patient' in hist_data
    assert hist_data['patient']['id'] == p_id

    # Doctor views reports
    rep_res = client.get('/api/doctor/reports', headers={
        'Authorization': f'Bearer {doc_token}'
    })
    assert rep_res.status_code == 200

    # Patient token cannot access doctor dashboard
    pat_res = client.post('/api/auth/login', json={
        'email': 'patient@medikiosk.com',
        'password': 'patient123'
    })
    pat_token = pat_res.get_json()['token']
    forbidden_res = client.get('/api/doctor/dashboard', headers={
        'Authorization': f'Bearer {pat_token}'
    })
    assert forbidden_res.status_code == 403

# 13. Admin Enrolled Patient Management & Clinical Data Loading
def test_admin_enrolled_patients_and_load_data(client):
    admin_res = client.post('/api/auth/login', json={
        'email': 'admin@medikiosk.com',
        'password': 'admin123'
    })
    admin_token = admin_res.get_json()['token']

    # Get enrolled patients directory
    pat_list_res = client.get('/api/admin/patients', headers={
        'Authorization': f'Bearer {admin_token}'
    })
    assert pat_list_res.status_code == 200
    pat_list = pat_list_res.get_json()
    assert 'patients' in pat_list
    assert pat_list['stats']['total_enrolled'] > 0
    assert 'stats' in pat_list
    assert pat_list['stats']['critical_count'] >= 1

    first_patient_id = pat_list['patients'][0]['id']

    # Admin loads a clinical scenario data for patient
    load_res = client.post('/api/admin/load-patient-data', headers={
        'Authorization': f'Bearer {admin_token}'
    }, json={
        'patient_id': first_patient_id,
        'scenario': 'chest_pain_ecg'
    })
    assert load_res.status_code == 201
    load_data = load_res.get_json()
    assert 'report' in load_data
    assert load_data['report']['patient_id'] == first_patient_id
    assert 'message' in load_data

    # Admin views patient history
    hist_res = client.get(f'/api/admin/patients/{first_patient_id}/history', headers={
        'Authorization': f'Bearer {admin_token}'
    })
    assert hist_res.status_code == 200
    assert 'patient' in hist_res.get_json()

# 14. Strict Patient Privacy / Data Isolation
def test_patient_privacy_isolation(client):
    # Patient 1 logs in
    p1_res = client.post('/api/auth/login', json={
        'email': 'patient@medikiosk.com',
        'password': 'patient123'
    })
    p1_token = p1_res.get_json()['token']
    p1_id = p1_res.get_json()['user']['id']

    # Admin uploads report specifically for Patient with ID 4 (Anita Sharma)
    admin_res = client.post('/api/auth/login', json={
        'email': 'admin@medikiosk.com',
        'password': 'admin123'
    })
    admin_token = admin_res.get_json()['token']

    upload_res = client.post('/api/admin/reports/upload-for-patient', headers={
        'Authorization': f'Bearer {admin_token}'
    }, json={
        'patient_id': 4,
        'title': 'Confidential Cardiology Assessment',
        'report_type': 'ecg',
        'extracted_text': 'Confidential ST-elevation myocardial infarction tracing for Patient 4 only.',
        'clinical_notes': 'Strict patient privacy test.'
    })
    assert upload_res.status_code == 201
    new_report_id = upload_res.get_json()['report']['id']

    # If Patient 1 is NOT patient 4, attempting to access this report should return 403 Forbidden
    if p1_id != 4:
        unauthorized_res = client.get(f'/api/reports/{new_report_id}', headers={
            'Authorization': f'Bearer {p1_token}'
        })
        assert unauthorized_res.status_code == 403
        err = unauthorized_res.get_json()
        assert 'Unauthorized' in err.get('error', '')


def _make_gemini_http_payload(vision_dict: dict) -> dict:
    """Wraps a structured clinical vision JSON dict in Gemini generateContent API response format."""
    import json
    return {
        'candidates': [
            {
                'content': {
                    'parts': [
                        {'text': json.dumps(vision_dict)}
                    ]
                }
            }
        ]
    }


def _mock_gemini_vision(monkeypatch, handler):
    """
    Configures backend GEMINI_API_KEY in test env and intercepts the low-level
    HTTP transport in services.gemini_vision_service._call_gemini_generate_content.
    """
    from services import gemini_vision_service
    gemini_vision_service._reset_rate_limiter_for_tests()
    monkeypatch.setenv('GEMINI_API_KEY', 'test-backend-only-gemini-key')

    def _fake_call(endpoint, api_key, body, timeout_sec):
        assert api_key == 'test-backend-only-gemini-key'
        assert endpoint.startswith('https://generativelanguage.googleapis.com/')
        res_dict = handler(body)
        return _make_gemini_http_payload(res_dict)

    monkeypatch.setattr(gemini_vision_service, '_call_gemini_generate_content', _fake_call)


# 15. X-Ray Vision Integration, Unconfigured Graceful Fallback & Non-Heart Safety Checks
def test_hand_fracture_upload_never_defaults_to_heart(client, tmp_path, monkeypatch):
    import io
    from PIL import Image, ImageDraw
    from routes.report_routes import is_radiograph_image, infer_xray_bone_part_from_image

    # Create a synthetic dark grayscale hand X-ray image
    xray_img = Image.new('RGB', (220, 240), (12, 12, 12))
    draw = ImageDraw.Draw(xray_img)
    for x in (45, 78, 110, 142, 175):
        draw.line([(110, 210), (x, 120), (x, 30)], fill=(215, 215, 215), width=8)
    xray_path = tmp_path / 'raw_xray.png'
    xray_img.save(xray_path)

    assert is_radiograph_image(str(xray_path)) is True
    assert infer_xray_bone_part_from_image(str(xray_path)) == 'hand'

    # Case 0: When GEMINI_API_KEY is missing, NEVER silently fall back to simulated heuristics
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    buf_unconf = io.BytesIO()
    xray_img.save(buf_unconf, format='PNG')
    buf_unconf.seek(0)
    res_unconf = client.post(
        '/api/reports/upload',
        data={'file': (buf_unconf, 'Screenshot_20261211_1320.png')},
        content_type='multipart/form-data'
    )
    assert res_unconf.status_code == 200
    rep_unconf = res_unconf.get_json()['report']
    assert rep_unconf['severity'] == 'Verification Needed'
    assert rep_unconf['image_interpretation']['status'] == 'unconfigured'
    assert rep_unconf['bone_part'] is None
    assert rep_unconf['recommended_organ_3d'] is None

    # Case A/B: When GEMINI_API_KEY is configured, Vision identifies actual hand anatomy cleanly
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True,
        'image_category': 'xray',
        'anatomical_region': 'hand',
        'projection_or_view': 'PA',
        'image_quality': 'good',
        'quality_notes': [],
        'confidence': 0.91,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [
            {'structure': 'Metacarpals & Phalanges', 'observation': 'Focal cortical irregularity along hand metacarpal.', 'status': 'Possible Abnormality'}
        ],
        'primary_summary': 'Suspected hand bone abnormality requiring orthopedic correlation.',
        'uncertainty_notes': ['AI screening only; radiologist confirmation required.'],
        'suspected_severity': 'Severe',
    })
    buf_a = io.BytesIO()
    xray_img.save(buf_a, format='PNG')
    buf_a.seek(0)
    res_a = client.post(
        '/api/reports/upload',
        data={'file': (buf_a, 'Screenshot_20261211_1320.png')},
        content_type='multipart/form-data'
    )
    assert res_a.status_code == 200
    rep_a = res_a.get_json()['report']
    assert rep_a['modality'] == 'xray'
    assert rep_a['affected_organ'] == 'bones'
    assert rep_a['bone_part'] == 'hand'
    assert 'Orthopedic' in rep_a['specialist_recommended']
    assert 'Hand' in rep_a['condition_name']

    # Case C: Blank white non-medical image is cleanly rejected and NEVER blames heart
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': False,
        'image_category': 'non_medical',
        'anatomical_region': 'uncertain',
        'image_quality': 'poor',
        'confidence': 0.12,
        'fracture_or_acute_sign': 'not_applicable',
        'visual_findings_only': [],
        'primary_summary': 'Blank white image, not a medical scan.',
        'uncertainty_notes': ['Not a valid medical image.'],
        'suspected_severity': 'Verification Needed',
    })
    blank_img = Image.new('RGB', (200, 200), (248, 248, 248))
    buf_c = io.BytesIO()
    blank_img.save(buf_c, format='PNG')
    buf_c.seek(0)
    res_c = client.post(
        '/api/reports/upload',
        data={'file': (buf_c, 'IMG_unknown.png')},
        content_type='multipart/form-data'
    )
    assert res_c.status_code == 200
    rep_c = res_c.get_json()['report']
    assert rep_c['affected_organ'] == 'general'
    assert rep_c['severity'] == 'Verification Needed'
    assert rep_c['bone_part'] is None
    assert 'Cardiologist' not in rep_c['specialist_recommended']


# 16. Adaptable New Data Analysis: Unlisted Tests, Custom Ref Ranges, Negation & Dynamic Pathologies
def test_adaptable_new_biomarkers_and_custom_manual_entry(client):
    # A. New lab report text with previously unseen biomarkers + TSH high + SI Platelets + custom male Hb ref range
    res_text = client.post('/api/reports/analyze', json={
        'title': 'Custom Lab Panel',
        'text': (
            'Serum TSH : 9.4 uIU/mL (0.45 - 4.5)\n'
            'Serum Potassium : 6.2 mmol/L (3.5 - 5.1)\n'
            'Platelets : 210 x10^3/uL (150 - 450)\n'
            'Hemoglobin : 13.0 g/dL (13.5 - 17.5)\n'
            'Serum Ferritin : 8.5 ng/mL (15.0 - 250.0)\n'
            'Serum Cortisol : 34.0 mcg/dL (5.0 - 23.0)\n'
        )
    })
    assert res_text.status_code == 200
    rep = res_text.get_json()['report']
    assert rep['modality'] == 'blood_test'
    params_by_name = {p['name']: p for p in rep['parameters']}
    assert 'TSH (Thyroid Stimulating Hormone)' in params_by_name
    assert params_by_name['TSH (Thyroid Stimulating Hormone)']['status'] == 'High'
    assert params_by_name['Serum Potassium (K+)']['status'] == 'High'
    assert params_by_name['Platelet Count']['status'] == 'Normal'
    assert params_by_name['Hemoglobin (Hb)']['status'] == 'Low'
    assert 'Serum Cortisol' in params_by_name
    assert params_by_name['Serum Cortisol']['status'] == 'High'

    # B. Custom parameters passed via manual_data JSON
    res_manual = client.post('/api/reports/analyze', json={
        'title': 'Direct Custom Biomarkers',
        'manual_data': {
            'custom_parameters': [
                {'name': 'Serum Lipase', 'value': 240, 'unit': 'U/L', 'low_ref': 10, 'high_ref': 60}
            ]
        }
    })
    assert res_manual.status_code == 200
    mrep = res_manual.get_json()['report']
    assert mrep['affected_organ'] == 'pancreas'
    assert mrep['severity'] in ('Mild', 'Moderate', 'Severe')
    assert len(mrep['parameters']) == 1


def test_adaptable_negation_guards_and_unseen_imaging_pathologies(client):
    # A. Chest X-ray stating 'No fracture. No pneumonia.' must stay Normal
    res_norm = client.post('/api/reports/analyze', json={
        'modality': 'xray',
        'text': 'CHEST X-RAY PA VIEW: Lung fields clear. No pneumonia. No fracture seen. Cardiothoracic ratio normal.'
    })
    assert res_norm.status_code == 200
    assert res_norm.get_json()['report']['severity'] == 'Normal'

    # B. Brain MRI tumor finding not in top 3 presets must dynamically map to brain & Neurologist
    res_tumor = client.post('/api/reports/analyze', json={
        'modality': 'mri',
        'text': 'BRAIN MRI: Impression: Left frontal meningioma mass lesion with mild perilesional edema.'
    })
    assert res_tumor.status_code == 200
    tumor_rep = res_tumor.get_json()['report']
    assert tumor_rep['affected_organ'] == 'brain'
    assert tumor_rep['severity'] in ('Severe', 'Critical', 'Moderate')
    assert 'Neuro' in tumor_rep['specialist_recommended']

    # C. Ultrasound renal stone finding + Admin 'ct' alias handling
    res_usg = client.post('/api/reports/analyze', json={
        'modality': 'usg',
        'text': 'USG KUB: Right renal calculus 7mm with moderate hydronephrosis.'
    })
    assert res_usg.status_code == 200
    usg_rep = res_usg.get_json()['report']
    assert usg_rep['modality'] == 'ultrasound'
    assert usg_rep['affected_organ'] == 'kidneys'


def test_red_highlighted_lower_leg_fracture_detected(client, monkeypatch):
    import io
    from PIL import Image, ImageDraw

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True,
        'image_category': 'xray',
        'anatomical_region': 'lower_leg',
        'projection_or_view': 'Lateral',
        'image_quality': 'good',
        'quality_notes': [],
        'confidence': 0.90,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [
            {'structure': 'Tibia & Fibula Shaft', 'observation': 'Cortical discontinuity visually highlighted in tibial diaphysis.', 'status': 'Possible Abnormality'}
        ],
        'primary_summary': 'Lower leg (tibia/fibula) radiograph with suspected mid-shaft discontinuity.',
        'uncertainty_notes': ['Requires orthogonal radiographs and orthopedic evaluation.'],
        'suspected_severity': 'Severe',
    })

    leg_img = Image.new('RGB', (240, 320), (6, 6, 6))
    draw = ImageDraw.Draw(leg_img)
    draw.ellipse([(65, 95), (175, 195)], fill=(70, 8, 8))
    draw.rectangle([(108, 10), (138, 128)], fill=(235, 225, 225))
    draw.rectangle([(106, 142), (136, 250)], fill=(235, 225, 225))
    draw.polygon([(60, 295), (175, 295), (155, 248), (105, 248)], fill=(230, 225, 225))

    buf = io.BytesIO()
    leg_img.save(buf, format='PNG')
    buf.seek(0)
    res = client.post(
        '/api/reports/upload',
        data={'file': (buf, 'Screenshot_20261212_lowerleg.png')},
        content_type='multipart/form-data'
    )
    assert res.status_code == 200
    rep = res.get_json()['report']
    assert rep['modality'] == 'xray'
    assert rep['affected_organ'] == 'bones'
    assert rep['bone_part'] == 'lower_leg'
    assert 'Orthopedic' in rep['specialist_recommended']


def test_downward_foot_ankle_fracture_detected(client, monkeypatch):
    import io
    from PIL import Image, ImageDraw

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True,
        'image_category': 'xray',
        'anatomical_region': 'foot',
        'projection_or_view': 'AP',
        'image_quality': 'good',
        'quality_notes': [],
        'confidence': 0.88,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [
            {'structure': 'Foot Metatarsals', 'observation': 'Possible cortical step-off along metatarsal shaft.', 'status': 'Possible Abnormality'}
        ],
        'primary_summary': 'Foot/ankle radiograph showing suspected metatarsal abnormality.',
        'uncertainty_notes': ['Radiologist confirmation required.'],
        'suspected_severity': 'Severe',
    })

    foot_img = Image.new('RGB', (160, 360), (8, 8, 8))
    draw = ImageDraw.Draw(foot_img)
    draw.rectangle([(52, 10), (76, 155)], fill=(200, 200, 200))
    draw.rectangle([(98, 15), (112, 160)], fill=(215, 215, 215))
    draw.rectangle([(48, 160), (115, 235)], fill=(195, 195, 195))
    for x in (20, 48, 76, 104, 132):
        draw.line([(78, 225), (x, 345)], fill=(220, 220, 220), width=9)

    buf = io.BytesIO()
    foot_img.save(buf, format='PNG')
    buf.seek(0)
    res = client.post(
        '/api/reports/upload',
        data={'file': (buf, 'Screenshot_20261212_ankle_foot.png')},
        content_type='multipart/form-data'
    )
    assert res.status_code == 200
    rep = res.get_json()['report']
    assert rep['modality'] == 'xray'
    assert rep['affected_organ'] == 'bones'
    assert rep['bone_part'] == 'foot'
    assert 'Foot' in rep['condition_name'] or 'Ankle' in rep['condition_name']


def test_hand_with_watermark_overlay_detected(client, monkeypatch):
    import io
    from PIL import Image, ImageDraw

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True,
        'image_category': 'xray',
        'anatomical_region': 'thumb',
        'projection_or_view': 'PA',
        'image_quality': 'good',
        'quality_notes': ['Watermark overlay visible'],
        'confidence': 0.89,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [
            {'structure': 'Thumb Proximal Phalanx / 1st Metacarpal', 'observation': 'Highlighted abnormality near base of 1st ray (thumb).', 'status': 'Possible Abnormality'}
        ],
        'primary_summary': 'Hand radiograph with suspected thumb abnormality.',
        'uncertainty_notes': ['Watermark obscures subtle soft tissue planes; confirm clinically.'],
        'suspected_severity': 'Severe',
    })

    thumb_img = Image.new('RGB', (280, 320), (8, 8, 8))
    tdraw = ImageDraw.Draw(thumb_img)
    tdraw.line([(125, 210), (125, 18)], fill=(215, 215, 215), width=12)
    tdraw.ellipse([(205, 140), (255, 195)], fill=(210, 35, 35))

    buf = io.BytesIO()
    thumb_img.save(buf, format='PNG')
    buf.seek(0)
    res = client.post(
        '/api/reports/upload',
        data={'file': (buf, 'Screenshot_20261212_hand_thumb.png')},
        content_type='multipart/form-data'
    )
    assert res.status_code == 200
    rep = res.get_json()['report']
    assert rep['modality'] == 'xray'
    assert rep['affected_organ'] == 'bones'
    assert rep['bone_part'] == 'thumb'
    assert 'Thumb' in rep['condition_name']


def test_skull_fracture_detected(client, monkeypatch):
    """Lateral skull X-rays analyzed via Gemini Vision route cleanly for both patient & admin upload."""
    from PIL import Image, ImageDraw
    import io

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True,
        'image_category': 'xray',
        'anatomical_region': 'skull',
        'projection_or_view': 'Lateral',
        'image_quality': 'good',
        'quality_notes': [],
        'confidence': 0.92,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [
            {'structure': 'Parietal / Cranial Vault', 'observation': 'Linear radiolucent line visually noted over lateral cranium.', 'status': 'Possible Abnormality'}
        ],
        'primary_summary': 'Lateral skull radiograph showing possible linear cranial vault abnormality.',
        'uncertainty_notes': ['Urgent CT head required to evaluate intracranial status.'],
        'suspected_severity': 'Severe',
    })

    img = Image.new('RGB', (360, 340), (14, 16, 18))
    draw = ImageDraw.Draw(img)
    draw.ellipse((30, 22, 330, 238), fill=(165, 168, 170))
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    img_bytes = buf.getvalue()

    p_res = client.post('/api/auth/login', json={'email': 'patient@medikiosk.com', 'password': 'patient123'})
    assert p_res.status_code == 200
    p_tok = p_res.get_json()['token']
    res = client.post(
        '/api/reports/upload',
        headers={'Authorization': f'Bearer {p_tok}'},
        data={'file': (io.BytesIO(img_bytes), 'Screenshot_20261212_skull_test.png')},
        content_type='multipart/form-data',
    )
    assert res.status_code in (200, 201), res.get_json()
    rep = res.get_json()['report']
    assert rep['modality'] == 'xray'
    assert rep['affected_organ'] == 'bones'
    assert rep['bone_part'] == 'skull'
    assert 'Skull' in rep['condition_name'] or 'Cranium' in rep['condition_name']
    doc_specs = [d['specialization'] for d in rep.get('suggested_doctors', [])]
    assert doc_specs and doc_specs[0] in ('Orthopedic Surgeon', 'Neurologist'), doc_specs

    admin_res = client.post('/api/auth/login', json={'email': 'admin@medikiosk.com', 'password': 'admin123'})
    assert admin_res.status_code == 200
    admin_tok = admin_res.get_json()['token']
    res2 = client.post(
        '/api/admin/reports/upload-for-patient',
        headers={'Authorization': f'Bearer {admin_tok}'},
        data={'file': (io.BytesIO(img_bytes), 'Screenshot_20261212_skull_admin.png'), 'patient_id': '3'},
        content_type='multipart/form-data',
    )
    assert res2.status_code in (200, 201), res2.get_json()
    rep2 = res2.get_json()['report']
    assert rep2['modality'] == 'xray'
    assert rep2['bone_part'] == 'skull'


def test_pinky_hand_with_bottom_banner_detected(client, monkeypatch):
    """Splayed hand X-ray with UI banner classifies cleanly as hand when Vision identifies hand."""
    import io
    from PIL import Image, ImageDraw

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True,
        'image_category': 'xray',
        'anatomical_region': 'hand',
        'projection_or_view': 'PA',
        'image_quality': 'good',
        'quality_notes': [],
        'confidence': 0.93,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [
            {'structure': '5th Proximal Phalanx', 'observation': 'Highlighted angular contour on 5th digit.', 'status': 'Possible Abnormality'}
        ],
        'primary_summary': 'Hand radiograph showing suspected 5th digit abnormality.',
        'uncertainty_notes': ['Radiologist confirmation required.'],
        'suspected_severity': 'Severe',
    })

    img = Image.new('RGB', (280, 340), (8, 8, 8))
    draw = ImageDraw.Draw(img)
    draw.line([(60, 215), (38, 65)], fill=(205, 205, 205), width=12)
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    buf.seek(0)

    res = client.post(
        '/api/reports/upload',
        data={'file': (buf, 'Screenshot_20261212_133104_check.png')},
        content_type='multipart/form-data',
    )
    assert res.status_code in (200, 201), res.get_json()
    rep = res.get_json()['report']
    assert rep['modality'] == 'xray'
    assert rep['affected_organ'] == 'bones'
    assert rep['bone_part'] == 'hand'
    assert 'Hand' in rep['condition_name']


def test_lab_guideline_tables_not_misread_as_biomarkers(client):
    """ADA/lipid guideline legend tables and patient registration numbers must never trigger fake abnormal biomarkers."""
    sample_text = (
        "Reg.no.  : 1050  Reported on : 11/11/2024\n"
        "BIOCHEMISTRY\n"
        "TEST  VALUE  UNIT  REFERENCE\n"
        "RANDOMBLOODSUGAR  82  mg/dl  70-140\n"
        "DIFERENTIALCOUNT  cells/cumm  4000-11000\n"
        "According to ADA guidelines\n"
        "Normal  70-140  4.4-7.8\n"
        "Pre-Diabetes  140-200  7.8-11.1\n"
        "Borderline High 170-184  90  130-150\n"
    )
    res = client.post(
        '/api/reports/analyze',
        json={'title': 'Normal RBS Check', 'text': sample_text, 'modality': 'blood_test'},
    )
    assert res.status_code == 200, res.get_json()
    rep = res.get_json()['report']
    assert rep['modality'] == 'blood_test'
    assert rep['severity'] == 'Normal'
    names = [p['name'].lower() for p in rep.get('parameters', [])]
    assert len(names) == 1, rep.get('parameters')
    assert 'random blood sugar' in names[0]


def test_assistant_home_remedies_cough_english(client):
    """Home remedies queries return remedies, days duration, doctor warning signs, and spoken text."""
    res = client.post('/api/assistant/chat', json={
        'message': 'I have cough, tell me home remedies and when to visit doctor',
        'language': 'en',
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data['is_emergency'] is False
    assert data.get('spoken_text')
    card = data.get('remedy_card')
    assert card is not None
    assert card['condition_id'] == 'cough'
    assert '3 to 5' in card['duration_days']
    assert len(card['remedies']) >= 3
    assert len(card['doctor_signs']) >= 3
    assert '/doctors?specialization=Pulmonologist' in data.get('action_link', '')


def test_assistant_home_remedies_multilingual_voice(client):
    """Marathi and Hindi remedy queries return localized remedy cards and spoken voice scripts."""
    res_mr = client.post('/api/assistant/chat', json={
        'message': 'खोकल्यावर घरगुती उपाय सांगा',
        'language': 'mr',
    })
    assert res_mr.status_code == 200
    mr = res_mr.get_json()
    assert mr['remedy_card']['condition_id'] == 'cough'
    assert '३ ते ५ दिवस' in mr['remedy_card']['duration_days']
    assert len(mr['remedy_card']['doctor_signs']) >= 3
    assert 'खोकला' in mr.get('spoken_text', '')

    res_mr_inflected = client.post('/api/assistant/chat', json={
        'message': 'तापावर घरगुती उपाय',
        'language': 'mr',
    })
    assert res_mr_inflected.status_code == 200
    assert res_mr_inflected.get_json()['remedy_card']['condition_id'] == 'fever'

    res_hi = client.post('/api/assistant/chat', json={
        'message': 'एसिडिटी और गैस के घरेलू उपाय',
        'language': 'hi',
    })
    assert res_hi.status_code == 200
    hi = res_hi.get_json()
    assert hi['remedy_card']['condition_id'] == 'acidity'
    assert '2 से 3 दिन' in hi['remedy_card']['duration_days']
    assert len(hi['remedy_card']['doctor_signs']) >= 3
    assert 'एसिडिटी' in hi.get('spoken_text', '')


def test_assistant_home_remedies_overview(client):
    """Asking generically for home remedies returns supported conditions overview and voice script."""
    res = client.post('/api/assistant/chat', json={
        'message': 'What home remedies do you support?',
        'language': 'en',
    })
    assert res.status_code == 200
    data = res.get_json()
    assert data['is_emergency'] is False
    assert 'Cough' in data['response']
    assert data.get('spoken_text')


def test_assistant_spoken_romanized_and_all_basic_diseases(client):
    """All 20 basic diseases resolve accurately from spoken Marathi/Hindi/English and Romanized voice STT."""
    cases = [
        # 1. cough
        ('mala khokla zala ahe', 'mr', 'cough'),
        ('खोकला येतोय', 'mr', 'cough'),
        # 2. cold_sore_throat
        ('ghasa khavkhavto', 'mr', 'cold_sore_throat'),
        ('सर्दी पडसं झालंय', 'mr', 'cold_sore_throat'),
        # 3. fever
        ('mala taap alay', 'mr', 'fever'),
        ('बुखार आ गया है', 'hi', 'fever'),
        # 4. headache
        ('maz dok dukhat ahe ky karave ?', 'mr', 'headache'),
        ('माझं डोकं खूप दुखतंय काय करावं', 'mr', 'headache'),
        # 5. acidity (including Chrome Marathi U+090D 'ऍसिडिटी')
        ('ऍसिडिटी झाली आहे', 'mr', 'acidity'),
        ('pitta zala ahe', 'mr', 'acidity'),
        # 6. diarrhea
        ('जुलाब होतायत काय करावे', 'mr', 'diarrhea'),
        ('loose motions since morning', 'en', 'diarrhea'),
        # 7. stomach_pain
        ('potat dukhat ahe', 'mr', 'stomach_pain'),
        ('pet mein dard ho raha hai', 'hi', 'stomach_pain'),
        # 8. constipation
        ('kabj pet saaf nahi ho raha', 'hi', 'constipation'),
        # 9. body_pain
        ('kambar dukhat ahe', 'mr', 'body_pain'),
        ('payala dukhat ahe', 'mr', 'body_pain'),
        # 10. skin_rash
        ('त्वचेवर खाज आणि पुरळ आलंय', 'mr', 'skin_rash'),
        # 11. eye_strain
        ('आँखों में जलन हो रही है', 'hi', 'eye_strain'),
        # 12. toothache
        ('दात दुखतोय काय करावे', 'mr', 'toothache'),
        # 13. nausea_vomiting
        ('ulti ani malmal hot ahe', 'mr', 'nausea_vomiting'),
        # 14. weakness_dizziness
        ('feeling weakness and dizzy', 'en', 'weakness_dizziness'),
        # 15. ear_pain
        ('my ear hurts since morning', 'en', 'ear_pain'),
        # 16. mouth_ulcer
        ('I have painful mouth ulcers', 'en', 'mouth_ulcer'),
        ('तोंड आलंय उपाय सांगा', 'mr', 'mouth_ulcer'),
        # 17. urinary_burning (must NOT be stolen by skin_rash 'जलन')
        ('laghvi la jaljal hot ahe', 'mr', 'urinary_burning'),
        ('पेशाब में जलन हो रही है', 'hi', 'urinary_burning'),
        # 18. period_pain
        ('मासिक पाळीत पोट दुखतंय', 'mr', 'period_pain'),
        ('I have periods what I do?', 'en', 'period_pain'),
        # 19. insomnia
        ('cant sleep at night insomnia', 'en', 'insomnia'),
        ('I feel sleepless and tired', 'en', 'insomnia'),
        # 20. minor_wound
        ('me atta sangital payala jakham zali aheky karave', 'mr', 'minor_wound'),
        ('I got a cut on my finger', 'en', 'minor_wound'),
    ]
    for query, lang, expected_id in cases:
        res = client.post('/api/assistant/chat', json={'message': query, 'language': lang})
        assert res.status_code == 200, query
        body = res.get_json()
        assert body['is_emergency'] is False, query
        assert body.get('remedy_card', {}).get('condition_id') == expected_id, f"Failed for {query}: {body}"
        assert body['remedy_card']['duration_days']
        assert len(body['remedy_card']['doctor_signs']) >= 3

    # Severe chest pain in Romanized Marathi still escalates to Emergency (108), NOT acidity
    emerg_res = client.post('/api/assistant/chat', json={
        'message': 'maz chhati dukhat ahe',
        'language': 'mr',
    })
    assert emerg_res.status_code == 200
    assert emerg_res.get_json()['is_emergency'] is True


def test_assistant_transcribe_wav_endpoint(client, monkeypatch):
    """Voice transcription endpoint validates audio and transcribes 16kHz PCM WAV cleanly."""
    import io
    # Missing file -> 400
    res_empty = client.post('/api/assistant/transcribe', data={'language': 'mr'})
    assert res_empty.status_code == 400

    # Invalid format -> 400
    res_bad = client.post(
        '/api/assistant/transcribe',
        data={'language': 'mr', 'audio': (io.BytesIO(b'not-a-wav-file-' * 20), 'bad.wav')},
        content_type='multipart/form-data',
    )
    assert res_bad.status_code == 400

    # Pure silence (0% mic amplitude) -> 422 diagnostic without calling network STT
    import wave
    import speech_recognition as sr

    silent_buf = io.BytesIO()
    with wave.open(silent_buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b'\x00\x00' * 1600)
    silent_buf.seek(0)
    res_silent = client.post(
        '/api/assistant/transcribe',
        data={'language': 'mr', 'audio': (silent_buf, 'silent.wav')},
        content_type='multipart/form-data',
    )
    assert res_silent.status_code == 422
    assert 'silence' in res_silent.get_json()['error'].lower()

    # Valid non-silent 16kHz mono PCM WAV -> 200 with mocked recognizer output
    wav_buf = io.BytesIO()
    with wave.open(wav_buf, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b'\x00\x04' * 1600)
    wav_buf.seek(0)

    monkeypatch.setattr(sr.Recognizer, 'recognize_google', lambda self, audio_data, language='en-IN': 'मला खोकला झाला आहे')
    res_ok = client.post(
        '/api/assistant/transcribe',
        data={'language': 'mr', 'audio': (wav_buf, 'voice.wav')},
        content_type='multipart/form-data',
    )
    assert res_ok.status_code == 200, res_ok.get_json()
    assert res_ok.get_json()['transcript'] == 'मला खोकला झाला आहे'


def test_assistant_tts_mp3_endpoint(client, monkeypatch):
    """Neural TTS endpoint validates text and streams audio/mpeg cleanly."""
    res_empty = client.post('/api/assistant/tts', json={'text': '   ', 'language': 'mr'})
    assert res_empty.status_code == 400

    import edge_tts

    class FakeComm:
        def __init__(self, text, voice):
            self.voice = voice

        async def stream(self):
            yield {'type': 'audio', 'data': b'ID3fake-mp3-audio-payload'}

    monkeypatch.setattr(edge_tts, 'Communicate', FakeComm)
    res_audio = client.post('/api/assistant/tts', json={'text': 'खोकला उपाय', 'language': 'mr'})
    assert res_audio.status_code == 200
    assert res_audio.mimetype == 'audio/mpeg'
    assert res_audio.data.startswith(b'ID3fake-mp3-audio-payload')


def test_mobile_upload_cors_mimetype_and_error_handling(client):
    """Mobile extensionless blobs, EXIF-rotated photos, CORS error headers, and unsupported files behave cleanly."""
    import io
    from PIL import Image

    origin = 'https://medikiosk-1.vercel.app'

    # 1. Extensionless mobile camera blob with image/jpeg content-type works cleanly with CORS headers
    img = Image.new('RGB', (320, 240), (245, 245, 245))
    exif = img.getexif()
    exif[274] = 6  # Orientation: 90 deg CW (typical mobile portrait photo)
    buf = io.BytesIO()
    img.save(buf, format='JPEG', exif=exif.tobytes())
    buf.seek(0)

    res_blob = client.post(
        '/api/reports/upload',
        headers={'Origin': origin},
        data={'file': (buf, 'blob', 'image/jpeg'), 'title': 'Mobile Camera Capture'},
        content_type='multipart/form-data',
    )
    assert res_blob.status_code == 200, res_blob.get_json()
    assert res_blob.headers.get('Access-Control-Allow-Origin') == origin
    assert res_blob.get_json()['report']['title'] == 'Mobile Camera Capture'

    # 2. Unsupported extension returns explicit 400 JSON with CORS headers (not silent success or missing CORS)
    bad_buf = io.BytesIO(b'PK\x03\x04not-a-medical-report')
    res_bad = client.post(
        '/api/reports/upload',
        headers={'Origin': origin},
        data={'file': (bad_buf, 'archive.zip', 'application/zip')},
        content_type='multipart/form-data',
    )
    assert res_bad.status_code == 400
    assert res_bad.headers.get('Access-Control-Allow-Origin') == origin
    assert 'Unsupported' in res_bad.get_json().get('message', '')

    # 3. CORS preflight on upload endpoint permits Authorization and Content-Type
    res_opt = client.options(
        '/api/reports/upload',
        headers={
            'Origin': origin,
            'Access-Control-Request-Method': 'POST',
            'Access-Control-Request-Headers': 'Authorization, Content-Type',
        },
    )
    assert res_opt.status_code in (200, 204)
    assert res_opt.headers.get('Access-Control-Allow-Origin') == origin

    # 4. PDF upload with digital text works cleanly and preserves CORS headers
    res_pdf_text = client.post(
        '/api/reports/analyze',
        headers={'Origin': origin},
        json={'title': 'Mobile Lab Report', 'text': 'Hemoglobin: 10.8 g/dL\nFasting Glucose: 148 mg/dL'},
    )
    assert res_pdf_text.status_code == 200
    assert res_pdf_text.headers.get('Access-Control-Allow-Origin') == origin
    rep = res_pdf_text.get_json()['report']
    assert len(rep['parameters']) >= 2


def test_direction_aware_clinical_accuracy_and_non_medical_rejection(client):
    """Low vs High biomarkers must yield accurate conditions and non-medical noise must not false-positive."""
    # 1. Hypoglycemia (Low fasting glucose) must NOT be misclassified as Type 2 Diabetes
    res_hypo = client.post('/api/reports/analyze', json={
        'title': 'Dr Lal PathLabs Sugar Check',
        'text': 'Glucose Fasting: 68.00 mg/dL (70.00 - 100.00)\nGlucose (PP): 80.00 mg/dL (70.00 - 140.00)',
    })
    assert res_hypo.status_code == 200
    rep_hypo = res_hypo.get_json()['report']
    assert rep_hypo['affected_organ'] == 'pancreas'
    assert 'Hypoglycemia' in rep_hypo['condition_name']
    assert 'Diabetes' not in rep_hypo['condition_name']
    avoid_en = " ".join(rep_hypo['analysis']['comprehensive_explanation']['en']['foods_to_avoid']).lower()
    assert 'refined white sugar' not in avoid_en

    # 2. High Hemoglobin -> Polycythemia (not Anemia); Low TSH -> Hyperthyroidism; Low WBC -> Leukopenia
    res_hb = client.post('/api/reports/analyze', json={'text': 'Hemoglobin: 19.2 g/dL (12.0 - 16.5)'})
    assert res_hb.status_code == 200
    assert 'Polycythemia' in res_hb.get_json()['report']['condition_name']

    res_tsh = client.post('/api/reports/analyze', json={'text': 'TSH: 0.08 uIU/mL (0.45 - 4.5)'})
    assert res_tsh.status_code == 200
    assert 'Hyperthyroidism' in res_tsh.get_json()['report']['condition_name']

    res_wbc = client.post('/api/reports/analyze', json={'text': 'Total Leukocyte Count (WBC): 2100 /cumm (4000 - 11000)'})
    assert res_wbc.status_code == 200
    assert 'Leukopenia' in res_wbc.get_json()['report']['condition_name']

    # 3. Non-medical software/academic document must not trigger fake biomarkers
    res_doc = client.post('/api/reports/analyze', json={
        'title': 'B.Tech CSE Project Report',
        'text': 'Academic Year : 2025-2026\nRAM : 4 GB\nChapter 1: System Architecture and Block Diagram\nVersion : 2.1',
    })
    assert res_doc.status_code == 200
    rep_doc = res_doc.get_json()['report']
    assert len(rep_doc['parameters']) == 0
    assert rep_doc['severity'] == 'Verification Needed'


# ==============================================================================
# 21. Comprehensive Safety, Anatomy Validation, Format & Multi-Page PDF Suite
# ==============================================================================

def _build_synthetic_xray(kind: str):
    """Creates synthetic monochrome radiograph images matching clinical projection geometries."""
    from PIL import Image, ImageDraw
    import io

    if kind == 'hand':
        img = Image.new('RGB', (240, 240), (10, 10, 10))
        draw = ImageDraw.Draw(img)
        draw.rectangle([(88, 138), (152, 225)], fill=(185, 185, 185))
        for x in (40, 78, 118, 158, 198):
            draw.line([(120, 148), (x, 28)], fill=(220, 220, 220), width=8)
        return img
    if kind == 'foot':
        img = Image.new('RGB', (160, 360), (8, 8, 8))
        draw = ImageDraw.Draw(img)
        draw.rectangle([(52, 10), (76, 155)], fill=(200, 200, 200))
        draw.rectangle([(98, 15), (112, 160)], fill=(215, 215, 215))
        draw.rectangle([(48, 160), (115, 235)], fill=(195, 195, 195))
        for x in (20, 48, 76, 104, 132):
            draw.line([(78, 225), (x, 345)], fill=(220, 220, 220), width=9)
        return img
    if kind == 'ankle':
        img = Image.new('RGB', (160, 360), (8, 8, 8))
        draw = ImageDraw.Draw(img)
        draw.ellipse([(42, 165), (118, 225)], fill=(210, 20, 20))
        draw.rectangle([(52, 10), (76, 155)], fill=(200, 200, 200))
        draw.rectangle([(98, 15), (112, 160)], fill=(215, 215, 215))
        draw.rectangle([(48, 160), (115, 235)], fill=(195, 195, 195))
        for x in (20, 48, 76, 104, 132):
            draw.line([(78, 225), (x, 345)], fill=(220, 220, 220), width=9)
        return img
    if kind == 'wrist':
        img = Image.new('RGB', (220, 280), (10, 10, 10))
        draw = ImageDraw.Draw(img)
        draw.rectangle([(78, 115), (104, 268)], fill=(205, 205, 205))
        draw.rectangle([(120, 120), (140, 268)], fill=(200, 200, 200))
        draw.rectangle([(50, 25), (170, 95)], fill=(210, 210, 210))
        return img
    # Low-contrast blurry unclear film
    img = Image.new('RGB', (200, 200), (20, 20, 20))
    draw = ImageDraw.Draw(img)
    draw.ellipse([(60, 60), (140, 140)], fill=(38, 38, 38))
    return img


def test_anatomical_region_accuracy_hand_foot_ankle_wrist_normal_unclear(client, monkeypatch):
    """Covers Hand, Foot, Ankle, Wrist, Normal Hand (no fake fracture), and Unclear X-ray via Gemini Vision."""
    import io

    # 1. Hand fracture X-ray -> must identify HAND, never FOOT/ANKLE (even with misleading filename!)
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'hand',
        'projection_or_view': 'PA', 'image_quality': 'good', 'confidence': 0.93,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [{'structure': 'Metacarpals', 'observation': 'Suspected metacarpal cortical break.', 'status': 'Possible Abnormality'}],
        'primary_summary': 'Hand radiograph showing suspected metacarpal cortical break.',
        'uncertainty_notes': ['Confirm clinically.'], 'suspected_severity': 'Severe',
    })
    hand_buf = io.BytesIO()
    _build_synthetic_xray('hand').save(hand_buf, format='PNG')
    hand_buf.seek(0)
    res_hand = client.post(
        '/api/reports/upload',
        data={'file': (hand_buf, 'foot_ankle_scan.png')},
        content_type='multipart/form-data',
    )
    assert res_hand.status_code == 200
    rep_hand = res_hand.get_json()['report']
    assert rep_hand['bone_part'] == 'hand'
    assert rep_hand['bone_part'] not in ('foot', 'ankle')
    assert 'foot' not in rep_hand['condition_name'].lower()
    assert 'ankle' not in rep_hand['condition_name'].lower()

    # 2. Foot fracture X-ray -> must identify FOOT
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'foot',
        'projection_or_view': 'AP', 'image_quality': 'good', 'confidence': 0.89,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [{'structure': '5th Metatarsal', 'observation': 'Possible 5th metatarsal lucency.', 'status': 'Possible Abnormality'}],
        'primary_summary': 'Foot radiograph with possible 5th metatarsal fracture.',
        'uncertainty_notes': [], 'suspected_severity': 'Severe',
    })
    foot_buf = io.BytesIO()
    _build_synthetic_xray('foot').save(foot_buf, format='PNG')
    foot_buf.seek(0)
    res_foot = client.post('/api/reports/upload', data={'file': (foot_buf, 'foot_xray.png')}, content_type='multipart/form-data')
    assert res_foot.status_code == 200
    rep_foot = res_foot.get_json()['report']
    assert rep_foot['bone_part'] == 'foot'
    assert 'foot' in rep_foot['condition_name'].lower()

    # 3. Ankle X-ray -> must identify ANKLE
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'ankle',
        'projection_or_view': 'Mortise', 'image_quality': 'good', 'confidence': 0.90,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [{'structure': 'Distal Fibula / Lateral Malleolus', 'observation': 'Possible malleolar irregularity.', 'status': 'Possible Abnormality'}],
        'primary_summary': 'Ankle radiograph localized to malleolar joint.',
        'uncertainty_notes': [], 'suspected_severity': 'Severe',
    })
    ankle_buf = io.BytesIO()
    _build_synthetic_xray('ankle').save(ankle_buf, format='PNG')
    ankle_buf.seek(0)
    res_ankle = client.post('/api/reports/upload', data={'file': (ankle_buf, 'ankle_mortise.png')}, content_type='multipart/form-data')
    assert res_ankle.status_code == 200
    rep_ankle = res_ankle.get_json()['report']
    assert rep_ankle['bone_part'] == 'ankle'
    assert 'ankle' in rep_ankle['condition_name'].lower()

    # 4. Wrist X-ray -> must identify WRIST
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'wrist',
        'projection_or_view': 'PA', 'image_quality': 'good', 'confidence': 0.87,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [{'structure': 'Carpals / Distal Radius', 'observation': 'Possible distal radial cortex step-off.', 'status': 'Possible Abnormality'}],
        'primary_summary': 'Wrist radiograph showing suspected distal radial abnormality.',
        'uncertainty_notes': [], 'suspected_severity': 'Severe',
    })
    wrist_buf = io.BytesIO()
    _build_synthetic_xray('wrist').save(wrist_buf, format='PNG')
    wrist_buf.seek(0)
    res_wrist = client.post('/api/reports/upload', data={'file': (wrist_buf, 'wrist_ap.png')}, content_type='multipart/form-data')
    assert res_wrist.status_code == 200
    rep_wrist = res_wrist.get_json()['report']
    assert rep_wrist['bone_part'] == 'wrist'
    assert 'wrist' in rep_wrist['condition_name'].lower()

    # 5. Normal hand X-ray -> must NEVER invent a fracture
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'hand',
        'projection_or_view': 'PA', 'image_quality': 'good', 'confidence': 0.92,
        'fracture_or_acute_sign': 'none_visible',
        'visual_findings_only': [{'structure': 'Hand Metacarpals & Phalanges', 'observation': 'Gross alignment preserved; no displaced fracture clearly seen on preview.', 'status': 'Normal'}],
        'primary_summary': 'Hand radiograph without gross fracture visible.',
        'uncertainty_notes': ['Subtle non-displaced hairline fractures cannot be excluded without full-resolution film review.'],
        'suspected_severity': 'Normal',
    })
    norm_buf = io.BytesIO()
    _build_synthetic_xray('hand').save(norm_buf, format='PNG')
    norm_buf.seek(0)
    res_norm = client.post('/api/reports/upload', data={'file': (norm_buf, 'normal_hand_scan.png')}, content_type='multipart/form-data')
    assert res_norm.status_code == 200
    rep_norm = res_norm.get_json()['report']
    assert rep_norm['severity'] == 'Normal'
    assert rep_norm['bone_part'] == 'hand'
    assert 'fracture' not in rep_norm['condition_name'].lower()

    # 6. Unclear / poor-quality X-ray -> must request radiologist review & not guess
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'uncertain',
        'projection_or_view': 'Unknown', 'image_quality': 'poor', 'confidence': 0.28,
        'fracture_or_acute_sign': 'uncertain',
        'visual_findings_only': [],
        'primary_summary': 'Severe low contrast and motion blur prevent anatomical identification.',
        'uncertainty_notes': ['Blurry low-contrast image.'], 'suspected_severity': 'Verification Needed',
    })
    unclear_buf = io.BytesIO()
    _build_synthetic_xray('unclear').save(unclear_buf, format='PNG')
    unclear_buf.seek(0)
    res_unclear = client.post('/api/reports/upload', data={'file': (unclear_buf, 'blurry_scan.png')}, content_type='multipart/form-data')
    assert res_unclear.status_code == 200
    rep_unclear = res_unclear.get_json()['report']
    assert rep_unclear['severity'] == 'Verification Needed'
    assert rep_unclear['bone_part'] is None
    assert rep_unclear['recommended_organ_3d'] is None
    assert rep_unclear['uncertainty_and_safety']['radiologist_review_required'] is True


def test_independent_anatomical_validation_blocks_hand_foot_mismatch():
    """Requirement 6: Independent validation layer blocks contradictory anatomy (hand image -> foot fracture)."""
    from services.validation_service import validate_radiology_output

    contradictory = {
        'modality': 'xray',
        'condition_name': 'Bone Fracture (Foot / Ankle)',
        'affected_organ': 'bones',
        'organ_display': 'Foot / Ankle Bones',
        'bone_part': 'foot',
        'anatomical_region': 'foot',
        'severity': 'Severe',
        'primary_finding': 'Suspected foot metatarsal fracture.',
        'simple_explanation': {'en': 'Foot fracture suspected.', 'hi': '', 'mr': ''},
        'pathological_details': [{'region': 'Foot', 'finding': 'Metatarsal break', 'status': 'Abnormal'}],
    }
    validated = validate_radiology_output(
        contradictory,
        visual_anatomy={'region': 'hand', 'confidence': 0.85, 'confidence_label': 'high'},
        text='',
        filename='xray_upload.png',
        is_radiograph=True,
    )
    assert validated['validation']['status'] == 'failed_blocked'
    assert validated['validation']['action'] == 'BLOCK_AND_ESCALATE'
    assert validated['severity'] == 'Verification Needed'
    assert 'foot' not in validated['condition_name'].lower()
    assert 'Unable to confidently identify the anatomical region' in validated['condition_name']


def test_supported_image_formats_jpg_jpeg_png_webp(client, monkeypatch):
    """Covers JPG, JPEG, PNG, and WEBP image uploads decoding & Vision flow cleanly."""
    import io

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'hand',
        'projection_or_view': 'PA', 'image_quality': 'good', 'confidence': 0.90,
        'fracture_or_acute_sign': 'none_visible',
        'visual_findings_only': [{'structure': 'Hand', 'observation': 'Hand bones aligned visually.', 'status': 'Normal'}],
        'primary_summary': 'Hand radiograph evaluated.', 'uncertainty_notes': [], 'suspected_severity': 'Normal',
    })
    img = _build_synthetic_xray('hand')

    for ext, pil_fmt, mime in [
        ('jpg', 'JPEG', 'image/jpeg'),
        ('jpeg', 'JPEG', 'image/jpeg'),
        ('png', 'PNG', 'image/png'),
        ('webp', 'WEBP', 'image/webp'),
    ]:
        buf = io.BytesIO()
        img.save(buf, format=pil_fmt)
        buf.seek(0)
        res = client.post(
            '/api/reports/upload',
            data={'file': (buf, f'scan_upload.{ext}', mime)},
            content_type='multipart/form-data',
        )
        assert res.status_code == 200, f"Failed for .{ext}: {res.get_json()}"
        rep = res.get_json()['report']
        assert rep['modality'] == 'xray'
        assert rep['bone_part'] == 'hand'
        assert rep['file_info']['format'] == ext.upper()


def _build_digital_pdf_bytes(pages_lines):
    """Builds a valid multi-page PDF-1.4 document with extractable Helvetica text using pure stdlib."""
    import io
    def _pdf_esc(s: str) -> str:
        return s.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')

    objects = []
    # 1: Catalog, 2: Pages, 3: Font
    objects.append("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n")
    page_ids = []
    next_id = 4
    page_objs = []
    for lines in pages_lines:
        page_id = next_id
        content_id = next_id + 1
        next_id += 2
        page_ids.append(f"{page_id} 0 R")
        stream_parts = ["BT", "/F1 11 Tf", "40 750 Td", "16 TL"]
        for line in lines:
            stream_parts.append(f"({_pdf_esc(line)}) Tj T*")
        stream_parts.append("ET")
        stream_bytes = "\n".join(stream_parts).encode('latin-1', errors='replace')
        page_objs.append(
            f"{page_id} 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>\nendobj\n"
        )
        page_objs.append(
            f"{content_id} 0 obj\n<< /Length {len(stream_bytes)} >>\nstream\n"
            + stream_bytes.decode('latin-1')
            + "\nendstream\nendobj\n"
        )

    objects.append(f"2 0 obj\n<< /Type /Pages /Kids [{' '.join(page_ids)}] /Count {len(page_ids)} >>\nendobj\n")
    objects.append("3 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n")
    objects.extend(page_objs)

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(buf.tell())
        buf.write(obj.encode('latin-1'))
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n".encode('latin-1'))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode('latin-1'))
    buf.write(f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode('latin-1'))
    return buf.getvalue()


def test_pdf_digital_scanned_multipage_dr_lal_corrupted_and_unsupported(client, tmp_path):
    """Covers Requirements 11-16: Digital PDF, Scanned PDF, Multi-page PDF, Dr Lal PathLabs PDF, Corrupted PDF, Unsupported."""
    import io
    import pypdf
    from PIL import Image, ImageDraw

    # 11 & 13 & 14: Multi-page Dr Lal PathLabs digital PDF (3 pages preserving order & all values)
    pdf_bytes = _build_digital_pdf_bytes([
        [
            "Dr Lal PathLabs",
            "Patient Name: Test Record",
            "Exam Date: 12/10/2026",
            "Hemoglobin: 11.2 g/dL (13.0 - 17.0) Low",
        ],
        [
            "Dr Lal PathLabs - Page 2 Biochemistry",
            "Glucose Fasting: 142 mg/dL (70.0 - 100.0) High",
            "Creatinine: 1.8 mg/dL (0.7 - 1.3) High",
        ],
        [
            "Dr Lal PathLabs - Page 3 Thyroid Profile",
            "TSH: 8.4 uIU/mL (0.45 - 4.50) High",
            "Impression: Anemia, elevated glucose, creatinine and TSH.",
        ],
    ])

    res_pdf = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(pdf_bytes), 'dr_lal_multipage.pdf', 'application/pdf')},
        content_type='multipart/form-data',
    )
    assert res_pdf.status_code == 200, res_pdf.get_json()
    rep_pdf = res_pdf.get_json()['report']
    assert rep_pdf['file_info']['page_count'] == 3
    assert rep_pdf['file_info']['pages_processed'] == 3
    assert rep_pdf['file_info']['digital_pages'] == [1, 2, 3]
    param_keys = {p['key'] for p in rep_pdf['parameters']}
    assert {'hemoglobin', 'glucose_fasting', 'creatinine', 'tsh'}.issubset(param_keys), param_keys
    assert rep_pdf['extracted_report_data']['metadata'].get('laboratory_or_hospital') == 'Dr Lal PathLabs'
    assert rep_pdf['extracted_report_data']['metadata'].get('examination_date') == '12/10/2026'
    assert len(rep_pdf['extracted_report_data']['impressions_in_report']) == 1

    # 12: Scanned (image-only) PDF built with Pillow invokes OCR / page processing pipeline cleanly
    scan_img = Image.new('RGB', (700, 260), (255, 255, 255))
    sdraw = ImageDraw.Draw(scan_img)
    sdraw.text((25, 35), "Dr Lal PathLabs\nHemoglobin: 10.5 g/dL (12.0 - 16.0)\nGlucose Fasting: 138 mg/dL (70 - 100)", fill=(15, 15, 15))
    scanned_buf = io.BytesIO()
    scan_img.save(scanned_buf, format='PDF')
    scanned_bytes = scanned_buf.getvalue()

    res_scanned = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(scanned_bytes), 'scanned_lab.pdf', 'application/pdf')},
        content_type='multipart/form-data',
    )
    assert res_scanned.status_code == 200
    rep_scanned = res_scanned.get_json()['report']
    assert rep_scanned['file_info']['page_count'] == 1
    assert rep_scanned['file_info']['ocr_pages'] == [1]

    # 15a: Corrupted PDF must return HTTP 400 with explicit readable error (never fake analysis)
    res_corrupt = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(b'%PDF-1.4\nNOT_A_VALID_PDF_STREAM_CORRUPTED'), 'broken_report.pdf', 'application/pdf')},
        content_type='multipart/form-data',
    )
    assert res_corrupt.status_code == 400
    assert 'corrupt' in res_corrupt.get_json()['message'].lower() or 'unreadable' in res_corrupt.get_json()['message'].lower()

    # 15b: Password-protected PDF must return HTTP 400 explaining password protection
    base_reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    enc_writer = pypdf.PdfWriter()
    enc_writer.add_page(base_reader.pages[0])
    enc_writer.encrypt("secret")
    enc_buf = io.BytesIO()
    enc_writer.write(enc_buf)
    enc_bytes = enc_buf.getvalue()
    res_enc = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(enc_bytes), 'locked_report.pdf', 'application/pdf')},
        content_type='multipart/form-data',
    )
    assert res_enc.status_code == 400
    assert 'password' in res_enc.get_json()['message'].lower()

    # 16: Unsupported file format must return HTTP 400 even if auxiliary text is sent
    res_unsup = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(b'MZ\x90\x00binarypayload'), 'malware.exe', 'application/octet-stream')},
        content_type='multipart/form-data',
    )
    assert res_unsup.status_code == 400
    assert 'unsupported' in res_unsup.get_json()['message'].lower()


def test_sequential_uploads_zero_cross_contamination(client, monkeypatch):
    """Sequential uploads (Foot -> Hand X-ray; Blood Lab -> X-ray) never contaminate each other."""
    import io

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'foot',
        'projection_or_view': 'AP', 'image_quality': 'good', 'confidence': 0.90,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [{'structure': 'Metatarsal', 'observation': 'Focal discontinuity.', 'status': 'Possible Abnormality'}],
        'primary_summary': 'Foot radiograph abnormality.', 'uncertainty_notes': [], 'suspected_severity': 'Severe',
    })
    foot_buf = io.BytesIO()
    _build_synthetic_xray('foot').save(foot_buf, format='PNG')
    foot_buf.seek(0)
    r1 = client.post('/api/reports/upload', data={'file': (foot_buf, 'upload_1.png')}, content_type='multipart/form-data')
    assert r1.status_code == 200
    rep1 = r1.get_json()['report']
    assert rep1['bone_part'] == 'foot'

    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'hand',
        'projection_or_view': 'PA', 'image_quality': 'good', 'confidence': 0.93,
        'fracture_or_acute_sign': 'suspected',
        'visual_findings_only': [{'structure': 'Hand Phalanges', 'observation': 'Focal phalangeal abnormality.', 'status': 'Possible Abnormality'}],
        'primary_summary': 'Hand radiograph abnormality.', 'uncertainty_notes': [], 'suspected_severity': 'Severe',
    })
    hand_buf = io.BytesIO()
    _build_synthetic_xray('hand').save(hand_buf, format='PNG')
    hand_buf.seek(0)
    r2 = client.post('/api/reports/upload', data={'file': (hand_buf, 'upload_2.png')}, content_type='multipart/form-data')
    assert r2.status_code == 200
    rep2 = r2.get_json()['report']
    assert rep2['bone_part'] == 'hand'
    assert rep2['bone_part'] not in ('foot', 'ankle')
    assert 'foot' not in rep2['condition_name'].lower()
    assert rep2['request_analysis_id'] != rep1['request_analysis_id']
    assert len(rep2['parameters']) == 0

    r3 = client.post(
        '/api/reports/upload',
        data={'text': 'Hemoglobin: 9.8 g/dL (13.0 - 17.0)\nCholesterol: 265 mg/dL (< 200)'},
        content_type='multipart/form-data',
    )
    assert r3.status_code == 200
    rep3 = r3.get_json()['report']
    assert rep3['modality'] == 'blood_test'
    assert rep3.get('bone_part') is None
    assert len(rep3['parameters']) >= 2


# ==============================================================================
# 22. Gemini Vision Multi-Modality, Error/Rate-Limit, Mismatch & Anti-Simulation Tests
# ==============================================================================

def test_gemini_vision_modalities_leg_hand_chest_spine_head_mri_ct_usg_ecg(client, monkeypatch):
    """Requirement 14: Tests leg, hand, chest, spine, head, MRI, CT, ultrasound, and ECG via Gemini Vision."""
    import io
    from PIL import Image, ImageDraw

    # Use representative real X-ray images from backend/uploads where available, plus synthetic scans
    uploads_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'uploads')
    real_hand = os.path.join(uploads_dir, 'user_3_Screenshot_2026-12-12_133104.png')
    real_leg = os.path.join(uploads_dir, 'user_3_Screenshot_2026-12-12_102945.png')
    real_skull = os.path.join(uploads_dir, 'user_3_Screenshot_2026-12-12_122348.png')

    scenarios = [
        # (filename_override, file_path_or_none, gemini_response, expected_mod, expected_organ, expected_bone)
        ('hand_scan.png', real_leg if os.path.exists(real_leg) else None, {
            'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'lower_leg',
            'projection_or_view': 'AP/Lateral', 'image_quality': 'good', 'confidence': 0.94,
            'fracture_or_acute_sign': 'suspected',
            'visual_findings_only': [{'structure': 'Tibial Shaft', 'observation': 'Cortical discontinuity in mid tibia.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'Lower leg radiograph showing tibial shaft break; filename ignored.',
            'uncertainty_notes': [], 'suspected_severity': 'Severe',
        }, 'xray', 'bones', 'lower_leg'),
        ('foot_fracture.png', real_hand if os.path.exists(real_hand) else None, {
            'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'hand',
            'projection_or_view': 'PA', 'image_quality': 'good', 'confidence': 0.95,
            'fracture_or_acute_sign': 'suspected',
            'visual_findings_only': [{'structure': '5th Phalanx', 'observation': 'Suspected 5th phalanx cortical step-off.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'Hand radiograph with suspected finger fracture; filename ignored.',
            'uncertainty_notes': [], 'suspected_severity': 'Severe',
        }, 'xray', 'bones', 'hand'),
        ('xray_chest.png', None, {
            'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'chest',
            'projection_or_view': 'PA', 'image_quality': 'good', 'confidence': 0.90,
            'fracture_or_acute_sign': 'not_applicable',
            'visual_findings_only': [{'structure': 'Left Lung Base', 'observation': 'Patchy opacity in lower zone.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'Chest radiograph showing patchy opacity in lower lung zone.',
            'uncertainty_notes': ['Clinical correlation needed.'], 'suspected_severity': 'Moderate',
        }, 'xray', 'lungs', None),
        ('xray_spine.png', None, {
            'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'spine',
            'projection_or_view': 'Lateral', 'image_quality': 'good', 'confidence': 0.88,
            'fracture_or_acute_sign': 'uncertain',
            'visual_findings_only': [{'structure': 'Lumbar Vertebrae', 'observation': 'Anterior osteophytic lipping.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'Lateral lumbar spine radiograph with degenerative lipping.',
            'uncertainty_notes': [], 'suspected_severity': 'Moderate',
        }, 'xray', 'bones', 'spine'),
        ('xray_head.png', real_skull if os.path.exists(real_skull) else None, {
            'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'skull',
            'projection_or_view': 'Lateral', 'image_quality': 'good', 'confidence': 0.91,
            'fracture_or_acute_sign': 'suspected',
            'visual_findings_only': [{'structure': 'Parietal Bone', 'observation': 'Linear cranial vault lucency.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'Skull radiograph with linear cranial lucency.',
            'uncertainty_notes': [], 'suspected_severity': 'Severe',
        }, 'xray', 'bones', 'skull'),
        ('brain_mri.png', None, {
            'is_medical_image': True, 'image_category': 'mri', 'anatomical_region': 'brain',
            'projection_or_view': 'Axial FLAIR', 'image_quality': 'good', 'confidence': 0.89,
            'fracture_or_acute_sign': 'not_applicable',
            'visual_findings_only': [{'structure': 'Cerebral Parenchyma', 'observation': 'Focal hyperintense lesion in left frontal region.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'Brain MRI showing focal frontal hyperintensity.',
            'uncertainty_notes': ['Formal radiologist MRI read required.'], 'suspected_severity': 'Severe',
        }, 'mri', 'brain', None),
        ('kidney_ct.png', None, {
            'is_medical_image': True, 'image_category': 'ct_scan', 'anatomical_region': 'kidneys',
            'projection_or_view': 'Axial NCCT', 'image_quality': 'good', 'confidence': 0.86,
            'fracture_or_acute_sign': 'not_applicable',
            'visual_findings_only': [{'structure': 'Right Kidney', 'observation': 'Hyperdense focus within renal pelvis.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'CT scan localized to kidneys showing hyperdense focus.',
            'uncertainty_notes': ['Size must be measured on calibrated PACS viewer.'], 'suspected_severity': 'Moderate',
        }, 'ct_scan', 'kidneys', None),
        ('liver_usg.png', None, {
            'is_medical_image': True, 'image_category': 'ultrasound', 'anatomical_region': 'liver',
            'projection_or_view': 'B-mode Subcostal', 'image_quality': 'moderate', 'confidence': 0.82,
            'fracture_or_acute_sign': 'not_applicable',
            'visual_findings_only': [{'structure': 'Hepatic Parenchyma', 'observation': 'Increased diffuse echogenicity.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'Ultrasound image localized to liver with increased echogenicity.',
            'uncertainty_notes': ['Operator-dependent ultrasound sweep.'], 'suspected_severity': 'Mild',
        }, 'ultrasound', 'liver', None),
        ('heart_ecg.png', None, {
            'is_medical_image': True, 'image_category': 'ecg', 'anatomical_region': 'heart',
            'projection_or_view': '12-Lead Strip', 'image_quality': 'good', 'confidence': 0.87,
            'fracture_or_acute_sign': 'not_applicable',
            'visual_findings_only': [{'structure': 'Rhythm Trace', 'observation': 'Irregularly irregular QRS spacing noted.', 'status': 'Possible Abnormality'}],
            'primary_summary': 'ECG strip showing irregular rhythm pattern requiring cardiology review.',
            'uncertainty_notes': ['Baseline calibration must be verified on original strip.'], 'suspected_severity': 'Severe',
        }, 'ecg', 'heart', None),
    ]

    for fn, path, v_payload, exp_mod, exp_org, exp_bone in scenarios:
        _mock_gemini_vision(monkeypatch, lambda _b, p=v_payload: p)
        if path:
            with open(path, 'rb') as f:
                img_bytes = f.read()
        else:
            tmp_im = Image.new('RGB', (220, 220), (18, 18, 18))
            ImageDraw.Draw(tmp_im).rectangle([(40, 40), (180, 180)], fill=(195, 195, 195))
            b = io.BytesIO()
            tmp_im.save(b, format='PNG')
            img_bytes = b.getvalue()

        res = client.post(
            '/api/reports/upload',
            data={'file': (io.BytesIO(img_bytes), fn)},
            content_type='multipart/form-data',
        )
        assert res.status_code == 200, f"Failed scenario {fn}: {res.get_json()}"
        rep = res.get_json()['report']
        assert rep['modality'] == exp_mod, (fn, rep['modality'])
        assert rep['affected_organ'] == exp_org, (fn, rep['affected_organ'])
        assert rep.get('bone_part') == exp_bone, (fn, rep.get('bone_part'))
        assert rep['vision_analysis']['status'] == 'ok'
        assert rep['validation']['vision_source'] == 'gemini_vision'
        assert rep['uncertainty_and_safety']['radiologist_review_required'] is True


def test_gemini_vision_missing_key_errors_timeout_and_rate_limits(client, monkeypatch):
    """Verifies timeout, HTTP 429, HTTP 401, local rate limit, and missing-key lab continuity."""
    import io
    import urllib.error
    from PIL import Image, ImageDraw
    from services import gemini_vision_service

    img = _build_synthetic_xray('hand')
    def _post_img(fname='xray_scan.png', extra=None):
        b = io.BytesIO()
        img.save(b, format='PNG')
        b.seek(0)
        data = {'file': (b, fname)}
        if extra:
            data.update(extra)
        return client.post('/api/reports/upload', data=data, content_type='multipart/form-data')

    # 1. Missing GEMINI_API_KEY + lab report JPEG still extracts real biomarkers!
    monkeypatch.delenv('GEMINI_API_KEY', raising=False)
    lab_jpeg = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'uploads', 'user_3_WhatsApp_Image_2026-10-22_at_4.04.50_PM.jpeg')
    if os.path.exists(lab_jpeg):
        with open(lab_jpeg, 'rb') as f:
            res_lab = client.post('/api/reports/upload', data={'file': (f, 'lal_lab.jpeg')}, content_type='multipart/form-data')
        assert res_lab.status_code == 200
        assert res_lab.get_json()['report']['modality'] == 'blood_test'
        assert len(res_lab.get_json()['report']['parameters']) >= 1

    # 2. Timeout -> Verification Needed, never invented Normal
    gemini_vision_service._reset_rate_limiter_for_tests()
    monkeypatch.setenv('GEMINI_API_KEY', 'test-key-timeout')
    def _raise_timeout(*_a, **_kw):
        raise TimeoutError('Read timed out')
    monkeypatch.setattr(gemini_vision_service, '_call_gemini_generate_content', _raise_timeout)
    r_to = _post_img()
    assert r_to.status_code == 200
    assert r_to.get_json()['report']['severity'] == 'Verification Needed'
    assert r_to.get_json()['report']['image_interpretation']['status'] == 'timeout'

    # 3. HTTP 429 Rate limit -> safe Verification Needed
    def _raise_429(*_a, **_kw):
        raise urllib.error.HTTPError('https://generativelanguage.googleapis.com/', 429, 'Too Many Requests', {}, None)
    monkeypatch.setattr(gemini_vision_service, '_call_gemini_generate_content', _raise_429)
    r_429 = _post_img()
    assert r_429.status_code == 200
    assert r_429.get_json()['report']['severity'] == 'Verification Needed'
    assert r_429.get_json()['report']['image_interpretation']['status'] == 'rate_limited'

    # 4. Local RPM sliding-window rate limit
    monkeypatch.setenv('GEMINI_VISION_RPM_LIMIT', '1')
    gemini_vision_service._reset_rate_limiter_for_tests()
    _mock_gemini_vision(monkeypatch, lambda _b: {
        'is_medical_image': True, 'image_category': 'xray', 'anatomical_region': 'hand',
        'image_quality': 'good', 'confidence': 0.90, 'fracture_or_acute_sign': 'none_visible',
        'visual_findings_only': [], 'primary_summary': 'Hand view', 'uncertainty_notes': [], 'suspected_severity': 'Normal',
    })
    assert _post_img().get_json()['report']['bone_part'] == 'hand'
    r_rpm = _post_img()
    assert r_rpm.get_json()['report']['image_interpretation']['status'] == 'rate_limited'
    assert r_rpm.get_json()['report']['severity'] == 'Verification Needed'


def test_validation_service_cross_compartment_and_no_fake_radiology_defaults(client):
    """Verifies cross-compartment validation blocking and zero fabricated Normal defaults in imaging text mode."""
    from services.validation_service import validate_radiology_output

    for vis_reg, bad_prop, bad_cond in [
        ('chest', 'knee', 'Suspected Knee Fracture'),
        ('skull', 'lower_leg', 'Lower Leg Tibia Fracture'),
        ('spine', 'hand', 'Hand Fracture'),
    ]:
        blocked = validate_radiology_output(
            {
                'modality': 'xray', 'condition_name': bad_cond, 'affected_organ': 'bones',
                'bone_part': bad_prop, 'anatomical_region': bad_prop, 'severity': 'Severe',
                'primary_finding': bad_cond, 'simple_explanation': {'en': bad_cond},
            },
            vision_result={
                'status': 'ok', 'is_medical_image': True, 'image_category': 'xray',
                'anatomical_region': vis_reg, 'confidence': 0.91, 'confidence_label': 'high', 'image_quality': 'good',
            },
        )
        assert blocked['validation']['status'] == 'failed_blocked'
        assert blocked['severity'] == 'Verification Needed'
        assert blocked['bone_part'] is None

    # Text-only empty/ambiguous MRI/CT/USG/ECG must return Verification Needed (NOT fabricated Normal!)
    for mod in ('mri', 'ct_scan', 'ultrasound', 'ecg'):
        res = client.post('/api/reports/analyze', json={'modality': mod, 'text': 'Patient copy header only'})
        assert res.status_code == 200
        rep = res.get_json()['report']
        assert rep['severity'] == 'Verification Needed'
        assert rep['recommended_organ_3d'] is None


def test_frontend_never_exposes_gemini_api_key():
    """Requirement 2: GEMINI_API_KEY must stay strictly backend-only and never appear in frontend code."""
    fe_root = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'frontend', 'src')
    for root, _, files in os.walk(fe_root):
        for fn in files:
            if fn.endswith(('.js', '.jsx', '.ts', '.tsx')):
                full = os.path.join(root, fn)
                with open(full, 'r', encoding='utf-8', errors='ignore') as f:
                    content = f.read()
                assert 'GEMINI_API_KEY' not in content, f"Secret leaked in {full}"
                assert 'generativelanguage.googleapis.com' not in content, f"Direct API URL in {full}"


class _FakeUrlopenResponse:
    """Minimal context-manager HTTP response stub for urllib.request.urlopen tests."""
    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode('utf-8')

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def _make_gemini_candidate_response(region: str = 'hand', category: str = 'xray') -> dict:
    return {
        'candidates': [{
            'content': {
                'parts': [{
                    'text': json.dumps({
                        'is_medical_image': True,
                        'image_category': category,
                        'anatomical_region': region,
                        'projection_or_view': 'PA',
                        'image_quality': 'good',
                        'confidence': 0.91,
                        'fracture_or_acute_sign': 'none_visible',
                        'visual_findings_only': [],
                        'primary_summary': f'{region} scan evaluated cleanly.',
                        'uncertainty_notes': [],
                        'suspected_severity': 'Normal',
                    })
                }]
            }
        }]
    }


def _write_temp_xray(tmp_path) -> str:
    p = tmp_path / 'sample_hand.png'
    _build_synthetic_xray('hand').save(p, format='PNG')
    return str(p)


def test_gemini_vision_retry_backoff_and_secret_safe_logging(monkeypatch, caplog):
    """Covers HTTP 503/429 retries, Timeout/URLError retries, non-retry on permanent errors, and log hygiene."""
    import logging
    import urllib.error
    from services import gemini_vision_service

    secret_key = 'AIzaSyFakeSecretUnitTestKey999'
    endpoint = 'https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent'

    # 1. HTTP 503 retries twice with exponential backoff (1.0s, 2.0s) then succeeds on 3rd attempt
    sleep_delays = []
    monkeypatch.setattr(gemini_vision_service.time, 'sleep', lambda d: sleep_delays.append(d))
    calls = {'n': 0}

    def _urlopen_503(req, timeout=0):
        calls['n'] += 1
        if calls['n'] < 3:
            raise urllib.error.HTTPError(endpoint, 503, 'Service Unavailable', {}, None)
        return _FakeUrlopenResponse(_make_gemini_candidate_response('hand'))

    monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_503)
    with caplog.at_level(logging.WARNING):
        out_503 = gemini_vision_service._call_gemini_generate_content(endpoint, secret_key, {'x': 1}, 45.0)
    assert calls['n'] == 3
    assert sleep_delays == [1.0, 2.0]
    assert 'candidates' in out_503
    assert secret_key not in caplog.text

    # 2. HTTP 429 retries with exponential backoff then succeeds on attempt 2
    sleep_delays.clear()
    calls['n'] = 0

    def _urlopen_429(req, timeout=0):
        calls['n'] += 1
        if calls['n'] == 1:
            raise urllib.error.HTTPError(endpoint, 429, 'Too Many Requests', {}, None)
        return _FakeUrlopenResponse(_make_gemini_candidate_response('foot'))

    monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_429)
    out_429 = gemini_vision_service._call_gemini_generate_content(endpoint, secret_key, {'x': 1}, 45.0)
    assert calls['n'] == 2
    assert sleep_delays == [1.0]
    assert 'candidates' in out_429

    # 3. Socket/TimeoutError and transient URLError retry up to max 3 attempts
    for transient_exc in (
        TimeoutError('timed out'),
        urllib.error.URLError(TimeoutError('connect timed out')),
        urllib.error.URLError(ConnectionResetError('reset by peer')),
    ):
        sleep_delays.clear()
        calls['n'] = 0

        def _urlopen_timeout(req, timeout=0, exc_obj=transient_exc):
            calls['n'] += 1
            if calls['n'] < 3:
                raise exc_obj
            return _FakeUrlopenResponse(_make_gemini_candidate_response('wrist'))

        monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_timeout)
        out_to = gemini_vision_service._call_gemini_generate_content(endpoint, secret_key, {'x': 1}, 45.0)
        assert calls['n'] == 3
        assert sleep_delays == [1.0, 2.0]
        assert 'candidates' in out_to

    # 4. Permanent HTTP 400 / 401 / 403 and non-transient URLError must NOT retry
    for perm_exc in (
        urllib.error.HTTPError(endpoint, 400, 'Bad Request', {}, None),
        urllib.error.HTTPError(endpoint, 401, 'Unauthorized', {}, None),
        urllib.error.HTTPError(endpoint, 403, 'Forbidden', {}, None),
        urllib.error.URLError('unknown url type: ftp'),
    ):
        sleep_delays.clear()
        calls['n'] = 0

        def _urlopen_perm(req, timeout=0, exc_obj=perm_exc):
            calls['n'] += 1
            raise exc_obj

        monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_perm)
        try:
            gemini_vision_service._call_gemini_generate_content(endpoint, secret_key, {'x': 1}, 45.0)
            assert False, f'Expected {type(perm_exc)} to be raised immediately'
        except (urllib.error.HTTPError, urllib.error.URLError):
            pass
        assert calls['n'] == 1, f'Permanent error retried unexpectedly: {perm_exc}'
        assert sleep_delays == []


def test_gemini_vision_model_fallback_env_config_and_graceful_failures(monkeypatch, tmp_path):
    """Covers env model/timeout/RPM, primary success, 404 fallback, auth no-fallback, and all-fail."""
    import urllib.error
    from services import gemini_vision_service

    img_path = _write_temp_xray(tmp_path)
    monkeypatch.setenv('GEMINI_API_KEY', 'unit-test-gemini-key')
    monkeypatch.setenv('GEMINI_VISION_MODEL', 'gemini-3.8-flash')
    monkeypatch.setenv('GEMINI_VISION_TIMEOUT_SEC', '45')
    monkeypatch.setenv('GEMINI_VISION_RPM_LIMIT', '10')
    monkeypatch.setattr(gemini_vision_service.time, 'sleep', lambda _d: None)
    gemini_vision_service._reset_rate_limiter_for_tests()

    # 1. Successful primary model response + timeout=45 forwarded to urlopen
    seen_endpoints = []
    seen_timeouts = []

    def _urlopen_primary_ok(req, timeout=0):
        seen_endpoints.append(req.full_url)
        seen_timeouts.append(timeout)
        return _FakeUrlopenResponse(_make_gemini_candidate_response('hand'))

    monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_primary_ok)
    res_ok = gemini_vision_service.analyze_medical_image_with_gemini(img_path)
    assert res_ok['status'] == 'ok'
    assert res_ok['model'] == 'gemini-3.8-flash'
    assert res_ok['anatomical_region'] == 'hand'
    assert seen_timeouts == [45.0]
    assert 'models/gemini-3.8-flash:generateContent' in seen_endpoints[0]

    # 2. HTTP 404 model fallback: primary 404 immediately tries fallback without retries
    seen_endpoints.clear()
    gemini_vision_service._reset_rate_limiter_for_tests()

    def _urlopen_404_then_ok(req, timeout=0):
        seen_endpoints.append(req.full_url)
        if 'gemini-3.8-flash' in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 404, 'Not Found', {}, None)
        return _FakeUrlopenResponse(_make_gemini_candidate_response('foot'))

    monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_404_then_ok)
    res_fb = gemini_vision_service.analyze_medical_image_with_gemini(img_path)
    assert res_fb['status'] == 'ok'
    assert res_fb['model'] == 'gemini-3-flash-preview'
    assert res_fb['anatomical_region'] == 'foot'
    assert len(seen_endpoints) == 2

    # 2b. TimeoutError on primary model also falls back to next configured model
    seen_endpoints.clear()
    gemini_vision_service._reset_rate_limiter_for_tests()

    def _urlopen_timeout_then_ok(req, timeout=0):
        seen_endpoints.append(req.full_url)
        if 'gemini-3.8-flash' in req.full_url:
            raise TimeoutError('Read timed out')
        return _FakeUrlopenResponse(_make_gemini_candidate_response('hand'))

    monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_timeout_then_ok)
    res_to_fb = gemini_vision_service.analyze_medical_image_with_gemini(img_path)
    assert res_to_fb['status'] == 'ok'
    assert res_to_fb['model'] == 'gemini-3-flash-preview'
    assert res_to_fb['anatomical_region'] == 'hand'
    assert len(seen_endpoints) == 4  # 3 timeouts on primary + 1 success on fallback

    # 3. Permanent HTTP 401/403 authentication errors: no retries and NO fallback models
    for auth_code in (401, 403):
        seen_endpoints.clear()
        gemini_vision_service._reset_rate_limiter_for_tests()

        def _urlopen_auth_fail(req, timeout=0, code=auth_code):
            seen_endpoints.append(req.full_url)
            raise urllib.error.HTTPError(req.full_url, code, 'Auth Error', {}, None)

        monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_auth_fail)
        res_auth = gemini_vision_service.analyze_medical_image_with_gemini(img_path)
        assert res_auth['status'] == 'auth_error'
        assert len(seen_endpoints) == 1, f'Expected single attempt for HTTP {auth_code}, got {seen_endpoints}'

    # 4. All models failing gracefully (HTTP 503 retries x3 per model across all configured models)
    seen_endpoints.clear()
    gemini_vision_service._reset_rate_limiter_for_tests()

    def _urlopen_all_503(req, timeout=0):
        seen_endpoints.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 503, 'Unavailable', {}, None)

    monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_all_503)
    res_all_fail = gemini_vision_service.analyze_medical_image_with_gemini(img_path)
    assert res_all_fail['status'] == 'error'
    assert '503' in res_all_fail['message']
    assert len(seen_endpoints) == 9  # 3 models x 3 attempts each

    # 5. RPM limit read from GEMINI_VISION_RPM_LIMIT=10: 10 allowed, 11th rate-limited
    gemini_vision_service._reset_rate_limiter_for_tests()
    monkeypatch.setattr(gemini_vision_service.urllib.request, 'urlopen', _urlopen_primary_ok)
    for idx in range(10):
        res_r = gemini_vision_service.analyze_medical_image_with_gemini(img_path)
        assert res_r['status'] == 'ok', f'Unexpected failure on call {idx + 1}: {res_r}'
    res_limit = gemini_vision_service.analyze_medical_image_with_gemini(img_path)
    assert res_limit['status'] == 'rate_limited'


def test_truncated_trailing_jpeg_recovery_and_upload_byte_integrity(client, monkeypatch, caplog):
    """Covers trailing-EOI truncated X-ray JPEGs, byte-integrity checks, corrupt rejection, and structured logging."""
    import io
    import logging
    from PIL import Image, ImageDraw
    from services.gemini_vision_service import _prepare_image_payload

    # Build a crisp realistic monochrome X-ray-style JPEG whose strict Pillow decode fails on trailing cut
    base_im = _build_synthetic_xray('hand').resize((480, 480))
    buf = io.BytesIO()
    base_im.save(buf, format='JPEG', quality=92)
    full_jpeg = buf.getvalue()
    assert full_jpeg.endswith(b'\xff\xd9')

    # Mock Gemini Vision call while exercising REAL _prepare_image_payload -> open_image_safe end-to-end
    def _mock_gemini_with_real_prep(monkeypatch_obj, region, mod='xray'):
        from services import gemini_vision_service
        monkeypatch_obj.setenv('GEMINI_API_KEY', 'unit-test-key')
        monkeypatch_obj.setattr(gemini_vision_service, '_check_and_record_rate_limit', lambda: True)

        def _fake_post(_ep, _k, body, _t):
            # Confirm real _prepare_image_payload generated valid non-empty base64 image data
            b64_data = body['contents'][0]['parts'][1]['inline_data']['data']
            assert len(b64_data) > 500
            return _make_gemini_candidate_response(region=region, category=mod)

        monkeypatch_obj.setattr(gemini_vision_service, '_call_gemini_generate_content', _fake_post)

    # 1. Two JPG X-ray uploads missing trailing bytes (11 bytes & 63 bytes) must succeed end-to-end
    for cut_bytes, fname, region in [
        (11, 'xray_hand_cut11.jpg', 'hand'),
        (63, 'xray_foot_cut63.jpg', 'foot'),
    ]:
        payload = full_jpeg[:-cut_bytes]
        _mock_gemini_with_real_prep(monkeypatch, region, 'xray')
        with caplog.at_level(logging.INFO):
            res = client.post(
                '/api/reports/upload',
                data={
                    'file': (io.BytesIO(payload), fname, 'image/jpeg'),
                    'original_file_size': str(len(payload)),
                    'upload_file_size': str(len(payload)),
                    'original_mime_type': 'image/jpeg',
                },
                content_type='multipart/form-data',
            )
        assert res.status_code == 200, f'Expected HTTP 200 for {fname}, got {res.status_code}: {res.get_json()}'
        rep = res.get_json()['report']
        assert rep['bone_part'] == region
        assert rep['file_info']['size_bytes'] == len(payload)
        assert rep['file_info']['received_size_bytes'] == len(payload)
        assert rep['file_info']['original_size_bytes'] == len(payload)
        assert rep['file_info']['upload_size_verified'] is True

    # 2. Genuine network/FormData truncation (received bytes != upload_file_size) must reject HTTP 400 + log telemetry
    caplog.clear()
    with caplog.at_level(logging.ERROR):
        res_mismatch = client.post(
            '/api/reports/upload',
            data={
                'file': (io.BytesIO(full_jpeg[:-100]), 'xray_partial.jpg', 'image/jpeg'),
                'original_file_size': str(len(full_jpeg)),
                'upload_file_size': str(len(full_jpeg)),
                'original_mime_type': 'image/jpeg',
            },
            content_type='multipart/form-data',
        )
    assert res_mismatch.status_code == 400
    err_json = res_mismatch.get_json()
    assert err_json['error'] == 'UPLOAD_TRUNCATED'
    assert f'expected {len(full_jpeg)} bytes' in err_json['message']
    assert 'stage=file_save' in caplog.text
    assert f'original_size={len(full_jpeg)}' in caplog.text
    assert f'received_size={len(full_jpeg) - 100}' in caplog.text
    assert 'mime_type=image/jpeg' in caplog.text
    assert 'ext=.jpg' in caplog.text

    # 3. Genuinely corrupt/garbage .jpg & truncated header must STILL fail HTTP 400 + structured diagnostic log
    for bad_name, bad_bytes in [
        ('corrupt_garbage.jpg', b'NOT_A_REAL_JPEG_CONTENT_AT_ALL'),
        ('corrupt_header_only.jpg', full_jpeg[:120]),
    ]:
        caplog.clear()
        with caplog.at_level(logging.ERROR):
            res_bad = client.post(
                '/api/reports/upload',
                data={
                    'file': (io.BytesIO(bad_bytes), bad_name, 'image/jpeg'),
                    'original_file_size': str(len(bad_bytes)),
                    'upload_file_size': str(len(bad_bytes)),
                    'original_mime_type': 'image/jpeg',
                },
                content_type='multipart/form-data',
            )
        assert res_bad.status_code == 400
        assert res_bad.get_json()['error'] == 'CORRUPTED_IMAGE'
        assert 'stage=image_validation_decode' in caplog.text
        assert f'received_size={len(bad_bytes)}' in caplog.text
        assert 'mime_type=image/jpeg' in caplog.text
        assert 'ext=.jpg' in caplog.text

    # 4. MRI JPEG/PNG & WebP multi-format uploads work seamlessly with byte verification
    _mock_gemini_with_real_prep(monkeypatch, 'brain', 'mri')
    mri_im = Image.new('RGB', (280, 280), (22, 22, 22))
    ImageDraw.Draw(mri_im).ellipse([(50, 50), (230, 230)], fill=(140, 140, 140))
    for ext, fmt, mime in [('jpg', 'JPEG', 'image/jpeg'), ('png', 'PNG', 'image/png'), ('webp', 'WEBP', 'image/webp')]:
        b = io.BytesIO()
        mri_im.save(b, format=fmt)
        raw_b = b.getvalue()
        res_mri = client.post(
            '/api/reports/upload',
            data={
                'file': (io.BytesIO(raw_b), f'brain_mri.{ext}', mime),
                'modality': 'mri',
                'original_file_size': str(len(raw_b)),
                'upload_file_size': str(len(raw_b)),
                'original_mime_type': mime,
            },
            content_type='multipart/form-data',
        )
        assert res_mri.status_code == 200
        mri_rep = res_mri.get_json()['report']
        assert mri_rep['modality'] == 'mri'
        assert mri_rep['affected_organ'] == 'brain'
        assert mri_rep['file_info']['received_size_bytes'] == len(raw_b)


def test_written_lab_report_preserves_printed_labels_and_flags_verification(client):
    """
    Written lab reports must preserve explicit printed HIGH/LOW/NORMAL/ABNORMAL labels
    even when internal fallback ranges would differ, compare unlabelled items against
    the report's own reference ranges, and flag missing-ref or unreadable items for verification.
    """
    report_text = """
    CITY DIAGNOSTIC LABORATORY
    Patient Reference: Lab Verification Case
    Examination Date: 12-03-2026

    Hemoglobin: 12.6 g/dL [13.5 - 17.5] LOW
    TSH: 5.1 uIU/mL NORMAL
    CRP (C-Reactive Protein): 18 mg/L ABNORMAL
    Fasting Blood Sugar (FBS): 142 mg/dL (70 - 100) HIGH
    Total Cholesterol: 230 mg/dL (< 200)
    HDL: 34 mg/dL (> 40)
    Vitamin D3: Pending ng/mL (30 - 100)
    Platelet Count: *** /cumm (150000 - 450000)
    Serum Zinc: 88 mcg/dL
    """

    res = client.post('/api/reports/analyze', json={
        'text': report_text,
        'title': 'Comprehensive Written Lab Panel'
    })
    assert res.status_code == 200
    payload = res.get_json()
    report = payload['report']
    params = {p['name'].lower(): p for p in report['parameters']}

    # Explicit printed labels must be preserved verbatim regardless of hardcoded defaults
    hb = next(v for k, v in params.items() if 'hemoglobin' in k)
    assert hb['value'] == 12.6
    assert hb['status'] == 'Low'
    assert hb['report_label'] == 'LOW'
    assert hb['label_source'] == 'report_printed'
    assert hb['reference_range'] == '13.5 - 17.5'
    assert hb['needs_verification'] is False

    tsh = next(v for k, v in params.items() if 'tsh' in k)
    assert tsh['value'] == 5.1
    assert tsh['status'] == 'Normal'
    assert tsh['report_label'] == 'NORMAL'
    assert tsh['label_source'] == 'report_printed'
    assert tsh['reference_range'] == 'Not Provided'

    crp = next(v for k, v in params.items() if 'crp' in k)
    assert crp['value'] == 18.0
    assert crp['status'] == 'Abnormal'
    assert crp['report_label'] == 'ABNORMAL'
    assert crp['label_source'] == 'report_printed'
    assert crp['reference_range'] == 'Not Provided'

    fbs = next(v for k, v in params.items() if 'blood sugar' in k or 'glucose' in k)
    assert fbs['status'] == 'High'
    assert fbs['report_label'] == 'HIGH'
    assert fbs['label_source'] == 'report_printed'

    # Unlabelled rows with printed ranges must compare against the printed range (including < / >)
    chol = next(v for k, v in params.items() if 'cholesterol' in k)
    assert chol['value'] == 230.0
    assert chol['status'] == 'High'
    assert chol['reference_range'] == '< 200'
    assert chol['label_source'] == 'reference_range_comparison'

    hdl = next(v for k, v in params.items() if 'hdl' in k)
    assert hdl['value'] == 34.0
    assert hdl['status'] == 'Low'
    assert hdl['reference_range'] == '> 40'
    assert hdl['label_source'] == 'reference_range_comparison'

    # Unreadable & missing reference rows must require manual verification and never invent ranges/Normal
    vit_d = next(v for k, v in params.items() if 'vitamin d' in k)
    assert vit_d['value'] is None
    assert vit_d['status'] == 'Verification Needed'
    assert vit_d['needs_verification'] is True
    assert vit_d['label_source'] == 'unreadable_value'

    platelets = next(v for k, v in params.items() if 'platelet' in k)
    assert platelets['value'] is None
    assert platelets['status'] == 'Verification Needed'
    assert platelets['needs_verification'] is True

    zinc = next(v for k, v in params.items() if 'zinc' in k)
    assert zinc['value'] == 88.0
    assert zinc['status'] == 'Verification Needed'
    assert zinc['reference_range'] == 'Not Provided'
    assert zinc['needs_verification'] is True
    assert zinc['label_source'] == 'missing_reference'

    assert len(report['verification_items']) >= 3
    comp_en = report['comprehensive_explanation'].get('en', report['comprehensive_explanation'])
    assert len(comp_en.get('abnormal_findings', [])) >= 5
    assert 'verification' in comp_en.get('what_happened', '').lower() or '18' in comp_en.get('what_happened', '')


def test_missing_reference_and_unreadable_only_lab_report_does_not_claim_normal(client):
    """When all extracted lab rows lack references or are unreadable, report must request verification."""
    report_text = """
    Serum Copper: 95 mcg/dL
    Serum Magnesium: ??? mg/dL
    """
    res = client.post('/api/reports/analyze', json={
        'text': report_text,
        'title': 'Incomplete Lab Sheet'
    })
    assert res.status_code == 200
    rep = res.get_json()['report']
    assert rep['severity'] == 'Verification Needed'
    assert len(rep['parameters']) == 2
    for p in rep['parameters']:
        assert p['status'] == 'Verification Needed'
        assert p['needs_verification'] is True
        assert p['reference_range'] == 'Not Provided'
    comp_en = rep['comprehensive_explanation'].get('en', rep['comprehensive_explanation'])
    what_txt = comp_en['what_happened'].lower()
    assert 'lacked a readable value' in what_txt or 'verification' in what_txt or 'unreadable' in what_txt


def test_written_lab_ocr_upload_image_and_multipage_pdf(client, monkeypatch):
    """
    Test realistic written laboratory report image OCR (via monkeypatched Tesseract output + PNG upload)
    and multi-page digital PDF upload for HIGH/LOW/NORMAL/ABNORMAL labels and unreadable rows.
    """
    import io
    from PIL import Image, ImageDraw
    from services import ocr_service
    from routes import report_routes

    # 1. Scanned laboratory report image upload with realistic OCR line output
    img = Image.new('RGB', (800, 500), (255, 255, 255))
    ImageDraw.Draw(img).rectangle([(20, 20), (780, 480)], outline=(0, 0, 0), width=2)
    img_buf = io.BytesIO()
    img.save(img_buf, format='PNG')
    img_bytes = img_buf.getvalue()

    simulated_ocr_text = (
        "DR LAL PATHLABS\n"
        "Test Name Result Unit Biological Ref. Interval\n"
        "Hemoglobin 10.4 g/dL (13.0 - 17.0) LOW\n"
        "HbA1c 7.4 % (4.0 - 5.6) HIGH\n"
        "Creatinine 0.9 mg/dL (0.7 - 1.3) NORMAL\n"
        "D-Dimer 680 ng/mL ABNORMAL\n"
        "Serum Iron *** mcg/dL (60 - 170)\n"
    )
    ocr_mock = lambda _path: {
        'text': simulated_ocr_text,
        'ocr_status': 'success_image',
        'extraction_method': 'ocr_tesseract',
        'page_count': 1,
        'pages': [{'page_number': 1, 'method': 'ocr_tesseract', 'text': simulated_ocr_text}],
    }
    monkeypatch.setattr(ocr_service, 'extract_text_from_file_detailed', ocr_mock)
    monkeypatch.setattr(report_routes, 'extract_text_from_file_detailed', ocr_mock)
    monkeypatch.setattr(
        report_routes,
        'interpret_medical_image_evidence',
        lambda _path: {
            'status': 'ok',
            'configured': True,
            'is_medical_image': True,
            'image_category': 'lab_report',
            'anatomical_region': 'general',
            'confidence': 0.94,
        },
    )

    res_img = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(img_bytes), 'lab_scan_report.png', 'image/png')},
        content_type='multipart/form-data',
    )
    assert res_img.status_code == 200
    rep_img = res_img.get_json()['report']
    assert rep_img['modality'] == 'blood_test'
    img_params = {p['name'].lower(): p for p in rep_img['parameters']}
    assert next(v for k, v in img_params.items() if v.get('key') == 'hemoglobin')['status'] == 'Low'
    assert next(v for k, v in img_params.items() if v.get('key') == 'hba1c')['status'] == 'High'
    assert next(v for k, v in img_params.items() if v.get('key') == 'creatinine')['status'] == 'Normal'
    assert next(v for k, v in img_params.items() if 'dimer' in k)['status'] == 'Abnormal'
    iron = next(v for k, v in img_params.items() if 'iron' in k)
    assert iron['status'] == 'Verification Needed'
    assert iron['needs_verification'] is True

    # 2. Multi-page PDF lab report (without monkeypatch — tests real pypdf extraction)
    monkeypatch.undo()
    pdf_bytes = _build_digital_pdf_bytes([
        [
            "ACME DIAGNOSTICS LAB REPORT",
            "Page 1 - Complete Blood Count",
            "Hemoglobin: 11.2 g/dL (13.0 - 17.0) LOW",
            "Platelet Count: 240000 /cumm (150000 - 450000) NORMAL",
        ],
        [
            "Page 2 - Biochemistry",
            "SGPT (ALT): 78 U/L (< 45) HIGH",
            "Uric Acid: 8.4 mg/dL ABNORMAL",
            "Serum Folate: Pending ng/mL (3.0 - 17.0)",
        ],
    ])

    res_pdf = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(pdf_bytes), 'multipage_lab.pdf', 'application/pdf')},
        content_type='multipart/form-data',
    )
    assert res_pdf.status_code == 200
    rep_pdf = res_pdf.get_json()['report']
    assert rep_pdf['file_info']['page_count'] == 2
    pdf_params = {p['name'].lower(): p for p in rep_pdf['parameters']}
    assert next(v for k, v in pdf_params.items() if 'hemoglobin' in k)['status'] == 'Low'
    assert next(v for k, v in pdf_params.items() if 'platelet' in k)['status'] == 'Normal'
    assert next(v for k, v in pdf_params.items() if 'sgpt' in k or 'alt' in k)['status'] == 'High'
    assert next(v for k, v in pdf_params.items() if 'uric' in k)['status'] == 'Abnormal'
    folate = next(v for k, v in pdf_params.items() if 'folate' in k)
    assert folate['status'] == 'Verification Needed'
    assert folate['needs_verification'] is True


def test_lab_accuracy_normal_legend_guard_vitd3_multiline_qualitative_and_counts(client):
    """
    Covers real-world written lab report edge cases:
    - '(Normal: 70 - 110)' reference legend must NOT falsely mark a high glucose as Normal.
    - 'Vitamin D3: 14.2' must extract 14.2 instead of subtype digit 3.
    - Multi-line '(Method: ...)' wrapping between test name and result value still parses.
    - Qualitative test rows (Positive/Trace/Negative), exact counts, all important points,
      and full per-test Normal + Abnormal explanations are preserved.
    """
    report_text = """
    APOLLO DIAGNOSTICS
    Fasting Blood Sugar: 185 mg/dL (Normal: 70 - 110)
    SGPT (ALT): 92 U/L (Normal up to 40)
    Vitamin D3: 14.2 ng/mL (30 - 100)
    Hemoglobin
    (SLS Method)
    14.5 g/dL (13.0 - 17.0) NORMAL
    Creatinine: 0.9 mg/dL (0.7 - 1.3)
    Dengue NS1 Antigen: Positive
    Urine Albumin: Trace
    Malaria Parasite: Negative
    Impression: Hyperglycemia and Vitamin D deficiency noted; repeat fasting glucose advised.
    Clinical Comment: Mild microcytic changes not seen on peripheral smear.
    """
    res = client.post('/api/reports/analyze', json={'text': report_text, 'title': 'Full Written Lab Accuracy Test'})
    assert res.status_code == 200
    rep = res.get_json()['report']
    params = {p['name'].lower(): p for p in rep['parameters']}

    fbs = next(v for k, v in params.items() if 'glucose' in k or 'sugar' in k)
    assert fbs['value'] == 185.0
    assert fbs['status'] == 'High'
    assert fbs['label_source'] == 'reference_range_comparison'

    sgpt = next(v for k, v in params.items() if 'sgpt' in k or 'alt' in k)
    assert sgpt['value'] == 92.0
    assert sgpt['status'] == 'High'

    vitd = next(v for k, v in params.items() if 'vitamin d' in k)
    assert vitd['value'] == 14.2
    assert vitd['status'] == 'Low'

    hb = next(v for k, v in params.items() if v.get('key') == 'hemoglobin')
    assert hb['value'] == 14.5
    assert hb['status'] == 'Normal'

    cr = next(v for k, v in params.items() if v.get('key') == 'creatinine')
    assert cr['status'] == 'Normal'
    assert '0.7 - 1.3' in cr['guidance']['en']

    dengue = next(v for k, v in params.items() if 'dengue' in k)
    assert dengue['status'] == 'Abnormal'
    assert dengue['raw_value'] == 'POSITIVE'

    mal = next(v for k, v in params.items() if 'malaria' in k)
    assert mal['status'] == 'Normal'
    assert mal['raw_value'] == 'NEGATIVE'

    # Exact counts must match extracted rows
    counts = rep['extracted_report_data']['counts']
    assert counts['total'] == len(rep['parameters']) == 8
    assert counts['normal'] == 3
    assert counts['abnormal'] == 5
    assert counts['verification_needed'] == 0

    # Important points & complete per-test explanations must include both normal and abnormal items
    pts = " | ".join(rep['extracted_report_data']['important_points']).lower()
    assert 'hyperglycemia' in pts
    assert 'peripheral smear' in pts
    comp_en = rep['comprehensive_explanation']['en']
    assert len(comp_en['abnormal_findings']) == 5
    assert len(comp_en['normal_findings']) == 3
    assert 'creatinine' in comp_en['what_happened'].lower()
    assert '185' in comp_en['what_happened']


def test_gemini_vision_structured_lab_image_extraction_pipeline(client, monkeypatch):
    """
    When an uploaded lab report photo/image is analyzed via Gemini Vision (`extracted_lab_tests`
    + `report_important_points`), verify structured rows, exact counts, printed labels,
    and per-test explanations flow cleanly end-to-end even when local raw OCR text is noisy.
    """
    import io
    from PIL import Image
    from services import ocr_service
    from routes import report_routes

    im = Image.new('RGB', (400, 600), (255, 255, 255))
    buf = io.BytesIO()
    im.save(buf, format='PNG')

    noisy_ocr = lambda _p: {
        'text': (
            'DR LAL PATHLABS\n'
            'Hemoglobin 9.8 g/dL 13.0 - 17.0 LOW\n'
            'Total WBC Count 14200 /cumm 4000 - 11000 HIGH\n'
            'Creatinine 0.85 mg/dL 0.7 - 1.3 NORMAL\n'
            'TSH 2.4 uIU/mL 0.4 - 4.2 NORMAL\n'
            'Sample Photo'
        ),
        'ocr_status': 'success_image',
        'page_count': 1,
    }
    monkeypatch.setattr(ocr_service, 'extract_text_from_file_detailed', noisy_ocr)
    monkeypatch.setattr(report_routes, 'extract_text_from_file_detailed', noisy_ocr)
    monkeypatch.setattr(
        report_routes,
        'interpret_medical_image_evidence',
        lambda _p: {
            'status': 'ok',
            'configured': True,
            'is_medical_image': True,
            'image_category': 'lab_report',
            'anatomical_region': 'general',
            'confidence': 0.96,
            'image_quality': 'good',
            'extracted_lab_tests': [
                {'test_name': 'Hemoglobin (Hb)', 'value_text': '9.8', 'unit': 'g/dL', 'reference_range': '13.0 - 17.0', 'report_label': 'LOW'},
                {'test_name': 'Total WBC Count', 'value_text': '14200', 'unit': '/cumm', 'reference_range': '4000 - 11000', 'report_label': 'HIGH'},
                {'test_name': 'Serum Creatinine', 'value_text': '0.85', 'unit': 'mg/dL', 'reference_range': '0.7 - 1.3', 'report_label': 'NORMAL'},
                {'test_name': 'TSH', 'value_text': '2.4', 'unit': 'uIU/mL', 'reference_range': '0.4 - 4.2', 'report_label': 'NORMAL'},
            ],
            'report_important_points': [
                'Normocytic normochromic anemia pattern with mild leukocytosis.',
                'Clinical correlation with peripheral smear advised.',
            ],
        },
    )

    res = client.post(
        '/api/reports/upload',
        data={'file': (io.BytesIO(buf.getvalue()), 'dr_lal_photo.png', 'image/png')},
        content_type='multipart/form-data',
    )
    assert res.status_code == 200
    rep = res.get_json()['report']
    assert rep['modality'] == 'blood_test'
    counts = rep['extracted_report_data']['counts']
    assert counts['total'] == 4
    assert counts['normal'] == 2
    assert counts['abnormal'] == 2
    assert counts['verification_needed'] == 0
    assert any('leukocytosis' in pt.lower() for pt in rep['extracted_report_data']['important_points'])
    params = {p['name'].lower(): p for p in rep['parameters']}
    assert next(v for k, v in params.items() if 'hemoglobin' in k)['status'] == 'Low'
    assert next(v for k, v in params.items() if 'leukocyte' in k or 'wbc' in k)['status'] == 'High'
    assert next(v for k, v in params.items() if 'creatinine' in k)['status'] == 'Normal'
    assert next(v for k, v in params.items() if 'tsh' in k)['status'] == 'Normal'








