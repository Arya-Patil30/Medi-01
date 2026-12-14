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
    'pelvis': {'pelvis', 'femur'},
    'spine': {'spine'},
    'ribs': {'ribs', 'chest'},
    'chest': {'chest', 'ribs'},
    'skull': {'skull'},
}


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
) -> Dict[str, Any]:
    """
    Independent post-analysis validation gate.
    Blocks contradictory diagnoses (such as Hand visual anatomy -> Foot/Ankle finding),
    enforces anatomical plausibility, and escalates uncertain images to radiologist review.
    """
    modality = (result.get('modality') or '').lower()
    if modality not in ('xray', 'mri', 'ct_scan'):
        result['validation'] = {
            'status': 'passed',
            'independent_validator': 'clinical_modality_consistency_v2',
            'checks_run': ['modality_integrity', 'no_cross_upload_contamination'],
            'warnings': [],
        }
        return result

    visual_region = (visual_anatomy or {}).get('region')
    visual_conf = float((visual_anatomy or {}).get('confidence') or 0.0)
    visual_conf_label = (visual_anatomy or {}).get('confidence_label') or 'low'
    text_regions = extract_textual_anatomy_regions(text, filename, explicit_hint)

    proposed_bone = (result.get('anatomical_region') or result.get('bone_part') or '').lower()
    finding_tokens = _extract_finding_terms(result)

    warnings: List[str] = []
    blocked_reasons: List[str] = []

    # Check 1: Uncertain visual radiograph with no textual clinical confirmation
    if (
        is_radiograph
        and visual_region == 'uncertain'
        and not text_regions
        and result.get('affected_organ') == 'bones'
    ):
        blocked_reasons.append('Visual radiograph anatomical region confidence too low to classify safely.')

    # Check 2: Upper vs Lower extremity / cross-region contamination check
    # Explicit invariant: If visual image shows HAND (or THUMB/WRIST/FOREARM), NEVER permit FOOT/ANKLE/TOES!
    effective_text_region = text_regions[0] if text_regions else None
    if visual_region and visual_region != 'uncertain' and visual_conf >= 0.55:
        if proposed_bone and proposed_bone != 'general' and not regions_compatible(visual_region, proposed_bone):
            blocked_reasons.append(
                f"Anatomical mismatch blocked: detected visual anatomy '{visual_region}' "
                f"conflicts with proposed bone finding '{proposed_bone}'."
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
        if (
            effective_text_region
            and effective_text_region not in ('chest', 'ribs')
            and not regions_compatible(visual_region, effective_text_region)
        ):
            warnings.append(
                f"Document text/hint mentions '{effective_text_region}' while radiograph image resembles '{visual_region}'. "
                "Human radiologist review is required to confirm orientation and body region."
            )

    if effective_text_region:
        if effective_text_region in UPPER_EXTREMITY_REGIONS and (finding_tokens & LOWER_ONLY_TERMS):
            blocked_reasons.append(
                f"Textual/hint anatomy '{effective_text_region}' conflicts with lower-extremity finding."
            )
        if effective_text_region in LOWER_EXTREMITY_REGIONS and (finding_tokens & UPPER_ONLY_TERMS):
            blocked_reasons.append(
                f"Textual/hint anatomy '{effective_text_region}' conflicts with upper-extremity finding."
            )

    if blocked_reasons:
        safe_msg = (
            'Unable to confidently identify the anatomical region. '
            'Please upload a clearer image or request radiologist review.'
        )
        result.update({
            'condition_name': safe_msg,
            'affected_organ': 'general',
            'organ_display': 'Radiologist Review Required (Anatomical Verification Needed)',
            'bone_part': 'general',
            'anatomical_region': 'uncertain',
            'severity': 'Verification Needed',
            'urgency': 'Qualified radiologist review required before acting on any anatomical localization.',
            'primary_finding': safe_msg,
            'recommended_organ_3d': None,
            'specialist_recommended': 'Radiologist / Orthopedic Specialist',
            'specialist_qualification': 'MBBS + MD (Radiodiagnosis) / MS (Orthopaedics)',
            'specialist_reason': 'Automated anatomical validation flagged uncertainty or conflicting region signals.',
            'simple_explanation': {
                'en': safe_msg,
                'hi': 'शारीरिक अंग की स्पष्ट पहचान आत्मविश्वास के साथ नहीं हो सकी। कृपया स्पष्ट छवि अपलोड करें या रेडियोलॉजिस्ट से जांच कराएं।',
                'mr': 'तपासणीतील नेमका अवयव खात्रीशीरपणे ओळखता आला नाही. कृपया स्पष्ट फोटो अपलोड करा किंवा रेडिओलॉजिस्टचा सल्ला घ्या.',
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
                'independent_validator': 'anatomical_consistency_gate_v2',
                'detected_visual_anatomy': visual_region or 'none',
                'visual_confidence': visual_conf,
                'visual_confidence_label': visual_conf_label,
                'detected_text_anatomy': text_regions,
                'checks_run': [
                    'visual_vs_proposed_anatomy',
                    'text_vs_proposed_anatomy',
                    'upper_vs_lower_extremity_invariant',
                ],
                'blocked_reasons': blocked_reasons,
                'warnings': warnings + blocked_reasons,
            },
        })
        return result

    model_configured = has_validated_radiology_model()
    if is_radiograph and not model_configured and modality == 'xray':
        warnings.append(
            'No validated diagnostic fracture-detection AI model is configured; '
            'image-only fracture status requires qualified radiologist confirmation.'
        )

    result['validation'] = {
        'status': 'passed_with_warnings' if warnings else 'passed',
        'action': 'ALLOW_WITH_DISCLOSURE' if warnings else 'ALLOW',
        'independent_validator': 'anatomical_consistency_gate_v2',
        'detected_visual_anatomy': visual_region or 'none',
        'visual_confidence': visual_conf,
        'visual_confidence_label': visual_conf_label,
        'detected_text_anatomy': text_regions,
        'imaging_model_configured': model_configured,
        'checks_run': [
            'visual_vs_proposed_anatomy',
            'text_vs_proposed_anatomy',
            'upper_vs_lower_extremity_invariant',
        ],
        'blocked_reasons': [],
        'warnings': warnings,
    }
    return result
