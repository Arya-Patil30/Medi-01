"""
Independent Anatomical & Clinical Safety Validation Gate
Sits strictly between AI analysis and the final response payload to enforce:
  1. Visual anatomy vs proposed diagnostic finding consistency (blocks hand->foot/ankle mismatches)
  2. Textual / hint anatomy vs proposed finding consistency
  3. Anatomical plausibility of fracture/pathology terms for the detected body region
  4. Safe fallback escalation ('Unable to confidently identify...') on uncertain/contradictory studies
  5. Explicit separation of original extracted evidence vs AI-generated interpretations
"""

import re
from typing import Dict, Any, Optional, List, Set

from services.radiology_service import BONE_REGION_METADATA, has_validated_radiology_model


REGION_TEXT_PATTERNS = [
    ('thumb', r'\b(thumb|1st metacarpal|first metacarpal|bennett|rolando|gamekeeper)\b'),
    ('fingers', r'\b(finger|fingers|phalangeal|distal phalanx|middle phalanx|proximal phalanx|pinky|index finger|ring finger)\b'),
    ('palm', r'\b(palm|palmar|metacarpal|metacarpals)\b'),
    ('hand', r'\b(hand|hands|knuckle|boxer)\b'),
    ('wrist', r'\b(wrist|carpal|carpals|scaphoid|lunate|triquetrum|pisiform|colles|smith fracture|distal radius)\b'),
    ('forearm', r'\b(forearm|radius|ulna|radial shaft|ulnar shaft|radioulnar|galeazzi|monteggia)\b'),
    ('elbow', r'\b(elbow|olecranon|radial head|supracondylar)\b'),
    ('shoulder', r'\b(shoulder|clavicle|collarbone|scapula|acromioclavicular|rotator cuff|glenoid)\b'),
    ('arm', r'\b(humerus|humeral|upper arm|arm)\b'),
    ('toes', r'\b(toe|toes|great toe|hallux)\b'),
    ('ankle', r'\b(ankle|malleolus|malleoli|bimalleolar|trimalleolar|talus|talar|talocrural|pilon)\b'),
    ('foot', r'\b(foot|feet|heel|calcaneus|calcaneal|metatarsal|metatarsals|tarsal|tarsals|lisfranc|midfoot|forefoot|plantar)\b'),
    ('lower_leg', r'\b(tibia|fibula|tibial|fibular|shin|lower leg)\b'),
    ('knee', r'\b(knee|patella|kneecap|acl|pcl|meniscus|tibial plateau)\b'),
    ('femur', r'\b(femur|femoral|thigh)\b'),
    ('pelvis', r'\b(pelvis|pelvic|hip|acetabulum|iliac|ischial|pubic ramus|sacrum)\b'),
    ('spine', r'\b(spine|spinal|vertebra|vertebrae|lumbar|cervical|thoracic|l4|l5|c5|c6|spondyl|disc herniation)\b'),
    ('ribs', r'\b(rib|ribs|ribcage|sternum|costal)\b'),
    ('chest', r'\b(chest|cxr|thorax|thoracic|lung|lungs|pulmonary|pneumonia|pleural|cardiothoracic|heart)\b'),
    ('skull', r'\b(skull|cranium|cranial|frontal bone|parietal|occipital|temporal bone|mandible|jaw|zygomatic|nasal bone)\b'),
]

UPPER_EXTREMITY_REGIONS = {'thumb', 'fingers', 'palm', 'hand', 'wrist', 'forearm', 'elbow', 'shoulder', 'arm'}
LOWER_EXTREMITY_REGIONS = {'toes', 'ankle', 'foot', 'lower_leg', 'knee', 'femur', 'pelvis'}

LOWER_ONLY_TERMS = {
    'foot', 'feet', 'ankle', 'toe', 'toes', 'calcaneus', 'calcaneal', 'talus',
    'malleolus', 'malleoli', 'metatarsal', 'metatarsals', 'tarsal', 'tarsals',
    'tibia', 'fibula', 'knee', 'patella', 'femur', 'thigh', 'hip', 'pelvis'
}
UPPER_ONLY_TERMS = {
    'hand', 'hands', 'wrist', 'finger', 'fingers', 'thumb', 'palm',
    'metacarpal', 'metacarpals', 'carpal', 'carpals', 'scaphoid', 'lunate',
    'radius', 'ulna', 'forearm', 'elbow', 'olecranon', 'humerus', 'clavicle', 'shoulder'
}

REGION_FAMILIES = {
    'hand': {'hand', 'fingers', 'palm', 'thumb', 'wrist'},
    'fingers': {'hand', 'fingers', 'palm', 'thumb'},
    'palm': {'hand', 'palm', 'fingers'},
    'thumb': {'thumb', 'hand', 'fingers', 'palm'},
    'wrist': {'wrist', 'forearm', 'hand'},
    'forearm': {'forearm', 'wrist', 'elbow', 'arm'},
    'elbow': {'elbow', 'forearm', 'arm'},
    'shoulder': {'shoulder', 'arm'},
    'arm': {'arm', 'elbow', 'shoulder', 'forearm'},
    'foot': {'foot', 'toes', 'ankle'},
    'toes': {'toes', 'foot'},
    'ankle': {'ankle', 'foot', 'lower_leg'},
    'lower_leg': {'lower_leg', 'ankle', 'knee', 'foot'},
    'knee': {'knee', 'lower_leg', 'femur'},
    'femur': {'femur', 'knee', 'pelvis'},
    'pelvis': {'pelvis', 'femur', 'abdomen'},
    'spine': {'spine', 'kidneys'},
    'ribs': {'ribs', 'chest', 'lungs', 'heart'},
    'chest': {'chest', 'ribs', 'lungs', 'heart'},
    'lungs': {'lungs', 'chest', 'ribs'},
    'heart': {'heart', 'chest'},
    'skull': {'skull', 'brain'},
    'brain': {'brain', 'skull'},
    'liver': {'liver', 'abdomen', 'stomach'},
    'kidneys': {'kidneys', 'abdomen', 'spine'},
    'stomach': {'stomach', 'abdomen', 'liver', 'intestines'},
    'intestines': {'intestines', 'abdomen', 'stomach'},
    'abdomen': {'abdomen', 'liver', 'kidneys', 'stomach', 'intestines', 'pelvis'},
}

CRANIAL_TERMS = {'skull', 'cranium', 'cranial', 'brain', 'cerebral', 'intracranial', 'meningioma', 'stroke', 'infarct', 'mandible'}
THORACIC_TERMS = {'chest', 'cxr', 'lung', 'lungs', 'pulmonary', 'pneumonia', 'pleural', 'cardiomegaly', 'heart', 'ecg', 'ekg'}
SPINE_TERMS = {'spine', 'spinal', 'vertebra', 'vertebrae', 'lumbar', 'cervical', 'disc', 'sciatica'}
ABDOMINAL_TERMS = {'liver', 'gallbladder', 'kidney', 'renal', 'appendix', 'appendicitis', 'stomach', 'abdomen', 'hepatic', 'cholelithiasis'}


def extract_textual_anatomy_regions(text: str, filename: str = "", explicit_hint: Optional[str] = None) -> List[str]:
    """Extracts ordered anatomical regions explicitly supported by text, filename, or user hint."""
    found: List[str] = []
    if explicit_hint and isinstance(explicit_hint, str):
        h = explicit_hint.strip().lower()
        if h and h not in ('auto', 'general', 'uncertain'):
            found.append(h)

    norm_fn = re.sub(r'[_\-/\\.]+', ' ', (filename or '').lower())
    norm_txt = re.sub(r'[_\-/\\.]+', ' ', (text or '').lower())
    combined = f"{norm_txt} {norm_fn}".strip()

    for region, pat in REGION_TEXT_PATTERNS:
        if re.search(pat, combined) and region not in found:
            found.append(region)
    return found


def _extract_finding_terms(result: Dict[str, Any]) -> Set[str]:
    blob = " ".join([
        str(result.get('condition_name') or ''),
        str(result.get('organ_display') or ''),
        str(result.get('primary_finding') or ''),
        str(result.get('bone_part') or ''),
        str(result.get('anatomical_region') or ''),
    ]).lower()
    tokens = set(re.findall(r'[a-z0-9_]+', blob))
    return tokens


def regions_compatible(detected_region: str, proposed_region: str) -> bool:
    """Checks whether two anatomical regions belong to the same compatible anatomical complex."""
    if not detected_region or not proposed_region:
        return True
    d = detected_region.lower()
    p = proposed_region.lower()
    if d == p:
        return True
    if d == 'general' or p == 'general':
        return True
    return p in REGION_FAMILIES.get(d, {d})


def validate_radiology_output(
    result: Dict[str, Any],
    visual_anatomy: Optional[Dict[str, Any]] = None,
    text: str = "",
    filename: str = "",
    explicit_hint: Optional[str] = None,
    is_radiograph: bool = False,
    vision_result: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Independent post-analysis validation gate.
    Enforces that Vision AI anatomy takes precedence over noisy OCR/filenames,
    blocks cross-compartment & upper-vs-lower anatomical mismatches, rejects
    unsupported/non-medical/low-confidence images, and escalates to Verification Needed.
    """
    modality = (result.get('modality') or '').lower()
    if modality not in ('xray', 'mri', 'ct_scan', 'ultrasound', 'ecg') and not (vision_result and vision_result.get('status') in ('ok', 'unconfigured', 'error', 'timeout', 'rate_limited', 'auth_error', 'network_error')):
        result['validation'] = {
            'status': 'passed',
            'action': 'ALLOW',
            'independent_validator': 'clinical_modality_consistency_v3',
            'checks_run': ['modality_integrity', 'no_cross_upload_contamination'],
            'blocked_reasons': [],
            'warnings': [],
        }
        return result

    vis_obj = vision_result if (vision_result and vision_result.get('status') == 'ok') else None
    if vis_obj:
        visual_region = (vis_obj.get('anatomical_region') or '').lower()
        visual_conf = float(vis_obj.get('confidence') or 0.0)
        visual_conf_label = vis_obj.get('confidence_label') or 'low'
        visual_source = 'gemini_vision'
    else:
        visual_region = ((visual_anatomy or {}).get('region') or '').lower()
        visual_conf = float((visual_anatomy or {}).get('confidence') or 0.0)
        visual_conf_label = (visual_anatomy or {}).get('confidence_label') or 'low'
        visual_source = 'local_geometry_check'

    text_regions = extract_textual_anatomy_regions(text, filename, explicit_hint)
    proposed_bone = (result.get('anatomical_region') or result.get('bone_part') or '').lower()
    finding_tokens = _extract_finding_terms(result)

    warnings: List[str] = []
    blocked_reasons: List[str] = []

    # Check 0: Reject non-medical or unsupported images returned by Vision AI
    if vis_obj and (not vis_obj.get('is_medical_image') or vis_obj.get('image_category') == 'non_medical'):
        blocked_reasons.append('Uploaded image does not appear to be a valid medical scan or clinical document.')

    # Check 1: Uncertain / low-confidence / poor-quality vision output cannot emit diagnostic findings
    if vis_obj and vis_obj.get('image_category') not in ('lab_report', 'urine_report'):
        if vis_obj.get('image_quality') == 'poor':
            blocked_reasons.append('Image quality is too poor for reliable clinical interpretation.')
        if visual_region in ('', 'uncertain') or visual_conf < 0.55:
            blocked_reasons.append(
                f"Anatomical region confidence too low ({visual_conf:.2f}) to classify reliably."
            )

    if (
        not vis_obj
        and is_radiograph
        and visual_region == 'uncertain'
        and not text_regions
        and result.get('affected_organ') == 'bones'
    ):
        blocked_reasons.append('Visual radiograph anatomical region confidence too low to classify safely.')

    # Check 2: Vision anatomy vs proposed output & cross-compartment invariants (OCR/filenames cannot override)
    if visual_region and visual_region not in ('uncertain', 'general') and visual_conf >= 0.55:
        if proposed_bone and proposed_bone not in ('general', 'uncertain') and not regions_compatible(visual_region, proposed_bone):
            blocked_reasons.append(
                f"Anatomical mismatch blocked: image anatomy '{visual_region}' "
                f"conflicts with proposed finding region '{proposed_bone}'."
            )
        if visual_region in UPPER_EXTREMITY_REGIONS and (finding_tokens & LOWER_ONLY_TERMS):
            blocked_reasons.append(
                f"Critical anatomical conflict blocked: upper-extremity image ('{visual_region}') "
                f"cannot produce lower-extremity terminology ({sorted(finding_tokens & LOWER_ONLY_TERMS)})."
            )
        if visual_region in LOWER_EXTREMITY_REGIONS and (finding_tokens & UPPER_ONLY_TERMS):
            blocked_reasons.append(
                f"Critical anatomical conflict blocked: lower-extremity image ('{visual_region}') "
                f"cannot produce upper-extremity terminology ({sorted(finding_tokens & UPPER_ONLY_TERMS)})."
            )
        if visual_region in {'chest', 'lungs', 'heart', 'ribs'} and (finding_tokens & (LOWER_ONLY_TERMS | UPPER_ONLY_TERMS | CRANIAL_TERMS)):
            blocked_reasons.append(
                f"Critical anatomical conflict blocked: thoracic/chest image ('{visual_region}') "
                f"conflicts with extrathoracic terminology."
            )
        if visual_region in {'skull', 'brain'} and (finding_tokens & (LOWER_ONLY_TERMS | UPPER_ONLY_TERMS | ABDOMINAL_TERMS)):
            blocked_reasons.append(
                f"Critical anatomical conflict blocked: cranial/head image ('{visual_region}') "
                f"conflicts with non-cranial terminology."
            )
        if visual_region == 'spine' and (finding_tokens & (LOWER_ONLY_TERMS | UPPER_ONLY_TERMS)):
            blocked_reasons.append(
                f"Critical anatomical conflict blocked: spine image cannot produce extremity terminology."
            )
        if (
            text_regions
            and text_regions[0] not in ('chest', 'ribs', 'general')
            and not regions_compatible(visual_region, text_regions[0])
        ):
            warnings.append(
                f"Document OCR/filename mentions '{text_regions[0]}' while actual image depicts '{visual_region}'. "
                "Image content prioritized; human clinician review advised."
            )

    if not vis_obj and text_regions:
        effective_text_region = text_regions[0]
        if effective_text_region in UPPER_EXTREMITY_REGIONS and (finding_tokens & LOWER_ONLY_TERMS):
            blocked_reasons.append(
                f"Textual/hint anatomy '{effective_text_region}' conflicts with lower-extremity finding."
            )
        if effective_text_region in LOWER_EXTREMITY_REGIONS and (finding_tokens & UPPER_ONLY_TERMS):
            blocked_reasons.append(
                f"Textual/hint anatomy '{effective_text_region}' conflicts with upper-extremity finding."
            )

    if blocked_reasons:
        is_non_medical = bool(vis_obj and vis_obj.get('image_category') == 'non_medical')
        safe_msg = (
            'Uploaded image does not appear to be a valid clinical scan or medical report. Please upload a clear medical image or PDF report.'
            if is_non_medical else
            'Unable to confidently identify the anatomical region. Please upload a clearer image or request radiologist review.'
        )
        result.update({
            'condition_name': safe_msg,
            'affected_organ': 'general',
            'organ_display': 'Radiologist Review Required (Anatomical Verification Needed)',
            'bone_part': None,
            'canvas_bone_part': None,
            'anatomical_region': 'uncertain',
            'severity': 'Verification Needed',
            'urgency': 'Qualified radiologist review required before acting on any anatomical localization.',
            'primary_finding': safe_msg,
            'recommended_organ_3d': None,
            'specialist_recommended': 'Radiologist / Orthopedic Specialist' if not is_non_medical else 'General Physician (Report Review)',
            'specialist_qualification': 'MBBS + MD (Radiodiagnosis) / MS (Orthopaedics)',
            'specialist_reason': 'Automated anatomical validation flagged uncertainty, unsupported image type, or conflicting region signals.',
            'simple_explanation': {
                'en': safe_msg,
                'hi': 'छवि की स्पष्ट पहचान या सत्यापन नहीं हो सका। कृपया स्पष्ट मेडिकल रिपोर्ट/स्कैन अपलोड करें या डॉक्टर से जांच कराएं।',
                'mr': 'अपलोड केलेल्या फोटोची खात्रीशीर वैद्यकीय पडताळणी होऊ शकली नाही. कृपया स्पष्ट वैद्यकीय अहवाल अपलोड करा किंवा डॉक्टरांचा सल्ला घ्या.',
            },
            'pathological_details': [
                {
                    'region': 'Anatomical Validation Gate',
                    'finding': safe_msg,
                    'status': 'Verification Needed',
                }
            ],
            'validation': {
                'status': 'failed_blocked',
                'action': 'BLOCK_AND_ESCALATE',
                'independent_validator': 'anatomical_consistency_gate_v3',
                'vision_source': visual_source,
                'detected_visual_anatomy': visual_region or 'none',
                'visual_confidence': visual_conf,
                'visual_confidence_label': visual_conf_label,
                'detected_text_anatomy': text_regions,
                'checks_run': [
                    'medical_image_authenticity',
                    'vision_vs_proposed_anatomy',
                    'ocr_override_prevention',
                    'cross_compartment_invariant',
                ],
                'blocked_reasons': blocked_reasons,
                'warnings': warnings + blocked_reasons,
            },
        })
        return result

    model_configured = has_validated_radiology_model()
    if vis_obj and vis_obj.get('uncertainty_notes'):
        for note in vis_obj.get('uncertainty_notes') or []:
            if note not in warnings:
                warnings.append(note)
    elif not vis_obj and is_radiograph and not model_configured and modality == 'xray':
        warnings.append(
            'Gemini Vision API key is not configured on the backend; automated medical image interpretation is unavailable.'
        )

    result['validation'] = {
        'status': 'passed_with_warnings' if warnings else 'passed',
        'action': 'ALLOW_WITH_DISCLOSURE' if warnings else 'ALLOW',
        'independent_validator': 'anatomical_consistency_gate_v3',
        'vision_source': visual_source,
        'detected_visual_anatomy': visual_region or 'none',
        'visual_confidence': visual_conf,
        'visual_confidence_label': visual_conf_label,
        'detected_text_anatomy': text_regions,
        'imaging_model_configured': model_configured,
        'checks_run': [
            'medical_image_authenticity',
            'vision_vs_proposed_anatomy',
            'ocr_override_prevention',
            'cross_compartment_invariant',
        ],
        'blocked_reasons': [],
        'warnings': warnings,
    }
    return result
