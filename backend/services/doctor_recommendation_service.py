"""
Severity-Aware Doctor Recommendation Engine
Matches verified physicians and specialists to a medical report based on:
  1. Disease Severity Tier (Normal -> Mild -> Moderate -> Severe -> Critical)
  2. Primary Affected Organ & Clinical Condition
  3. Hospital Capability (ICU / Trauma / Specialty Hospital vs Primary Care Clinic)
  4. Regional Proximity (Sangli, Tasgaon, Budhgaon) & Rating
"""

from typing import Dict, Any, List, Optional


ORGAN_SPEC_MAP = {
    'bones': ['Orthopedic Surgeon', 'General Physician'],
    'heart': ['Cardiologist', 'General Physician'],
    'lungs': ['Pulmonologist', 'General Physician'],
    'brain': ['Neurologist', 'General Physician'],
    'liver': ['Gastroenterologist', 'General Surgeon', 'General Physician'],
    'intestines': ['General Surgeon', 'Gastroenterologist', 'General Physician'],
    'stomach': ['Gastroenterologist', 'General Surgeon', 'General Physician'],
    'kidneys': ['Nephrologist', 'General Physician'],
    'pancreas': ['Diabetologist', 'General Physician'],
}

SPECIALIST_KEYWORD_ALIASES = {
    'Cardiologist': ['cardiologist', 'cardiology', 'heart', 'electrophysiologist', 'interventional cardiologist'],
    'Orthopedic Surgeon': ['orthopedic', 'orthopaedic', 'ortho', 'bone', 'spine', 'craniofacial'],
    'Pulmonologist': ['pulmonologist', 'chest', 'respiratory', 'pulmonary'],
    'Neurologist': ['neurologist', 'neurosurgeon', 'neurology', 'neuro-trauma', 'stroke', 'cranium', 'skull'],
    'Gastroenterologist': ['gastroenterologist', 'hepatologist', 'gastro', 'liver', 'digestive'],
    'Nephrologist': ['nephrologist', 'urologist', 'renal', 'kidney'],
    'Diabetologist': ['diabetologist', 'endocrinologist', 'diabetes', 'endocrine'],
    'General Surgeon': ['general surgeon', 'laparoscopic surgeon', 'laparoscop'],
    'Radiologist': ['radiologist', 'radiodiagnosis', 'imaging'],
    'General Physician': ['general physician', 'family physician', 'family medicine', 'general medicine', 'preventive', 'medical officer'],
}

SEVERITY_PROFILES = {
    'critical': {
        'tier': 'critical',
        'care_level': 'Immediate Emergency & ICU Care',
        'consultation_window': 'IMMEDIATE — Call 108 or Reach Emergency / ICU Now',
        'action_summary': (
            'Critical clinical findings detected. Do not wait for a scheduled outpatient slot — '
            'proceed immediately to an ICU / Trauma / Cath-Lab equipped hospital or dial 108.'
        ),
        'badge_label': 'Emergency / ICU Priority',
        'care_setting': 'Emergency Hospital / ICU / Trauma Center',
        'requires_emergency': True,
    },
    'severe': {
        'tier': 'severe',
        'care_level': 'Urgent Senior Specialist Care',
        'consultation_window': 'Priority Consultation Within 24–48 Hours',
        'action_summary': (
            'Significant clinical abnormality detected. Book a priority visit with a senior organ specialist '
            'affiliated with a multispeciality hospital within 24–48 hours.'
        ),
        'badge_label': 'Urgent Specialist (24–48h)',
        'care_setting': 'Multispeciality Hospital Specialist OPD',
        'requires_emergency': False,
    },
    'moderate': {
        'tier': 'moderate',
        'care_level': 'Scheduled Specialist Evaluation',
        'consultation_window': 'Book Specialist OPD Within 3–7 Days',
        'action_summary': (
            'Moderate clinical deviation identified. Schedule a dedicated outpatient consultation with the matched '
            'specialist for targeted diagnosis, confirmatory tests, and treatment.'
        ),
        'badge_label': 'Recommended Specialist',
        'care_setting': 'Specialist Clinic / Hospital OPD',
        'requires_emergency': False,
    },
    'mild': {
        'tier': 'mild',
        'care_level': 'Primary Care & Lifestyle Management',
        'consultation_window': 'Routine OPD Within 1–2 Weeks',
        'action_summary': (
            'Mild variance detected. Start with a nearby General Physician or Family Doctor for dietary, '
            'lifestyle, and preventive monitoring (with optional specialist follow-up).'
        ),
        'badge_label': 'Primary Care Match',
        'care_setting': 'Primary Health Clinic / Family Physician OPD',
        'requires_emergency': False,
    },
    'normal': {
        'tier': 'normal',
        'care_level': 'Preventive Wellness & Routine Check-up',
        'consultation_window': 'Routine Annual Health Review',
        'action_summary': (
            'All evaluated parameters are within healthy reference limits. A routine wellness check-up '
            'with a General Physician is sufficient for ongoing preventive care.'
        ),
        'badge_label': 'Preventive Wellness Check',
        'care_setting': 'Primary Care / Preventive Clinic',
        'requires_emergency': False,
    },
    'verification': {
        'tier': 'verification',
        'care_level': 'Biomarker Verification & Primary Review',
        'consultation_window': 'Confirm Values or Consult General Physician',
        'action_summary': (
            'Confirm numeric lab values in Quick Entry or share this uploaded report directly with '
            'a General Physician for clinical verification.'
        ),
        'badge_label': 'Primary Report Review',
        'care_setting': 'Primary Care Clinic / Physician Review',
        'requires_emergency': False,
    },
}


def normalize_severity_key(severity: Optional[str]) -> str:
    s = (severity or 'Moderate').strip().lower()
    if 'critical' in s:
        return 'critical'
    if 'severe' in s:
        return 'severe'
    if 'moderate' in s:
        return 'moderate'
    if 'mild' in s:
        return 'mild'
    if 'verification' in s:
        return 'verification'
    if 'normal' in s:
        return 'normal'
    return 'moderate'


def extract_canonical_specializations(spec_query: str) -> List[str]:
    """Maps free-form specialist strings (e.g. 'Orthopedic Spine Surgeon or Neurosurgeon') to DB specializations."""
    if not spec_query:
        return []
    q = spec_query.lower()
    matched = []
    for canonical, keywords in SPECIALIST_KEYWORD_ALIASES.items():
        if any(kw in q for kw in keywords):
            matched.append(canonical)
    # Only fall back to bare 'surgeon'/'surgery' -> General Surgeon when no specific surgical specialty matched
    if ('surgeon' in q or 'surgery' in q) and not any(
        s in matched for s in ('Orthopedic Surgeon', 'Neurologist', 'Cardiologist', 'Gastroenterologist', 'General Surgeon')
    ):
        matched.append('General Surgeon')
    return matched


def _is_hospital_icu_capable(doc_dict: Dict[str, Any]) -> bool:
    text = f"{doc_dict.get('hospital_affiliation', '')} {doc_dict.get('bio', '')}".lower()
    if 'primary health center' in text or 'phc' in text:
        return False
    return any(k in text for k in [
        'hospital', 'icu', 'trauma', 'multispeciality', 'super speciality',
        'stroke center', 'heart care', 'civil', 'emergency care'
    ])


def _is_senior_specialist(doc_dict: Dict[str, Any]) -> bool:
    qual = (doc_dict.get('qualification') or '').lower()
    exp = doc_dict.get('experience_years') or 0
    return exp >= 13 or any(deg in qual for deg in ['dm ', 'dm(', 'mch', 'ms ', 'ms(', 'fccp', 'fellowship'])


def resolve_severity_specialist_text(
    affected_organ: str,
    severity: str,
    default_specialist: str,
    default_qualification: str,
    default_reason: str
) -> Dict[str, str]:
    """
    Tunes the recommended specialist title, qualification, and reason string
    according to disease severity as well as the affected organ.
    """
    sev_key = normalize_severity_key(severity)
    profile = SEVERITY_PROFILES[sev_key]
    organ_specs = ORGAN_SPEC_MAP.get((affected_organ or 'general').lower(), ['General Physician'])
    primary_organ_spec = organ_specs[0]

    if sev_key == 'normal':
        return {
            'specialist_recommended': 'General Physician (Preventive Check-up)',
            'specialist_qualification': 'MBBS / MD (General Medicine / Family Medicine)',
            'specialist_reason': (
                'All evaluated findings are within normal physiological reference ranges. '
                'Continue routine annual wellness visits with a General Physician.'
            ),
            'care_level': profile['care_level'],
            'consultation_window': profile['consultation_window'],
            'severity_tier': sev_key,
        }

    if sev_key == 'mild':
        return {
            'specialist_recommended': f'General Physician / Family Doctor (or {primary_organ_spec})',
            'specialist_qualification': 'MBBS / MD (General Medicine) — Primary Care First',
            'specialist_reason': (
                f'Mild variance detected. Begin with a nearby General Physician for diet/lifestyle adjustment '
                f'and repeat monitoring; consult a {primary_organ_spec} if levels persist.'
            ),
            'care_level': profile['care_level'],
            'consultation_window': profile['consultation_window'],
            'severity_tier': sev_key,
        }

    if sev_key == 'verification':
        is_imaging_or_specific = (affected_organ or 'general').lower() != 'general' or 'radiologist' in (default_specialist or '').lower()
        return {
            'specialist_recommended': default_specialist if (is_imaging_or_specific and default_specialist) else 'General Physician (Report Review)',
            'specialist_qualification': default_qualification if is_imaging_or_specific else 'MBBS / MD (General Medicine)',
            'specialist_reason': (
                default_reason if (is_imaging_or_specific and default_reason) else (
                    'Have a General Physician review the physical report or enter numeric values manually '
                    'for severity-stratified specialist matching.'
                )
            ),
            'care_level': profile['care_level'],
            'consultation_window': profile['consultation_window'],
            'severity_tier': sev_key,
        }

    if sev_key == 'critical':
        return {
            'specialist_recommended': f'Emergency / ICU Specialist — {default_specialist}',
            'specialist_qualification': default_qualification,
            'specialist_reason': f'CRITICAL EMERGENCY: Immediate emergency hospital triage and {default_reason.lower()}',
            'care_level': profile['care_level'],
            'consultation_window': profile['consultation_window'],
            'severity_tier': sev_key,
        }

    if sev_key == 'severe':
        return {
            'specialist_recommended': f'Senior {default_specialist} (Urgent 24–48h)',
            'specialist_qualification': default_qualification,
            'specialist_reason': f'URGENT (24–48 hrs): {default_reason}',
            'care_level': profile['care_level'],
            'consultation_window': profile['consultation_window'],
            'severity_tier': sev_key,
        }

    # Moderate (default specialist evaluation)
    return {
        'specialist_recommended': default_specialist,
        'specialist_qualification': default_qualification,
        'specialist_reason': default_reason,
        'care_level': profile['care_level'],
        'consultation_window': profile['consultation_window'],
        'severity_tier': sev_key,
    }


def get_severity_based_doctor_recommendations(
    severity: str = 'Moderate',
    affected_organ: str = '',
    specialization: str = '',
    condition: str = '',
    location: str = '',
    limit: Optional[int] = None
) -> Dict[str, Any]:
    """
    Queries verified doctors from SQLite and ranks/filters them according to
    clinical severity tier, affected organ, specialization match, hospital capability,
    and regional proximity.
    """
    sev_key = normalize_severity_key(severity)
    profile = SEVERITY_PROFILES[sev_key]
    organ_key = (affected_organ or '').strip().lower()
    loc_pref = (location or '').strip().lower()

    # Build ordered target specializations
    organ_specs = ORGAN_SPEC_MAP.get(organ_key, ['General Physician'])
    parsed_specs = extract_canonical_specializations(specialization)

    if sev_key in ('normal', 'verification'):
        # Normal / verification reports route primarily to General Physicians
        target_specs = ['General Physician']
        if organ_specs[0] != 'General Physician' and sev_key == 'verification':
            target_specs.append(organ_specs[0])
    elif sev_key == 'mild':
        # Mild severity prioritizes primary care General Physicians first, plus the organ specialist
        target_specs = ['General Physician']
        for s in (parsed_specs + organ_specs):
            if s not in target_specs:
                target_specs.append(s)
    else:
        # Moderate, Severe, Critical prioritize the specific organ super-specialist first
        target_specs = []
        for s in (parsed_specs + organ_specs):
            if s not in target_specs:
                target_specs.append(s)
        if 'General Physician' not in target_specs:
            target_specs.append('General Physician')

    primary_organ_spec = organ_specs[0]

    # Safely fetch from DB (handles script calls outside Flask app context gracefully)
    all_doctors = []
    try:
        from flask import has_app_context
        if has_app_context():
            from models import Doctor
            all_doctors = Doctor.query.all()
    except Exception:
        all_doctors = []

    recommended = []
    for doc in all_doctors:
        doc_dict = doc.to_dict()
        doc_spec = doc_dict.get('specialization', '')
        doc_loc = doc_dict.get('location', '').lower()

        is_in_targets = any(ts.lower() == doc_spec.lower() for ts in target_specs)
        if not is_in_targets:
            continue

        matches_loc = bool(loc_pref and (loc_pref in doc_loc or doc_loc in loc_pref))
        is_hospital = _is_hospital_icu_capable(doc_dict)
        is_senior = _is_senior_specialist(doc_dict)
        is_gp = doc_spec.lower() == 'general physician'
        is_organ_spec = (doc_spec.lower() == primary_organ_spec.lower()) or (
            parsed_specs and doc_spec.lower() in [p.lower() for p in parsed_specs if p != 'General Physician']
        )

        # Severity-specific scoring & tailored explanation
        if sev_key == 'critical':
            if is_organ_spec and is_hospital:
                priority = 1
                badge = 'Emergency / ICU Specialist'
                reason = (
                    f'Critical emergency match ({condition or organ_key.capitalize()}). '
                    f'Hospital/ICU-affiliated {doc_spec} equipped for immediate acute care.'
                )
            elif is_organ_spec:
                priority = 2
                badge = 'Urgent Organ Specialist'
                reason = f'Specialist {doc_spec} for urgent evaluation of critical {condition or organ_key} findings.'
            elif is_gp and is_hospital:
                priority = 3
                badge = 'Emergency Hospital Triage'
                reason = f'Emergency hospital physician at {doc_dict.get("hospital_affiliation")} for immediate stabilization.'
            else:
                continue  # Skip routine clinics during Critical emergencies

        elif sev_key == 'severe':
            if is_organ_spec and (is_senior or is_hospital):
                priority = 1
                badge = 'Priority Senior Specialist (24–48h)'
                reason = (
                    f'Severe findings require prompt 24–48h review. Senior {doc_spec} '
                    f'({doc_dict.get("experience_years", 10)}+ yrs exp.) for urgent {condition or organ_key} management.'
                )
            elif is_organ_spec:
                priority = 2
                badge = 'Urgent Organ Specialist'
                reason = f'Qualified {doc_spec} recommended within 24–48 hours for {condition or organ_key} care.'
            elif is_gp and is_hospital:
                priority = 3
                badge = 'Hospital Physician Triage'
                reason = f'Hospital MD Physician ({doc_dict.get("location")}) for rapid initial triage & specialist referral.'
            else:
                priority = 4
                badge = 'Initial Physician Support'
                reason = f'Available physician in {doc_dict.get("location")} for urgent baseline assessment.'

        elif sev_key == 'moderate':
            if is_organ_spec:
                priority = 1
                badge = 'Direct Specialist Match'
                reason = (
                    f'Recommended {doc_spec} for moderate {condition or organ_key} findings; '
                    f'schedule OPD review within 3–7 days.'
                )
            else:
                priority = 3
                badge = 'General Physician Follow-up'
                reason = f'Experienced {doc_spec} in {doc_dict.get("location")} for baseline review and treatment guidance.'

        elif sev_key == 'mild':
            if is_gp:
                priority = 1
                badge = 'Primary Care Match (Mild)'
                reason = (
                    f'Best first-line fit for mild findings ({condition or organ_key}). '
                    f'Accessible OPD in {doc_dict.get("location")} for lifestyle & follow-up care.'
                )
            elif is_organ_spec:
                priority = 2
                badge = f'Optional {doc_spec}'
                reason = f'Consult if mild {condition or organ_key} markers persist after primary care lifestyle adjustments.'
            else:
                priority = 3
                badge = 'Supporting Physician'
                reason = f'Available specialist in {doc_dict.get("location")}.'

        elif sev_key == 'normal':
            if is_gp:
                priority = 1
                badge = 'Preventive Wellness Match'
                reason = (
                    f'Report looks healthy. Routine annual wellness review in {doc_dict.get("location")} '
                    f'with {doc_spec} is ideal.'
                )
            else:
                continue

        else:  # verification
            if is_gp:
                priority = 1
                badge = 'Primary Report Review'
                reason = f'Consult {doc_spec} in {doc_dict.get("location")} to verify uploaded report results.'
            else:
                priority = 2
                badge = f'{doc_spec} Review'
                reason = f'Specialist {doc_spec} available for detailed report review.'

        if matches_loc:
            priority -= 0.5

        doc_dict['match_badge'] = badge
        doc_dict['match_reason'] = reason
        doc_dict['priority_score'] = priority
        doc_dict['severity_tier'] = sev_key
        recommended.append(doc_dict)

    # Sort: highest priority (lowest score), then fee lower for mild/normal or senior exp for severe/critical, then rating
    if sev_key in ('normal', 'mild'):
        recommended.sort(key=lambda x: (x['priority_score'], -x.get('rating', 0), x.get('consultation_fee', 9999)))
    else:
        recommended.sort(key=lambda x: (x['priority_score'], -x.get('rating', 0), -x.get('experience_years', 0)))

    if limit and limit > 0:
        recommended = recommended[:limit]

    emergency_notice = None
    if sev_key == 'critical':
        emergency_notice = {
            'level': 'Critical Alert',
            'message': (
                'This finding requires immediate emergency hospital evaluation! Do not wait for a scheduled OPD appointment. '
                'Call 108 for an ambulance or reach the nearest Emergency/ICU Centre in Sangli immediately.'
            ),
            'helpline': '108 / 112',
            'emergency_hospital': 'Civil Hospital Sangli / Bharati Hospital Trauma Center',
        }

    return {
        'count': len(recommended),
        'target_specializations': target_specs,
        'affected_organ': organ_key or 'general',
        'severity': severity or 'Moderate',
        'severity_triage': profile,
        'preferred_location': location or 'All Sangli District',
        'emergency_notice': emergency_notice,
        'doctors': recommended,
    }
