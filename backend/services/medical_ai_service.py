"""
Medikiosk Medical AI Service
Multi-modality medical report analysis, automated modality detection,
radiological & biochemical finding interpretation, clinical severity assessment,
and specialist matching for the Sangli-Tasgaon-Budhgaon region.
"""

import os
import re
import json
import uuid
import logging
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime

logger = logging.getLogger(__name__)

# ==============================================================================
# 1. MODALITY SIGNATURE PATTERNS
# ==============================================================================
MODALITY_ALIASES = {
    'xray': 'xray', 'x-ray': 'xray', 'x_ray': 'xray', 'radiograph': 'xray', 'cxr': 'xray',
    'mri': 'mri', 'magnetic resonance': 'mri',
    'ct': 'ct_scan', 'ct_scan': 'ct_scan', 'ct scan': 'ct_scan', 'cect': 'ct_scan', 'ncct': 'ct_scan',
    'ultrasound': 'ultrasound', 'usg': 'ultrasound', 'sonography': 'ultrasound', 'sonogram': 'ultrasound',
    'ecg': 'ecg', 'ekg': 'ecg', 'electrocardiogram': 'ecg',
    'urine': 'urine_test', 'urine_test': 'urine_test', 'urinalysis': 'urine_test',
    'blood': 'blood_test', 'blood_test': 'blood_test', 'lab': 'blood_test', 'pathology': 'blood_test', 'cbc': 'blood_test',
}

MODALITY_PATTERNS = {
    'xray': [
        r'\bx-?ray\b', r'x-?ray', r'\bradiograph\b', r'\bpa view\b', r'\bap view\b', r'\blateral view\b',
        r'\bchest pa\b', r'\blung fields\b', r'\bcardiothoracic ratio\b', r'\bcostophrenic\b',
        r'\bcortical break\b', r'\bfracture\b', r'fractur', r'\btrabecular\b', r'\bbony thorax\b',
        r'\bjoint space\b', r'\bosteophyte\b', r'\bbone break\b', r'\bbroken bone\b', r'bone\s*fract',
        r'\bmetacarpal\b', r'\bphalanx\b', r'\bphalanges\b', r'\bscaphoid\b', r'\bcarpal\b',
        r'\bradius\b', r'\bulna\b', r'\bhumerus\b', r'\bclavicle\b', r'\bfemur\b',
        r'\btibia\b', r'\bfibula\b', r'\bhairline\b', r'\bpleural effusion\b', r'\bpneumothorax\b',
        r'\bdislocation\b', r'\bspondylosis\b'
    ],
    'mri': [
        r'\bmri\b', r'\bmagnetic resonance\b', r'\bt1-?weighted\b', r'\bt2-?weighted\b',
        r'\bflair\b', r'\bdiffusion-?weighted\b', r'\bdwi\b', r'\bdisc herniation\b',
        r'\bdisc bulge\b', r'\bligamentous\b', r'\bmeniscus tear\b', r'\bthecal sac\b',
        r'\bischemic infarct\b', r'\bwhite matter\b', r'\bhyperintensity\b', r'\brotator cuff\b',
        r'\bmyelopathy\b', r'\bglioma\b', r'\bmeningioma\b'
    ],
    'ct_scan': [
        r'\bct scan\b', r'\bcomputed tomography\b', r'\bcect\b', r'\bncct\b', r'\baxial cuts\b',
        r'\bhounsfield\b', r'\bcontrast enhanced\b', r'\bappendicitis\b', r'\bcalculus\b',
        r'\bintracranial bleed\b', r'\bsubdural hematoma\b', r'\bpulmonary embolism\b',
        r'\bhypodense\b', r'\bhyperdense\b', r'\blymphadenopathy\b'
    ],
    'ultrasound': [
        r'\bultrasound\b', r'\busg\b', r'\bsonography\b', r'\bsonogram\b', r'\bechogenicity\b',
        r'\becho-?free\b', r'\bcholelithiasis\b', r'\bgallbladder\b', r'\bcalculi\b',
        r'\bhepatomegaly\b', r'\bhydronephrosis\b', r'\bsteatosis\b', r'\bacoustic shadow\b',
        r'\bfatty liver\b', r'\bdoppler\b', r'\bovarian cyst\b', r'\bpcos\b', r'\bascites\b'
    ],
    'ecg': [
        r'\becg\b', r'\bekg\b', r'\belectrocardiogram\b', r'\bsinus rhythm\b',
        r'\bst elevation\b', r'\bst depression\b', r'\bt wave\b', r'\bqrs complex\b',
        r'\bpr interval\b', r'\bbundle branch\b', r'\blbbb\b', r'\brbbb\b', r'\btachycardia\b',
        r'\bbradycardia\b', r'\barrhythmia\b', r'\bmyocardial infarction\b', r'\bischemia\b'
    ],
    'urine_test': [
        r'\burine routine\b', r'\burinalysis\b', r'\burine microscopy\b', r'\burine examination\b',
        r'\bpus cells\b', r'\bspecific gravity\b', r'\burine ph\b', r'\balbuminuria\b',
        r'\bketone bodies\b', r'\burobilinogen\b', r'\bepithelial cells\b'
    ],
    'blood_test': [
        r'\bhemoglobin\b', r'\bhb\b', r'\brbc\b', r'\bwbc\b', r'\bplatelets\b',
        r'\bglucose\b', r'\bfbs\b', r'\bhba1c\b', r'\bcholesterol\b', r'\btriglycerides\b',
        r'\bcreatinine\b', r'\bsgpt\b', r'\bsgot\b', r'\bbilirubin\b', r'\bserum\b',
        r'\bsodium\b', r'\bpotassium\b', r'\begfr\b', r'\bferritin\b', r'\bamylase\b',
        r'\blipid profile\b', r'\bcomplete blood count\b', r'\bcbc\b', r'\blft\b', r'\bkft\b'
    ]
}


def _normalize_medical_tokens(text: str) -> str:
    """Normalizes snake_case/kebab-case filenames and punctuation so word boundaries match."""
    return re.sub(r'[_\-/\\.]+', ' ', (text or '').lower())


def _has_positive_finding(txt: str, keywords: List[str]) -> bool:
    """
    Returns True if any keyword appears in text WITHOUT immediate clause negation
    (e.g. 'no fracture', 'without pneumonia', 'no evidence of ischemia', 'absent').
    """
    neg_pat = r'(?:no|without|absent|negative\s+for|ruled\s+out|no\s+evidence\s+of|free\s+of|no\s+acute|no\s+focal|no\s+significant)\s+(?:significant\s+|acute\s+|evidence\s+of\s+)?$'
    for kw in keywords:
        for m in re.finditer(re.escape(kw.lower()), txt):
            prefix = txt[max(0, m.start() - 32):m.start()]
            # Split at sentence/clause boundaries so an earlier sentence's 'no' doesn't negate this clause
            clause_prefix = re.split(r'[.;,\n]', prefix)[-1]
            if not re.search(neg_pat, clause_prefix):
                return True
    return False


def _extract_impression_line(text: str) -> str:
    """Extracts the primary IMPRESSION / DIAGNOSIS / CONCLUSION / INTERPRETATION summary line if present."""
    if not text:
        return ''
    m = re.search(
        r'(?:impression|conclusion|interpretation|diagnosis|summary|finding)\s*[:\-]\s*([^\n]+(?:\n[^\n:]{4,100})?)',
        text,
        flags=re.IGNORECASE
    )
    if m:
        snippet = re.sub(r'\s+', ' ', m.group(1)).strip(' .;')
        if len(snippet) >= 6:
            return snippet[:180]
    lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) >= 8]
    for ln in lines:
        low = ln.lower()
        if not any(meta in low for meta in ['patient:', 'date:', 'name:', 'age:', 'sex:', 'dr.', 'ref by']):
            return ln[:160]
    return ''


def _analyze_unmatched_clinical_text(modality: str, text: str, filename: str = "") -> Optional[Dict[str, Any]]:
    """
    Dynamic adaptive classifier for ANY unrecognized radiology, ECG, or qualitative clinical report text.
    Extracts impression/pathology cues, infers organ, calibrates severity, and maps specialists
    in English, Hindi, and Marathi instead of falsely defaulting abnormal reports to Normal.
    """
    raw_txt = f"{text}\n{filename}".strip()
    txt = f"{_normalize_medical_tokens(text)} {_normalize_medical_tokens(filename)} {raw_txt.lower()}"

    modality_titles = {
        'xray': ('Digital X-Ray Study', 'lungs'),
        'mri': ('Magnetic Resonance Imaging (MRI)', 'brain'),
        'ct_scan': ('Computed Tomography (CT) Scan', 'stomach'),
        'ultrasound': ('Ultrasound (Sonography / USG)', 'liver'),
        'ecg': ('12-Lead Electrocardiogram (ECG)', 'heart'),
        'blood_test': ('Clinical Pathology / Microbiology Report', 'general'),
    }
    mod_display, default_organ = modality_titles.get(modality, ('Clinical Investigation', 'general'))

    pathology_terms = [
        'tumor', 'tumour', 'mass', 'lesion', 'malignancy', 'carcinoma', 'glioma', 'meningioma',
        'hemorrhage', 'haemorrhage', 'hematoma', 'bleed', 'aneurysm', 'embolism', 'thrombosis', 'dvt',
        'pneumothorax', 'effusion', 'tuberculosis', 'consolidation', 'atelectasis', 'edema', 'oedema',
        'stenosis', 'obstruction', 'perforation', 'abscess', 'empyema', 'sepsis', 'infection',
        'ulcer', 'gastritis', 'colitis', 'pancreatitis', 'cholecystitis', 'cirrhosis', 'fibrosis',
        'splenomegaly', 'hepatomegaly', 'prostatomegaly', 'hydronephrosis', 'calculus', 'stone',
        'cyst', 'nodule', 'polyp', 'tear', 'sprain', 'dislocation', 'subluxation', 'spondylosis',
        'spondylolisthesis', 'scoliosis', 'arthritis', 'fracture', 'ischemia', 'infarct',
        'hypertrophy', 'dilatation', 'dilated', 'tachycardia', 'bradycardia',
        'heart block', 'av block', 'bundle branch block', 'ectopic',
        'enlarged', 'dengue', 'malaria', 'typhoid', 'widal', 'widal positive',
        'dengue positive', 'malaria positive', 'hbsag reactive', 'hiv reactive'
    ]
    has_pathology = _has_positive_finding(txt, pathology_terms)
    explicit_normal = any(k in txt for k in [
        'normal study', 'within normal limits', 'unremarkable', 'no significant abnormality',
        'no acute abnormality', 'normal sinus rhythm', 'negative for'
    ]) and not has_pathology

    # Also ignore non-medical documents unless clinical report cues are present alongside qualitative findings
    if modality == 'blood_test' and has_pathology:
        clinical_context_cues = [
            'patient', 'impression', 'finding', 'diagnosis', 'clinical', 'laboratory',
            'pathology', 'serum', 'blood', 'urine', 'culture', 'antigen', 'antibody',
            'report', 'hospital', 'dr.', 'uhid', 'sample'
        ]
        if not any(c in txt for c in clinical_context_cues):
            has_pathology = False

    if not text.strip() and not has_pathology:
        # Image/document uploaded without readable text — request user confirmation rather than faking Normal
        if modality != 'blood_test':
            return {
                'modality': modality,
                'modality_display': mod_display,
                'condition_name': f'{mod_display} Uploaded - Verification Needed',
                'affected_organ': 'general',
                'organ_display': 'General Clinical Evaluation (Verification Needed)',
                'severity': 'Verification Needed',
                'urgency': 'Image received without extractable text. Paste impression or choose scan details for targeted analysis.',
                'primary_finding': f'{mod_display} document uploaded, but no text impression could be automatically read.',
                'simple_explanation': {
                    'en': f'Your {mod_display} file was received, but automated text extraction could not read diagnostic impressions from this image. Please paste the radiologist impression text or consult a physician with the film.',
                    'hi': f'आपकी {mod_display} फ़ाइल प्राप्त हो गई है, लेकिन इस छवि से रिपोर्ट का पाठ स्वतः नहीं पढ़ा जा सका। कृपया निष्कर्ष टेक्स्ट पेस्ट करें या डॉक्टर को फिल्म दिखाएं।',
                    'mr': f'तुमची {mod_display} फाईल प्राप्त झाली आहे, परंतु या फोटोमधील अहवालाचा मजकूर स्वयंचलितपणे वाचता आला नाही. कृपया निष्कर्ष मजकूर पेस्ट करा किंवा डॉक्टरांना तपासणी दाखवा.'
                },
                'pathological_details': [
                    {'region': mod_display, 'finding': 'No automated radiology text/values detected', 'status': 'Verification Needed'}
                ],
                'specialist_recommended': 'General Physician (Report Review)',
                'specialist_qualification': 'MBBS or MD (General Medicine)',
                'specialist_reason': 'Manual doctor review or pasted radiologist impression needed for accurate anatomical mapping.',
                'recommended_organ_3d': None
            }
        return None

    if explicit_normal or not has_pathology:
        return None

    # Dynamically infer affected organ from text cues
    organ = default_organ
    if any(k in txt for k in ['brain', 'cerebr', 'intracranial', 'subdural', 'epidural', 'glioma', 'meningioma', 'pituitary', 'thyroid', 'neuro']):
        organ = 'brain'
    elif any(k in txt for k in ['heart', 'cardiac', 'coronary', 'myocard', 'ventricul', 'atrial', 'pericardi', 'aort', 'stent', 'tachycard', 'bradycard', 'lbbb', 'rbbb']):
        organ = 'heart'
    elif any(k in txt for k in ['lung', 'pulmonary', 'pleural', 'pneumothorax', 'bronch', 'thorax', 'trachea', 'chest', 'tuberculosis']):
        organ = 'lungs'
    elif any(k in txt for k in ['liver', 'hepatic', 'biliary', 'gallbladder', 'cholecyst', 'cirrhosis', 'bile duct']):
        organ = 'liver'
    elif any(k in txt for k in ['kidney', 'renal', 'ureter', 'bladder', 'hydronephrosis', 'nephro', 'prostate', 'uti']):
        organ = 'kidneys'
    elif any(k in txt for k in ['pancrea', 'islet', 'insulin']):
        organ = 'pancreas'
    elif any(k in txt for k in ['stomach', 'gastric', 'ulcer', 'esophag', 'gastritis']):
        organ = 'stomach'
    elif any(k in txt for k in ['bowel', 'intestin', 'colon', 'appendix', 'cecal', 'sigmoid']):
        organ = 'intestines'
    elif any(k in txt for k in ['bone', 'spine', 'cervical', 'lumbar', 'vertebra', 'shoulder', 'rotator', 'knee', 'hip', 'ankle', 'wrist', 'hand', 'femur', 'dislocation', 'spondyl', 'meniscus', 'joint']):
        organ = 'bones'

    # Severity calibration from clinical cues
    critical_words = ['hemorrhage', 'haemorrhage', 'bleed', 'embolism', 'pneumothorax', 'infarct', 'stroke', 'perforation', 'aneurysm', 'ventricular tachycardia', 'stemi', 'critical']
    severe_words = ['tumor', 'tumour', 'malignancy', 'carcinoma', 'obstruction', 'abscess', 'sepsis', 'hydronephrosis', 'pancreatitis', 'cholecystitis', 'cirrhosis', 'effusion', 'tuberculosis', 'fracture', 'dislocation', 'severe']
    moderate_words = ['mass', 'lesion', 'tear', 'calculus', 'stone', 'nodule', 'cyst', 'stenosis', 'ulcer', 'infection', 'block', 'hypertrophy', 'dengue', 'malaria', 'typhoid', 'positive', 'reactive', 'moderate']

    if _has_positive_finding(txt, critical_words):
        severity = 'Critical'
        urgency = 'CRITICAL: Immediate emergency medical evaluation required'
    elif _has_positive_finding(txt, severe_words):
        severity = 'Severe'
        urgency = 'Prompt specialist consultation advised within 24-48 hours'
    elif _has_positive_finding(txt, moderate_words):
        severity = 'Moderate'
        urgency = 'Scheduled specialist evaluation recommended'
    else:
        severity = 'Mild'
        urgency = 'Routine clinical correlation advised'

    specialist_map = {
        'brain': ('Neurologist / Neurosurgeon', 'MBBS + MD + DM (Neurology) or MCh (Neurosurgery)'),
        'heart': ('Cardiologist', 'MBBS + MD + DM (Cardiology)'),
        'lungs': ('Pulmonologist / Chest Physician', 'MBBS + MD (Pulmonary Medicine)'),
        'liver': ('Gastroenterologist / Hepatologist', 'MBBS + MD + DM (Gastroenterology)'),
        'kidneys': ('Nephrologist / Urologist', 'MBBS + MD/MS + DM (Nephrology) / MCh (Urology)'),
        'pancreas': ('Diabetologist / Gastroenterologist', 'MBBS + MD + DM (Endocrinology / Gastroenterology)'),
        'stomach': ('Gastroenterologist', 'MBBS + MD + DM (Gastroenterology)'),
        'intestines': ('General Surgeon / Gastroenterologist', 'MBBS + MS (General Surgery) / DM (Gastroenterology)'),
        'bones': ('Orthopedic Surgeon', 'MBBS + MS (Orthopaedics) or DNB'),
        'general': ('General Physician', 'MBBS or MD (General Medicine)'),
    }
    specialist, qual = specialist_map.get(organ, specialist_map['general'])

    organ_labels = {
        'brain': ('Brain & Nervous System', 'मस्तिष्क व तंत्रिका तंत्र', 'मेंदू व मज्जासंस्था'),
        'heart': ('Heart & Cardiovascular System', 'हृदय व रक्तवाहिनियां', 'हृदय व रक्तवाहिन्या'),
        'lungs': ('Lungs & Pleural Cavity', 'फेफड़े व श्वसन तंत्र', 'फुफ्फुस व श्वसन संस्था'),
        'liver': ('Liver & Hepatobiliary Tract', 'लिवर व पित्ताशय', 'यकृत व पित्ताशय'),
        'kidneys': ('Kidneys & Urinary Tract', 'गुर्दे (किडनी) व मूत्र पथ', 'मूत्रपिंड (किडनी) व मूत्रमार्ग'),
        'pancreas': ('Pancreas & Endocrine System', 'अग्न्याशय (पैंक्रियाज)', 'स्वादुपिंड'),
        'stomach': ('Stomach & Upper GI Tract', 'पेट (आमाशय)', 'जठर व पचनसंस्था'),
        'intestines': ('Intestinal & Abdominal Tract', 'आंत व पेट', 'आतडी व उदर'),
        'bones': ('Musculoskeletal System (Bones & Joints)', 'हड्डियां व जोड़', 'हाडे व सांधे'),
        'general': ('Systemic Clinical Profile', 'सामान्य चिकित्सा स्थिति', 'सर्वसाधारण वैद्यकीय स्थिती'),
    }
    org_en, org_hi, org_mr = organ_labels.get(organ, organ_labels['general'])

    impression = _extract_impression_line(text)
    if impression:
        condition_name = impression[:95]
    else:
        matched_kw = next((k.title() for k in pathology_terms if _has_positive_finding(txt, [k])), 'Pathological Finding')
        condition_name = f"{matched_kw} ({org_en.split('&')[0].strip()})"

    finding_line = impression or f"Clinical terminology indicates {condition_name} involving {org_en}."

    return {
        'modality': modality,
        'modality_display': mod_display,
        'condition_name': condition_name,
        'affected_organ': organ,
        'organ_display': org_en,
        'severity': severity,
        'urgency': urgency,
        'primary_finding': finding_line,
        'simple_explanation': {
            'en': f"The {mod_display} highlights an active finding involving your {org_en}: {finding_line}. Consultation with a {specialist} is advised based on {severity} severity.",
            'hi': f"आपकी {mod_display} रिपोर्ट में {org_hi} से जुड़ा मुख्य निष्कर्ष मिला है: {finding_line}। कृपया {severity} स्तर के अनुसार {specialist} से परामर्श लें।",
            'mr': f"तुमच्या {mod_display} अहवालामध्ये {org_mr} संबंधित महत्त्वाचा निष्कर्ष आढळला आहे: {finding_line}. कृपया {severity} तीव्रतेनुसार {specialist} यांचा सल्ला घ्या."
        },
        'pathological_details': [
            {'region': org_en, 'finding': finding_line, 'status': 'Critical' if severity == 'Critical' else 'Abnormal'}
        ],
        'specialist_recommended': specialist,
        'specialist_qualification': qual,
        'specialist_reason': f'Targeted specialist assessment recommended for {condition_name}.',
        'recommended_organ_3d': None if organ == 'general' else organ,
        'bone_part': 'spine' if (organ == 'bones' and any(k in txt for k in ['spine', 'cervical', 'lumbar', 'vertebra'])) else None
    }


def detect_report_modality(text: str, filename: str = "", is_radiograph: bool = False) -> str:
    """
    Detects whether a medical file is an X-ray, MRI, CT scan, Ultrasound,
    Blood test, or ECG using textual, filename, and visual radiograph heuristics.
    """
    combined = f"{_normalize_medical_tokens(filename)} {_normalize_medical_tokens(text)} {filename.lower()} {text.lower()}"

    scores = {modality: 0 for modality in MODALITY_PATTERNS}
    for modality, patterns in MODALITY_PATTERNS.items():
        for pat in patterns:
            matches = len(re.findall(pat, combined))
            if matches > 0:
                scores[modality] += matches

    if is_radiograph:
        scores['xray'] += 8

    # Check filename specifically using whole-word boundaries so words like 'project' or 'picture' never match 'ct'
    fname_lower = _normalize_medical_tokens(filename)
    def _has_fname_kw(kws):
        return any(re.search(rf'\b{re.escape(k)}\b', fname_lower) for k in kws)

    if _has_fname_kw([
        'xray', 'x ray', 'cxr', 'radiograph', 'pa view', 'ap view', 'fracture',
        'hand', 'wrist', 'finger', 'thumb', 'palm', 'metacarpal', 'phalanx',
        'humerus', 'radius', 'ulna', 'forearm', 'elbow', 'shoulder', 'clavicle',
        'femur', 'tibia', 'fibula', 'ankle', 'knee', 'foot', 'spine', 'rib', 'skull',
        'bone', 'broken', 'ortho'
    ]):
        scores['xray'] += 5
    if _has_fname_kw(['mri', 'magnetic resonance', 'brain mri', 'spine mri']):
        scores['mri'] += 5
    if _has_fname_kw(['ct', 'ctscan', 'ct scan', 'computed tomography', 'cect', 'ncct']):
        scores['ct_scan'] += 5
    if _has_fname_kw(['usg', 'ultrasound', 'sonography', 'sonogram', 'abdomen usg']):
        scores['ultrasound'] += 5
    if _has_fname_kw(['ecg', 'ekg', 'cardiogram', 'electrocardiogram']):
        scores['ecg'] += 5
    if _has_fname_kw(['urine', 'urinalysis']):
        scores['urine_test'] += 5
    if _has_fname_kw(['blood', 'cbc', 'lab', 'lft', 'kft', 'lipid', 'sugar', 'glucose', 'creatinine', 'calcium', 'pathology', 'biochemistry', 'haematology', 'profile', 'blood test']):
        scores['blood_test'] += 5

    best_modality = max(scores, key=scores.get)
    if scores[best_modality] > 0:
        return best_modality

    # Only explicit DICOM files (.dcm) default to X-Ray if no other cues exist
    if fname_lower.endswith('.dcm'):
        return 'xray'

    # General image formats (.png, .jpg, .jpeg, .webp) and general documents default to blood test!
    return 'blood_test'


# ==============================================================================
# 2. RADIOLOGICAL & IMAGING ANALYSIS ENGINES
# ==============================================================================

def analyze_xray(
    text: str,
    filename: str = "",
    bone_part_hint: Optional[str] = None,
    is_radiograph: bool = False,
    visual_bone_part: Optional[str] = None,
    visual_anatomy: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Analyzes Chest & Musculoskeletal X-Ray documents/images with strict anatomical
    identification, quality checks, and safe handling of normal or uncertain images
    (never fabricating fractures when no confirmed fracture evidence or validated AI model exists).
    """
    from services.radiology_service import has_validated_radiology_model

    raw_txt = f"{text}\n{filename}".lower()
    txt = f"{_normalize_medical_tokens(text)} {_normalize_medical_tokens(filename)} {raw_txt}"
    norm_text_only = f"{_normalize_medical_tokens(text)} {(text or '').lower()}"
    norm_fn_only = _normalize_medical_tokens(filename)

    bone_part_labels = {
        'thumb': 'Thumb (1st Metacarpal / Phalanx)',
        'hand': 'Hand (Metacarpals & Phalanges)',
        'fingers': 'Fingers (Phalanges)',
        'palm': 'Palm / Metacarpals',
        'wrist': 'Wrist (Carpals / Distal Radius & Ulna)',
        'forearm': 'Forearm (Radius & Ulna)',
        'elbow': 'Elbow Joint (Distal Humerus / Proximal Radius-Ulna)',
        'shoulder': 'Shoulder / Clavicle & Humeral Head',
        'arm': 'Upper Arm / Shoulder (Humerus / Clavicle)',
        'femur': 'Femur (Thigh Bone)',
        'knee': 'Knee Joint (Patella)',
        'lower_leg': 'Tibia / Fibula (Lower Leg)',
        'ankle': 'Ankle Joint (Malleoli, Talus & Calcaneus)',
        'foot': 'Foot (Tarsals, Metatarsals & Phalanges)',
        'toes': 'Toes (Foot Phalanges)',
        'pelvis': 'Pelvis & Hip Articulation',
        'spine': 'Spinal Column (Vertebrae)',
        'ribs': 'Thoracic Ribcage / Sternum',
        'chest': 'Chest / Thorax',
        'skull': 'Cranium / Facial Bones',
    }
    valid_hint = (
        bone_part_hint.strip().lower()
        if isinstance(bone_part_hint, str) and bone_part_hint.strip().lower() in bone_part_labels
        else None
    )

    vis_info = visual_anatomy or {}
    vis_region = (vis_info.get('region') or visual_bone_part or '').strip().lower()
    vis_conf_label = vis_info.get('confidence_label') or ('medium' if vis_region and vis_region != 'uncertain' else 'low')
    vis_quality = vis_info.get('quality') or {'quality': 'unknown', 'issues': []}
    has_focal_highlight = bool(vis_info.get('has_focal_highlight'))
    model_configured = has_validated_radiology_model()

    # Determine explicit anatomical region cleanly across all 20 body regions
    def _detect_text_bone_region(search_txt: str) -> Optional[str]:
        if not search_txt or not search_txt.strip():
            return None
        if re.search(r'\b(thumb|first metacarpal|1st metacarpal|bennett|rolando|gamekeeper)\b', search_txt):
            return 'thumb'
        if re.search(r'\b(wrist|carpal|carpals|scaphoid|lunate|colles|distal radius)\b', search_txt) and not re.search(r'\bforearm\b', search_txt):
            return 'wrist'
        if re.search(r'\b(finger|fingers|distal phalanx|middle phalanx|proximal phalanx|pinky|index finger|ring finger)\b', search_txt) and not re.search(r'\bhand\b', search_txt):
            return 'fingers'
        if re.search(r'\b(palm|palmar)\b', search_txt) and not re.search(r'\bhand\b', search_txt):
            return 'palm'
        if re.search(r'\b(hand|hands|metacarpal|metacarpals|phalanx|phalanges|knuckle|boxer)\b', search_txt):
            return 'hand'
        if re.search(r'\b(radius|ulna|forearm|radioulnar)\b', search_txt):
            return 'forearm'
        if re.search(r'\b(elbow|olecranon|radial head)\b', search_txt):
            return 'elbow'
        if re.search(r'\b(shoulder|clavicle|collarbone|scapula|glenoid)\b', search_txt):
            return 'shoulder'
        if re.search(r'\b(humerus|humeral|upper arm|arm)\b', search_txt):
            return 'arm'
        if re.search(r'\b(ankle|malleolus|malleoli|bimalleolar|trimalleolar|talus|talocrural)\b', search_txt) and not re.search(r'\b(foot|metatarsal|toe|toes|heel)\b', search_txt):
            return 'ankle'
        if re.search(r'\b(toe|toes|hallux)\b', search_txt) and not re.search(r'\bfoot\b', search_txt):
            return 'toes'
        if re.search(r'\b(foot|feet|heel|calcaneus|metatarsal|metatarsals|tarsal|tarsals|ankle)\b', search_txt):
            return 'foot'
        if re.search(r'\b(tibia|fibula|shin|lower leg|lowerleg)\b', search_txt):
            return 'lower_leg'
        if re.search(r'\b(knee|patella|kneecap)\b', search_txt):
            return 'knee'
        if re.search(r'\b(femur|thigh|femoral)\b', search_txt):
            return 'femur'
        if re.search(r'\b(pelvis|pelvic|hip|acetabulum|iliac|pubic|sacrum)\b', search_txt):
            return 'pelvis'
        if re.search(r'\b(spine|spinal|vertebra|vertebrae|lumbar|cervical|thoracic)\b', search_txt):
            return 'spine'
        if re.search(r'\b(rib|ribs|ribcage|sternum)\b', search_txt):
            return 'ribs'
        if re.search(r'\b(skull|cranium|mandible|jaw|zygomatic|nasal bone)\b', search_txt):
            return 'skull'
        if re.search(r'\b(chest|cxr|thorax)\b', search_txt):
            return 'chest'
        return None

    text_region = _detect_text_bone_region(norm_text_only)
    filename_region = _detect_text_bone_region(norm_fn_only)

    # Priority order: Explicit user hint -> Explicit clinical text region -> Visual radiograph anatomy (never stale history) -> Filename cue
    if valid_hint:
        resolved_region = valid_hint
    elif text_region:
        resolved_region = text_region
    elif vis_region and vis_region != 'uncertain' and vis_region in bone_part_labels:
        resolved_region = vis_region
    elif filename_region:
        resolved_region = filename_region
    elif vis_region == 'uncertain':
        resolved_region = 'uncertain'
    else:
        resolved_region = 'general'

    # Check for Pneumonia / Lung Consolidation (negation-aware)
    if not valid_hint and _has_positive_finding(txt, ['pneumonia', 'consolidation', 'infiltrate', 'opacit', 'haziness', 'air bronchogram']):
        return {
            'modality': 'xray',
            'modality_display': 'Chest X-Ray (CXR)',
            'condition_name': 'Lobar Pneumonia / Pulmonary Consolidation',
            'affected_organ': 'lungs',
            'organ_display': 'Lungs (Pulmonary System)',
            'anatomical_region': 'chest',
            'severity': 'Severe',
            'urgency': 'Prompt medical attention required within 24 hours',
            'primary_finding': 'Dense alveolar consolidation identified in lung parenchyma consistent with acute pulmonary infection.',
            'simple_explanation': {
                'en': 'The X-ray shows an area of inflammation and fluid buildup in your lungs, usually caused by a chest infection or pneumonia. This makes breathing more difficult.',
                'hi': 'एक्स-रे में फेफड़ों के एक हिस्से में सूजन और तरल जमाव (कफ) दिख रहा है, जो निमोनिया या संक्रमण का संकेत है।',
                'mr': 'क्ष-किरण (X-Ray) तपासणीत फुफ्फुसांमध्ये संसर्ग आणि कफ साचल्याचे दिसत असून हे न्यूमोनियाचे लक्षण आहे.'
            },
            'pathological_details': [
                {'region': 'Right Lower Lobe', 'finding': 'Patchy alveolar opacity with air bronchograms', 'status': 'Abnormal'},
                {'region': 'Pleural Angles', 'finding': 'Costophrenic angles sharp, no massive effusion', 'status': 'Normal'},
                {'region': 'Cardiac Silhouette', 'finding': 'Normal cardiothoracic ratio (< 0.50)', 'status': 'Normal'},
                {'region': 'Bony Thorax', 'finding': 'Ribcage intact without fracture', 'status': 'Normal'}
            ],
            'specialist_recommended': 'Pulmonologist / Chest Physician',
            'specialist_qualification': 'MBBS + MD (Respiratory / Pulmonary Medicine) or DNB',
            'specialist_reason': 'Requires clinical auscultation, sputum microbiological assessment, and targeted antibiotic therapy to clear the lung infection.',
            'recommended_organ_3d': 'lungs'
        }

    # Check if image / report explicitly depicts uncertain anatomy with no clarifying context
    if resolved_region == 'uncertain':
        unclear_msg = 'Unable to confidently identify the anatomical region. Please upload a clearer image or request radiologist review.'
        return {
            'modality': 'xray',
            'modality_display': 'Radiograph / X-Ray (Review Required)',
            'condition_name': unclear_msg,
            'affected_organ': 'general',
            'organ_display': 'Unclear Anatomical Region (Radiologist Review Needed)',
            'bone_part': 'general',
            'anatomical_region': 'uncertain',
            'severity': 'Verification Needed',
            'urgency': 'Qualified radiologist review recommended; upload a clearer full-frame radiograph.',
            'primary_finding': unclear_msg,
            'simple_explanation': {
                'en': unclear_msg,
                'hi': 'शारीरिक अंग की स्पष्ट पहचान नहीं हो पाई। कृपया अधिक स्पष्ट एक्स-रे अपलोड करें या रेडियोलॉजिस्ट से जांच कराएं।',
                'mr': 'एक्स-रे मधील नेमका भाग खात्रीशीर ओळखता आला नाही. कृपया स्पष्ट फोटो अपलोड करा किंवा रेडिओलॉजिस्टचा सल्ला घ्या.'
            },
            'radiology_assessment': {
                'anatomical_region': 'uncertain',
                'image_quality': vis_quality.get('quality', 'poor'),
                'quality_notes': vis_quality.get('issues', []),
                'bone_alignment': 'Unable to evaluate reliably due to unclear image/landmarks',
                'cortical_continuity': 'Indeterminate — requires radiologist evaluation',
                'possible_fracture_lines': 'Not confirmed — automated model cannot evaluate safely',
                'displacement': 'Indeterminate',
                'angulation': 'Indeterminate',
                'joint_involvement': 'Indeterminate',
                'visible_abnormalities': 'None confirmed by automated analysis',
                'imaging_model_configured': model_configured,
            },
            'pathological_details': [
                {'region': 'Image Quality & Anatomy Check', 'finding': unclear_msg, 'status': 'Verification Needed'}
            ],
            'specialist_recommended': 'Radiologist / Orthopedic Specialist',
            'specialist_qualification': 'MBBS + MD (Radiodiagnosis) / MS (Orthopaedics)',
            'specialist_reason': 'Unclear or low-contrast radiograph requires direct human radiologist interpretation.',
            'recommended_organ_3d': None,
        }

    fracture_triggers = [
        'fracture', 'fractur', 'cortical break', 'discontinuity', 'displaced', 'comminuted',
        'trauma', 'callus', 'broken', 'bone break', 'breakage', 'hairline',
        'crack', 'fissure', 'avulsion', 'greenstick', 'colles', 'boxer', 'thebone'
    ]
    explicit_normal_bone = bool(
        re.search(r'\b(normal\s+(?:hand|foot|ankle|wrist|knee|spine|skull|x-?ray|radiograph)|no\s+(?:acute\s+)?(?:fracture|osseous\s+abnormality|dislocation)|unremarkable|intact\s+bones?|bones?\s+(?:are\s+)?intact)\b', txt)
    ) and not _has_positive_finding(txt, fracture_triggers)

    bone_name = bone_part_labels.get(resolved_region, 'Unspecified Bone Region')
    canvas_bone_map = {
        'fingers': 'hand', 'palm': 'hand',
        'wrist': 'forearm', 'elbow': 'arm', 'shoulder': 'arm',
        'ankle': 'foot', 'toes': 'foot', 'pelvis': 'femur', 'chest': 'ribs',
    }
    bone_part = resolved_region if resolved_region in bone_part_labels else 'general'
    bone_part_hi_mr = {
        'thumb': ('अंगूठे (1st Metacarpal / Phalanx)', 'अंगठ्याच्या हाडाचे (1st Metacarpal)'),
        'hand': ('हाथ व उंगलियों (Metacarpals)', 'हाताच्या व बोटांच्या हाडांचे'),
        'fingers': ('उंगलियों (Phalanges)', 'बोटांच्या हाडांचे (Phalanges)'),
        'palm': ('हथेली (Metacarpals)', 'तळहाताच्या हाडांचे'),
        'wrist': ('कलाई (Wrist / Carpals)', 'मनगटाच्या हाडाचे (Wrist)'),
        'forearm': ('अग्रबाहु (Radius & Ulna)', 'हाताच्या हाडांचे (Radius & Ulna)'),
        'elbow': ('कोहनी (Elbow Joint)', 'कोपराचा सांधा (Elbow)'),
        'shoulder': ('कंधा / कॉलरबोन (Shoulder / Clavicle)', 'खांदा / कॉलरबोनचे हाड'),
        'arm': ('ऊपरी बांह (Humerus)', 'दंडाचे हाड (Humerus)'),
        'femur': ('जांघ की हड्डी (Femur)', 'मांडीच्या हाडाचे (Femur)'),
        'knee': ('घुटने के जोड़ (Patella)', 'गुडघ्याच्या हाडाचे (Patella)'),
        'lower_leg': ('निचले पैर (Tibia / Fibula)', 'नडगीच्या हाडाचे (Tibia / Fibula)'),
        'ankle': ('टखना (Ankle Joint)', 'घोट्याचे हाड (Ankle)'),
        'foot': ('पैर (Foot / Metatarsals)', 'पावलाचे हाड (Foot)'),
        'toes': ('पैर की उंगलियां (Toes)', 'पायाच्या बोटांचे हाड'),
        'pelvis': ('कूल्हा / पेल्विस (Pelvis)', 'कंबर / पेल्विसचे हाड'),
        'spine': ('रीढ़ की हड्डी (Vertebrae)', 'पाठीच्या कण्याचे (Vertebrae)'),
        'ribs': ('पसलियों / छाती की हड्डी', 'बरगड्यांच्या हाडांचे'),
        'skull': ('खोपड़ी / चेहरे की हड्डी (Cranium)', 'कवटी / चेहऱ्याच्या हाडांचे (Cranium)'),
        'chest': ('छाती / वक्ष (Chest / Thorax)', 'छातीचा भाग (Chest / Thorax)'),
        'general': ('संबंधित हड्डी', 'संबंधित हाडाचे'),
    }
    bone_hi, bone_mr = bone_part_hi_mr.get(bone_part, (bone_name, bone_name))

    # Case A: Explicitly Normal bone / chest X-ray (MUST NOT invent a fracture!)
    if explicit_normal_bone:
        is_chest = (resolved_region == 'chest')
        return {
            'modality': 'xray',
            'modality_display': 'Chest Radiograph (CXR)' if is_chest else f'Musculoskeletal X-Ray ({bone_name})',
            'condition_name': f'Normal {bone_name} Radiograph (No Fracture Detected)' if not is_chest else 'Normal Radiological Study',
            'affected_organ': 'lungs' if is_chest else 'bones',
            'organ_display': 'Lungs & Thoracic Cavity' if is_chest else bone_name,
            'bone_part': bone_part,
            'anatomical_region': resolved_region,
            'severity': 'Normal',
            'urgency': 'Routine preventive care; correlate clinically if pain persists.',
            'primary_finding': (
                f'Report indicates normal {bone_name} alignment without acute fracture or dislocation.'
                if not is_chest else
                'Bilateral lung fields clear with crisp costophrenic angles. No acute osseous or cardiopulmonary abnormality.'
            ),
            'simple_explanation': {
                'en': f'No fracture or acute abnormality is indicated in the {bone_name} report. If you still experience pain, swelling, or limited movement, consult a physician for clinical correlation.',
                'hi': f'{bone_name} की रिपोर्ट में कोई फ्रैक्चर या गंभीर हड्डी की चोट नहीं बताई गई है। यदि दर्द बना रहे तो डॉक्टर को दिखाएं।',
                'mr': f'{bone_name} च्या अहवालात कोणतेही फ्रॅक्चर आढळले नाही. वेदना कायम राहिल्यास डॉक्टरांचा सल्ला घ्या.'
            },
            'radiology_assessment': {
                'anatomical_region': resolved_region,
                'image_quality': vis_quality.get('quality', 'adequate'),
                'bone_alignment': 'Preserved per report text',
                'cortical_continuity': 'Intact per report text; no cortical break stated',
                'possible_fracture_lines': 'None reported',
                'displacement': 'None',
                'angulation': 'None',
                'joint_involvement': 'None reported',
                'visible_abnormalities': 'None reported',
                'imaging_model_configured': model_configured,
            },
            'pathological_details': [
                {'region': bone_name, 'finding': 'No fracture or acute osseous abnormality reported', 'status': 'Normal'},
            ],
            'specialist_recommended': 'General Physician',
            'specialist_qualification': 'MBBS or MD (General Medicine)',
            'specialist_reason': 'Normal baseline study; follow up with clinician only if symptoms persist.',
            'recommended_organ_3d': 'lungs' if is_chest else 'bones',
        }

    # Case B: Check whether fracture/trauma is actually supported by report text, explicit focal annotation, or hint
    has_text_fracture = _has_positive_finding(txt, fracture_triggers) or (
        'bone' in txt and any(k in txt for k in ['break', 'broken', 'discontinuity', 'fracture'])
    )
    has_explicit_chest_cue = any(k in txt for k in ['chest', 'cxr', 'cardiomegaly', 'enlarged heart', 'cardiac silhouette', 'pericardial', 'lung field', 'costophrenic'])
    if has_text_fracture or valid_hint or has_focal_highlight:
        # Extract report-stated alignment / displacement / angulation / joint details without inventing unseen measurements
        disp_m = re.search(r'(?:displace(?:d|ment)|offset)[^.\n]{0,60}', txt)
        ang_m = re.search(r'(?:\d+\s*degrees?[^.\n]{0,40}|angulation[^.\n]{0,40})', txt)
        joint_m = re.search(r'(?:intra-?articular|joint\s+(?:space|involvement|effusion|subluxation)|articulation)[^.\n]{0,50}', txt)

        alignment_note = 'Reported altered alignment / fracture fragment positioning' if disp_m or 'displaced' in txt else 'Requires direct radiographic film correlation for full alignment grading'
        cortical_note = (
            f'Report describes cortical break / fracture line involving {bone_name}.'
            if has_text_fracture else
            f'Focal trauma region localized on {bone_name}; confirm cortical break directly on clinical film with a radiologist.'
        )
        disp_note = disp_m.group(0).strip().capitalize() if disp_m else ('Present per clinical text' if 'displaced' in txt else 'Not specified in text / review film')
        ang_note = ang_m.group(0).strip().capitalize() if ang_m else 'Not specified in text / review film'
        joint_note = joint_m.group(0).strip().capitalize() if joint_m else 'Evaluate adjacent joint on clinical radiograph'

        if bone_part == 'skull':
            urgency_msg = 'Urgent CT head and neuro-trauma / craniofacial surgical evaluation required'
            exp_en = 'Findings reference a possible cranial/skull fracture line in the Cranium / Facial Bones. Urgent CT head and neurosurgical trauma evaluation are needed to rule out underlying intracranial injury.'
            exp_hi = f'रिपोर्ट/इमेज में {bone_hi} में संभावित फ्रैक्चर का संकेत है। मस्तिष्क पर किसी भी अंदरूनी दबाव की जांच के लिए तुरंत सीटी स्कैन और न्यूरो-ट्रॉमा विशेषज्ञ से मूल्यांकन आवश्यक है।'
            exp_mr = f'अहवालात {bone_mr} फ्रॅक्चर होण्याची शक्यता दर्शवली आहे. मेंदूवर अंतर्गत परिणाम होऊ नये म्हणून तात्काळ सीटी स्कॅन व न्यूरो-ट्रॉमा तज्ज्ञांची तपासणी गरजेची आहे.'
            spec_title = 'Neurosurgeon / Orthopedic Craniofacial Trauma Surgeon'
            spec_qual = 'MBBS + MS (Orthopaedics / Neuro-Trauma) or MCh (Neurosurgery)'
            spec_reason = 'Urgent cranial imaging (CT Head), neurological monitoring, and craniofacial trauma stabilization within 24 hours.'
        elif bone_part in ('ribs', 'spine'):
            urgency_msg = 'Urgent spinal / thoracic orthopedic stabilization and imaging correlation required'
            exp_en = f'Findings indicate possible trauma involving the {bone_name}. Prompt specialist immobilization and radiologist review are needed.'
            exp_hi = f'रिपोर्ट में {bone_hi} से जुड़ा संभावित फ्रैक्चर संकेत है। तुरंत विशेषज्ञ जांच और स्थिरीकरण आवश्यक है।'
            exp_mr = f'अहवालात {bone_mr} संभाव्य फ्रॅक्चर दर्शवले आहे. तात्काळ तज्ज्ञ डॉक्टरांची तपासणी आवश्यक आहे.'
            spec_title = 'Orthopedic Surgeon'
            spec_qual = 'MBBS + MS (Orthopaedics) or DNB (Orthopaedics)'
            spec_reason = 'Urgent axial skeletal assessment, pain control, and protective bracing/stabilization.'
        else:
            urgency_msg = 'Orthopedic and radiologist evaluation recommended'
            exp_en = f'Evidence indicates a suspected crack or fracture in the {bone_name}. Have an orthopedic specialist and radiologist confirm the diagnosis before immobilization.'
            exp_hi = f'रिपोर्ट/इमेज में {bone_hi} में संभावित फ्रैक्चर का संकेत है। उचित स्थिरीकरण और प्लास्टर के लिए ऑर्थोपेडिक डॉक्टर व रेडियोलॉजिस्ट से पुष्टि कराएं।'
            exp_mr = f'अहवाल/फोटोमध्ये {bone_mr} संभाव्य फ्रॅक्चर दिसत असून अस्थिरोग तज्ज्ञ व रेडिओलॉजिस्टकडून खात्री करून योग्य उपचार घ्यावेत.'
            spec_title = 'Orthopedic Surgeon'
            spec_qual = 'MBBS + MS (Orthopaedics) or DNB (Orthopaedics)'
            spec_reason = 'Requires specialist confirmation, anatomical alignment assessment, and immobilization/splinting if fracture is confirmed.'

        return {
            'modality': 'xray',
            'modality_display': 'Musculoskeletal X-Ray',
            'condition_name': f'Suspected Bone Fracture ({bone_name})' if not has_text_fracture else f'Bone Fracture ({bone_name})',
            'affected_organ': 'bones',
            'organ_display': bone_name,
            'bone_part': bone_part,
            'anatomical_region': resolved_region,
            'canvas_bone_part': canvas_bone_map.get(bone_part, bone_part),
            'severity': 'Severe',
            'urgency': urgency_msg,
            'primary_finding': cortical_note,
            'radiology_assessment': {
                'anatomical_region': resolved_region,
                'image_quality': vis_quality.get('quality', 'adequate'),
                'bone_alignment': alignment_note,
                'cortical_continuity': cortical_note,
                'possible_fracture_lines': 'Stated in report text' if has_text_fracture else 'Focal highlight present; requires radiologist film confirmation',
                'displacement': disp_note,
                'angulation': ang_note,
                'joint_involvement': joint_note,
                'visible_abnormalities': f'{bone_name} trauma finding',
                'imaging_model_configured': model_configured,
            },
            'simple_explanation': {'en': exp_en, 'hi': exp_hi, 'mr': exp_mr},
            'pathological_details': [
                {'region': bone_name, 'finding': cortical_note, 'status': 'Abnormal'},
                {'region': 'Alignment & Displacement', 'finding': f'{alignment_note} ({disp_note})', 'status': 'Abnormal'},
                {'region': 'Joint Involvement', 'finding': joint_note, 'status': 'Normal' if 'evaluate' in joint_note.lower() else 'Abnormal'}
            ],
            'specialist_recommended': spec_title,
            'specialist_qualification': spec_qual,
            'specialist_reason': spec_reason,
            'recommended_organ_3d': 'bones'
        }

    # Case C: Bare radiograph image with identifiable anatomy (hand, foot, ankle, wrist, etc.)
    # WITHOUT confirmed fracture text and WITHOUT a validated fracture AI model:
    # NEVER invent a fracture diagnosis; clearly disclose model limitation and request radiologist review!
    if is_radiograph and not has_explicit_chest_cue and bone_part != 'general':
        limitation_msg = (
            f"Anatomical region identified as {bone_name}. Automated fracture detection cannot confirm or exclude "
            f"a fracture on this image because no validated diagnostic radiology AI model is configured. "
            f"Please upload the written radiologist report or request qualified radiologist review."
        )
        return {
            'modality': 'xray',
            'modality_display': f'Musculoskeletal Radiograph ({bone_name})',
            'condition_name': f'{bone_name} Radiograph — Radiologist Review Required',
            'affected_organ': 'bones',
            'organ_display': bone_name,
            'bone_part': bone_part,
            'anatomical_region': resolved_region,
            'canvas_bone_part': canvas_bone_map.get(bone_part, bone_part),
            'severity': 'Verification Needed',
            'urgency': 'Qualified radiologist / orthopedic film review required (do not assume fracture or normal clearance).',
            'primary_finding': limitation_msg,
            'radiology_assessment': {
                'anatomical_region': resolved_region,
                'image_quality': vis_quality.get('quality', 'adequate'),
                'quality_notes': vis_quality.get('issues', []),
                'bone_alignment': 'Requires radiologist assessment on full-resolution film',
                'cortical_continuity': 'Unverified — no validated automated fracture-detection AI model is configured',
                'possible_fracture_lines': 'Indeterminate without radiologist report or validated vision model',
                'displacement': 'Indeterminate',
                'angulation': 'Indeterminate',
                'joint_involvement': 'Indeterminate',
                'visible_abnormalities': f'Anatomical region: {bone_name}; fracture status unverified',
                'imaging_model_configured': model_configured,
            },
            'simple_explanation': {
                'en': limitation_msg,
                'hi': f'छवि में शारीरिक भाग ({bone_hi}) पहचाना गया है, लेकिन बिना प्रमाणित रेडियोलॉजी AI मॉडल या लिखित रिपोर्ट के फ्रैक्चर की पुष्टि नहीं की जा सकती। कृपया योग्य रेडियोलॉजिस्ट या डॉक्टर से फिल्म की जांच कराएं।',
                'mr': f'फोटोमध्ये शारीरिक भाग ({bone_mr}) ओळखला गेला आहे, परंतु प्रमाणित रेडिओलॉजी AI मॉडेल किंवा लिखित अहवालाशिवाय फ्रॅक्चरची खात्री करता येत नाही. कृपया रेडिओलॉजिस्ट किंवा डॉक्टरांकडून तपासून घ्या.'
            },
            'pathological_details': [
                {'region': bone_name, 'finding': 'Anatomical region localized; fracture evaluation requires qualified radiologist review', 'status': 'Verification Needed'},
            ],
            'specialist_recommended': 'Radiologist / Orthopedic Specialist',
            'specialist_qualification': 'MBBS + MD (Radiodiagnosis) / MS (Orthopaedics)',
            'specialist_reason': 'Raw radiograph image without diagnostic text requires human radiologist interpretation.',
            'recommended_organ_3d': 'bones',
        }

    # Check for Osteoarthritis / Joint Wear
    if _has_positive_finding(txt, ['osteoarthritis', 'joint space narrowing', 'osteophyte', 'subchondral', 'sclerosis']):
        return {
            'modality': 'xray',
            'modality_display': 'Joint X-Ray (Degenerative Evaluation)',
            'condition_name': 'Osteoarthritis (Degenerative Joint Disease)',
            'affected_organ': 'bones',
            'organ_display': 'Knee / Hip Articular Bones',
            'severity': 'Moderate',
            'urgency': 'Elective specialist consultation for pain management & physical therapy',
            'primary_finding': 'Narrowing of the medial joint compartment with marginal osteophytosis and subchondral sclerosis.',
            'simple_explanation': {
                'en': 'The protective cartilage in your joint is wearing down, causing the bones to rub closer together. This leads to stiffness and pain during movement.',
                'hi': 'जोड़ों की कार्टिलेज (कुशन) घिसने से हड्डियों के बीच की दूरी कम हो गई है। इसे ऑस्टियोआर्थराइटिस कहते हैं, जिससे जोड़ों में दर्द होता है।',
                'mr': 'सांध्यामधील मऊ गादी (कार्टिलेज) झिजल्याने हाडांमधील अंतर कमी झाले आहे, यामुळे सांधेदुखी आणि चालताना त्रास संभवतो.'
            },
            'pathological_details': [
                {'region': 'Medial Joint Space', 'finding': 'Significant narrowing (Grade 2-3 change)', 'status': 'Abnormal'},
                {'region': 'Joint Margins', 'finding': 'Small marginal osteophytes present', 'status': 'Abnormal'},
                {'region': 'Subchondral Bone', 'finding': 'Mild subchondral sclerosis without cyst formation', 'status': 'Mild'},
                {'region': 'Soft Tissues', 'finding': 'No acute periarticular calcification', 'status': 'Normal'}
            ],
            'specialist_recommended': 'Orthopedic Specialist',
            'specialist_qualification': 'MBBS + MS (Orthopaedics) or DNB',
            'specialist_reason': 'Evaluation for joint preservation, targeted physiotherapy, lubricating injections, or joint management protocols.',
            'recommended_organ_3d': 'bones'
        }

    # Check for Cardiomegaly
    if _has_positive_finding(txt, ['cardiomegaly', 'enlarged heart', 'cardiac silhouette', 'pericardial']):
        return {
            'modality': 'xray',
            'modality_display': 'Chest X-Ray (CXR)',
            'condition_name': 'Cardiomegaly (Enlarged Cardiac Silhouette)',
            'affected_organ': 'heart',
            'organ_display': 'Heart & Cardiovascular Chambers',
            'severity': 'Moderate',
            'urgency': 'Cardiology evaluation and echocardiogram advised',
            'primary_finding': 'Transverse cardiac diameter enlarged relative to thoracic cage; CTR > 0.55.',
            'simple_explanation': {
                'en': 'The outline of your heart on the chest X-ray appears larger than normal. This can happen when the heart is working harder due to high blood pressure or valve issues.',
                'hi': 'छाती के एक्स-रे में दिल का आकार सामान्य से बड़ा दिख रहा है, जो उच्च रक्तचाप या हृदय पर अतिरिक्त दबाव का संकेत हो सकता है।',
                'mr': 'एक्स-रे मध्ये हृदयाचा आकार प्रमाणापेक्षा मोठा दिसत आहे. उच्च रक्तदाब किंवा हृदयावरील ताणामुळे असे होऊ शकते.'
            },
            'pathological_details': [
                {'region': 'Cardiothoracic Ratio', 'finding': '0.56 (Upper reference limit 0.50)', 'status': 'Abnormal'},
                {'region': 'Pulmonary Vasculature', 'finding': 'Mild cephalization of pulmonary veins', 'status': 'Mild'},
                {'region': 'Lung Fields', 'finding': 'Clear without acute consolidation', 'status': 'Normal'}
            ],
            'specialist_recommended': 'Cardiologist',
            'specialist_qualification': 'MBBS + MD + DM (Cardiology) or DNB (Cardiology)',
            'specialist_reason': 'Requires a 2D-Echocardiogram and ECG to assess heart chamber dimensions, pumping ejection fraction, and valve competence.',
            'recommended_organ_3d': 'heart'
        }

    # Dynamic fallback for pleural effusion, pneumothorax, tuberculosis, spondylosis, or any other finding
    dynamic_res = _analyze_unmatched_clinical_text('xray', text, filename)
    if dynamic_res:
        # When anatomy could not be identified at all for an X-ray upload, return explicit unclear-region guidance
        if resolved_region in ('general', 'uncertain') and not text.strip():
            unclear_msg = 'Unable to confidently identify the anatomical region. Please upload a clearer image or request radiologist review.'
            return {
                'modality': 'xray',
                'modality_display': 'Radiograph / X-Ray (Review Required)',
                'condition_name': unclear_msg,
                'affected_organ': 'general',
                'organ_display': 'Unclear Anatomical Region (Radiologist Review Needed)',
                'bone_part': 'general',
                'anatomical_region': 'uncertain',
                'severity': 'Verification Needed',
                'urgency': 'Qualified radiologist review recommended; upload a clearer full-frame radiograph.',
                'primary_finding': unclear_msg,
                'simple_explanation': {
                    'en': unclear_msg,
                    'hi': 'शारीरिक अंग की स्पष्ट पहचान नहीं हो पाई। कृपया अधिक स्पष्ट एक्स-रे अपलोड करें या रेडियोलॉजिस्ट से जांच कराएं।',
                    'mr': 'एक्स-रे मधील नेमका भाग खात्रीशीर ओळखता आला नाही. कृपया स्पष्ट फोटो अपलोड करा किंवा रेडिओलॉजिस्टचा सल्ला घ्या.'
                },
                'radiology_assessment': {
                    'anatomical_region': 'uncertain',
                    'image_quality': vis_quality.get('quality', 'poor'),
                    'quality_notes': vis_quality.get('issues', []),
                    'bone_alignment': 'Unable to evaluate reliably due to unclear image/landmarks',
                    'cortical_continuity': 'Indeterminate — requires radiologist evaluation',
                    'possible_fracture_lines': 'Not confirmed — automated model cannot evaluate safely',
                    'displacement': 'Indeterminate',
                    'angulation': 'Indeterminate',
                    'joint_involvement': 'Indeterminate',
                    'visible_abnormalities': 'None confirmed by automated analysis',
                    'imaging_model_configured': model_configured,
                },
                'pathological_details': [
                    {'region': 'Image Quality & Anatomy Check', 'finding': unclear_msg, 'status': 'Verification Needed'}
                ],
                'specialist_recommended': 'Radiologist / Orthopedic Specialist',
                'specialist_qualification': 'MBBS + MD (Radiodiagnosis) / MS (Orthopaedics)',
                'specialist_reason': 'Unclear or low-contrast radiograph requires direct human radiologist interpretation.',
                'recommended_organ_3d': None,
            }
        return dynamic_res

    # Normal / Baseline X-Ray
    return {
        'modality': 'xray',
        'modality_display': 'Chest Radiograph (CXR)',
        'condition_name': 'Normal Radiological Study',
        'affected_organ': 'lungs',
        'organ_display': 'Lungs & Thoracic Cavity',
        'severity': 'Normal',
        'urgency': 'Routine preventive health maintenance',
        'primary_finding': 'Bilateral lung fields clear with crisp costophrenic angles. Cardiothoracic silhouette within normal limits.',
        'simple_explanation': {
            'en': 'Your chest X-ray looks clear and healthy. No signs of infection, fluid, fractures, or heart enlargement were detected.',
            'hi': 'आपका छाती का एक्स-रे पूरी तरह सामान्य और साफ है। किसी संक्रमण या बीमारी का कोई संकेत नहीं मिला।',
            'mr': 'तुमचा छातीचा एक्स-रे पूर्णपणे सामान्य व निरोगी आहे. फुफ्फुसांमध्ये कसलाही संसर्ग किंवा दोष आढळलेला नाही.'
        },
        'pathological_details': [
            {'region': 'Bilateral Lungs', 'finding': 'Parenchyma fully aerated without consolidation', 'status': 'Normal'},
            {'region': 'Heart Silhouette', 'finding': 'CTR within normal limits (< 0.50)', 'status': 'Normal'},
            {'region': 'Pleura & Diaphragm', 'finding': 'Sharp costophrenic angles', 'status': 'Normal'},
            {'region': 'Thoracic Cage', 'finding': 'Intact osseous structures', 'status': 'Normal'}
        ],
        'specialist_recommended': 'General Physician',
        'specialist_qualification': 'MBBS or MD (General Medicine)',
        'specialist_reason': 'Routine annual check-up and overall preventive lifestyle maintenance.',
        'recommended_organ_3d': 'lungs'
    }


def analyze_mri(text: str, filename: str = "") -> Dict[str, Any]:
    """Analyzes Brain, Spine, and Musculoskeletal MRI scans."""
    txt = f"{_normalize_medical_tokens(text)} {_normalize_medical_tokens(filename)} {text.lower()}"

    # Check for Acute Stroke / Infarction (Critical)
    if _has_positive_finding(txt, ['infarct', 'ischemi', 'dwi', 'restricted diffusion', 'stroke', 'middle cerebral', 'mca']):
        return {
            'modality': 'mri',
            'modality_display': 'Brain Magnetic Resonance Imaging (MRI)',
            'condition_name': 'Acute Cerebral Ischemic Infarct (Stroke)',
            'affected_organ': 'brain',
            'organ_display': 'Brain (Cerebral Cortex)',
            'severity': 'Critical',
            'urgency': 'EMERGENCY: Immediate hospital admission to nearest Stroke / ICU Center required!',
            'primary_finding': 'Restricted diffusion with hyperintensity on DWI and corresponding ADC hypointensity indicating acute ischemic infarction.',
            'simple_explanation': {
                'en': 'The MRI reveals that a blood vessel in the brain has a blockage, reducing oxygen flow to that area. This is a medical emergency requiring rapid hospital treatment.',
                'hi': 'एमआरआई में मस्तिष्क के एक हिस्से में रक्त प्रवाह रुकने (स्ट्रोक) का संकेत है। यह एक गंभीर आपातकाल है, तुरंत नजदीकी अस्पताल पहुंचें!',
                'mr': 'मेंदूच्या एमआरआय स्कॅनमध्ये रक्ताभिसरण थांबल्यामुळे स्ट्रोक (पक्षाघात) झाल्याचे स्पष्ट होत आहे. ताबडतोब अतिदक्षता विभागात (ICU) दाखल व्हा!'
            },
            'pathological_details': [
                {'region': 'Cerebral Cortex', 'finding': 'Acute diffusion restriction with cytotoxic edema', 'status': 'Critical'},
                {'region': 'Mass Effect', 'finding': 'Mild sulcal effacement, no midline shift', 'status': 'Abnormal'},
                {'region': 'Vessels (MRA)', 'finding': 'Reduced flow signal in corresponding arterial branch', 'status': 'Abnormal'}
            ],
            'specialist_recommended': 'Neurologist / Neurosurgeon',
            'specialist_qualification': 'MBBS + MD + DM (Neurology) or MCh (Neurosurgery)',
            'specialist_reason': 'Immediate emergency antiplatelet/thrombolytic evaluation, neuroprotection, and vital monitoring to prevent tissue death.',
            'recommended_organ_3d': 'brain'
        }

    # Check for Lumbar Disc Herniation / Spine Compression
    if _has_positive_finding(txt, ['disc herniation', 'disc bulge', 'protrusion', 'extrusion', 'thecal sac', 'nerve root', 'l4-l5', 'l5-s1', 'sciatica']):
        return {
            'modality': 'mri',
            'modality_display': 'Lumbosacral Spine MRI',
            'condition_name': 'Lumbar Intervertebral Disc Herniation (Slip Disc)',
            'affected_organ': 'bones',
            'organ_display': 'Spinal Column (L4-L5 / L5-S1)',
            'bone_part': 'spine',
            'severity': 'Moderate',
            'urgency': 'Consult spine specialist / orthopedist for targeted therapy',
            'primary_finding': 'Posterocentral/paracentral disc extrusion causing indentation on the thecal sac and exiting nerve root.',
            'simple_explanation': {
                'en': 'A spinal cushioning disc has slipped or bulged backward, pressing against a nerve. This commonly causes lower back pain, numbness, or tingling traveling down the leg (sciatica).',
                'hi': 'रीढ़ की हड्डी का एक डिस्क अपनी जगह से खिसककर नस को दबा रहा है, जिससे कमर दर्द और पैरों में सुन्नपन या झनझनाहट हो सकती है।',
                'mr': 'पाठीच्या कण्यातील गादी (डिस्क) सरकल्याने मज्जातंतूवर दाब येत आहे (स्लिप डिस्क), यामुळे कंबरदुखी व पायांना मुंग्या येणे शक्य आहे.'
            },
            'pathological_details': [
                {'region': 'L4-L5 Intervertebral Level', 'finding': 'Broad-based posterior disc protrusion indenting anterior thecal sac', 'status': 'Abnormal'},
                {'region': 'Neural Foramina', 'finding': 'Bilateral moderate exiting nerve root abutment', 'status': 'Abnormal'},
                {'region': 'Spinal Canal', 'finding': 'Anteroposterior canal diameter mildly narrowed (10.5 mm)', 'status': 'Mild'},
                {'region': 'Vertebral Bodies', 'finding': 'Normal bone marrow signal without compression fracture', 'status': 'Normal'}
            ],
            'specialist_recommended': 'Orthopedic Spine Surgeon or Neurosurgeon',
            'specialist_qualification': 'MBBS + MS (Ortho) / MCh (Neuro) with Spine Specialization',
            'specialist_reason': 'Comprehensive neurological deficit evaluation, guided physiotherapy, selective nerve root blocks, or microdiscectomy.',
            'recommended_organ_3d': 'bones'
        }

    # Check for Knee Ligament / Meniscus Tear
    if _has_positive_finding(txt, ['acl', 'meniscus', 'cruciate ligament', 'knee joint']):
        return {
            'modality': 'mri',
            'modality_display': 'Musculoskeletal Knee MRI',
            'condition_name': 'Anterior Cruciate Ligament (ACL) / Meniscal Tear',
            'affected_organ': 'bones',
            'organ_display': 'Knee Articulation & Ligaments',
            'bone_part': 'knee',
            'severity': 'Moderate',
            'urgency': 'Orthopedic sports medicine consultation advised',
            'primary_finding': 'Hyperintense signal disruption along the fibers of the anterior cruciate ligament with joint effusion.',
            'simple_explanation': {
                'en': 'The MRI reveals a tear in the main stabilizing ligament or cartilage cushion in your knee, causing instability, swelling, and difficulty bending the knee.',
                'hi': 'घुटने के मुख्य लिगामेंट (एसीएल) या कुशन में चोट या आंसू (टियर) दिखा है, जिससे घुटना मुड़ने में दर्द और अस्थिरता होती है।',
                'mr': 'गुडघ्यातील मुख्य सांधा बांधून ठेवणारा स्नायू (ACL लिगामेंट) किंवा गादी फाटली आहे; गुडघ्यावर सूज आणि चालताना त्रास होऊ शकतो.'
            },
            'pathological_details': [
                {'region': 'Anterior Cruciate Ligament', 'finding': 'High-signal discontinuity indicating high-grade partial/complete tear', 'status': 'Abnormal'},
                {'region': 'Medial Meniscus', 'finding': 'Grade II intrameniscal signal alteration', 'status': 'Mild'},
                {'region': 'Joint Effusion', 'finding': 'Moderate suprapatellar joint fluid accumulation', 'status': 'Abnormal'}
            ],
            'specialist_recommended': 'Orthopedic Surgeon (Sports Medicine / Arthroscopy)',
            'specialist_qualification': 'MBBS + MS (Orthopaedics) / DNB Ortho',
            'specialist_reason': 'Clinical knee stability testing (Lachman test), arthroscopic ligament reconstruction assessment, and rehabilitation.',
            'recommended_organ_3d': 'bones'
        }

    # Adaptive clinical fallback for tumor, hemorrhage, cervical spondylosis, rotator cuff tear, or no-text film
    dynamic_res = _analyze_unmatched_clinical_text('mri', text, filename)
    if dynamic_res:
        return dynamic_res

    # Normal Brain MRI
    return {
        'modality': 'mri',
        'modality_display': 'Brain Magnetic Resonance Imaging',
        'condition_name': 'Normal Brain MRI Scan',
        'affected_organ': 'brain',
        'organ_display': 'Brain & Cranial Cavity',
        'severity': 'Normal',
        'urgency': 'Routine clinical correlation',
        'primary_finding': 'Normal grey-white matter differentiation. Ventricles and basal cisterns symmetrical and normal in size.',
        'simple_explanation': {
            'en': 'The MRI of your brain shows healthy, normal brain tissue. No stroke, hemorrhage, abnormal fluid, or structural lesions were detected.',
            'hi': 'आपका मस्तिष्क एमआरआई बिल्कुल सामान्य और स्वस्थ है। कोई गांठ, रक्तस्राव या स्ट्रोक का संकेत नहीं है।',
            'mr': 'मेंदूचा एमआरआय स्कॅन पूर्णपणे सामान्य आहे. कसलाही रक्तस्राव, गाठ किंवा सूज आढळलेली नाही.'
        },
        'pathological_details': [
            {'region': 'Cerebral Hemispheres', 'finding': 'Normal signal intensity, no focal lesions', 'status': 'Normal'},
            {'region': 'Ventricular System', 'finding': 'Midline, symmetrical, normal calibre', 'status': 'Normal'},
            {'region': 'Posterior Fossa', 'finding': 'Brainstem and cerebellum normal', 'status': 'Normal'}
        ],
        'specialist_recommended': 'General Physician / Neurologist',
        'specialist_qualification': 'MBBS or MD (General Medicine)',
        'specialist_reason': 'Periodic preventive consultation and lifestyle guidance.',
        'recommended_organ_3d': 'brain'
    }


def analyze_ct(text: str, filename: str = "") -> Dict[str, Any]:
    """Analyzes Computed Tomography (CT) scans."""
    txt = f"{_normalize_medical_tokens(text)} {_normalize_medical_tokens(filename)} {text.lower()}"

    # Acute Appendicitis
    if _has_positive_finding(txt, ['appendicitis', 'appendix', 'appendicolith', 'iliac fossa', 'fat stranding']):
        return {
            'modality': 'ct_scan',
            'modality_display': 'Contrast-Enhanced Abdominal CT (CECT)',
            'condition_name': 'Acute Suppurative Appendicitis',
            'affected_organ': 'intestines',
            'organ_display': 'Appendix & Cecal Intestinal Region',
            'severity': 'Severe',
            'urgency': 'URGENT: General surgical evaluation within hours to prevent rupture',
            'primary_finding': 'Dilated, non-compressible appendix (> 8 mm outer diameter) with marked peri-cecal fat stranding and wall hyperenhancement.',
            'simple_explanation': {
                'en': 'Your appendix is inflamed, swollen, and infected. This causes severe lower right abdominal pain, vomiting, and fever. Urgent surgery is usually required to prevent bursting.',
                'hi': 'अपेंडिक्स में गंभीर सूजन और संक्रमण (अपेंडिसाइटिस) है। इससे पेट के निचले दाएं हिस्से में तेज दर्द होता है। तुरंत सर्जन से मिलें।',
                'mr': 'अपेंडिक्सला तीव्र सूज व संसर्ग झाला आहे. यामुळे पोटाच्या उजव्या बाजूला तीव्र वेदना होतात; तातडीने शस्त्रक्रियेची गरज भासू शकते.'
            },
            'pathological_details': [
                {'region': 'Vermiform Appendix', 'finding': 'Diameter 9.8 mm, mucosal hyperenhancement', 'status': 'Abnormal'},
                {'region': 'Periappendiceal Tissue', 'finding': 'Prominent mesenteric fat stranding and localized fluid', 'status': 'Abnormal'},
                {'region': 'Bowel Perforation', 'finding': 'No extraluminal air or abscess pocket seen', 'status': 'Normal'}
            ],
            'specialist_recommended': 'General & Laparoscopic Surgeon',
            'specialist_qualification': 'MBBS + MS (General Surgery) or DNB Surgery',
            'specialist_reason': 'Urgent laparoscopic appendectomy consultation to avert free perforation and peritonitis.',
            'recommended_organ_3d': 'intestines'
        }

    # Renal / Ureteric Calculus (Kidney Stones)
    if _has_positive_finding(txt, ['calculus', 'stone', 'nephrolithiasis', 'ureter', 'hydronephrosis', 'caliectasis']):
        return {
            'modality': 'ct_scan',
            'modality_display': 'Non-Contrast CT Kidney-Ureter-Bladder (NCCT KUB)',
            'condition_name': 'Obstructive Ureteric / Renal Calculus (Kidney Stone)',
            'affected_organ': 'kidneys',
            'organ_display': 'Kidneys & Ureteric Urinary System',
            'severity': 'Moderate',
            'urgency': 'Consult Urologist for stone localization & pain relief',
            'primary_finding': 'Radio-dense hyperdense calculus visualized in proximal/mid ureter causing upstream pelvicalyceal dilatation.',
            'simple_explanation': {
                'en': 'A kidney stone has formed and is blocking the tube connecting your kidney to your bladder, causing sharp flank/back pain and urine blockage.',
                'hi': 'गुर्दे (किडनी) में पथरी बनी है जो मूत्र नली में रुकावट पैदा कर रही है, जिससे कमर और पेट में असहनीय दर्द हो सकता है।',
                'mr': 'मूत्रपिंडात (किडनी) खडा (स्टोन) तयार झाला असून तो मूत्रमार्गात अडथळा आणत आहे, यामुळे तीव्र पोटदुखी व कंबरदुखी संभवते.'
            },
            'pathological_details': [
                {'region': 'Right/Left Ureter', 'finding': 'Hyperdense focus measuring ~6.5 mm (approx 850 HU)', 'status': 'Abnormal'},
                {'region': 'Renal Pelvis', 'finding': 'Moderate hydronephrosis with caliceal blunting', 'status': 'Abnormal'},
                {'region': 'Contralateral Kidney', 'finding': 'Normal cortical thickness, no calculi', 'status': 'Normal'}
            ],
            'specialist_recommended': 'Urologist / Nephrologist',
            'specialist_qualification': 'MBBS + MS + MCh (Urology) or DNB Urology',
            'specialist_reason': 'Evaluation for medical expulsive therapy, shockwave lithotripsy (ESWL), or ureteroscopic laser extraction.',
            'recommended_organ_3d': 'kidneys'
        }

    # Adaptive clinical fallback for brain bleed, PE, pancreatitis, cholecystitis, lung mass, or no-text film
    dynamic_res = _analyze_unmatched_clinical_text('ct_scan', text, filename)
    if dynamic_res:
        return dynamic_res

    # Default CT
    return {
        'modality': 'ct_scan',
        'modality_display': 'Computed Tomography (CT)',
        'condition_name': 'Normal Diagnostic CT Evaluation',
        'affected_organ': 'stomach',
        'organ_display': 'Abdominal & Visceral Organs',
        'severity': 'Normal',
        'urgency': 'Routine clinical correlation',
        'primary_finding': 'Solid organs (liver, spleen, pancreas, kidneys) demonstrate normal CT density and enhancement without focal masses.',
        'simple_explanation': {
            'en': 'The CT scan shows your internal organs are positioned normally with no abnormal growths, stones, or inflammation.',
            'hi': 'सीटी स्कैन में सभी आंतरिक अंग पूरी तरह सामान्य, स्वस्थ और सुरक्षित पाए गए हैं।',
            'mr': 'सीटी स्कॅनमध्ये शरीराचे सर्व अंतर्गत अवयव पूर्णपणे निरोगी आणि सामान्य असल्याचे आढळले आहे.'
        },
        'pathological_details': [
            {'region': 'Parenchymal Organs', 'finding': 'Homogeneous attenuation throughout', 'status': 'Normal'},
            {'region': 'Lymph Nodes', 'finding': 'No retroperitoneal adenopathy', 'status': 'Normal'},
            {'region': 'Peritoneal Space', 'finding': 'No free fluid or collection', 'status': 'Normal'}
        ],
        'specialist_recommended': 'General Physician',
        'specialist_qualification': 'MBBS or MD (General Medicine)',
        'specialist_reason': 'General health monitoring and wellness advice.',
        'recommended_organ_3d': 'stomach'
    }


def analyze_ultrasound(text: str, filename: str = "") -> Dict[str, Any]:
    """Analyzes Abdominal and Pelvic Ultrasound (USG) reports."""
    txt = f"{_normalize_medical_tokens(text)} {_normalize_medical_tokens(filename)} {text.lower()}"

    # Fatty Liver (Hepatic Steatosis)
    if _has_positive_finding(txt, ['fatty liver', 'steatosis', 'hepatic echogenicity', 'hepatomegaly']):
        grade = 'Grade 2' if 'grade 2' in txt or 'grade ii' in txt else 'Grade 1'
        severity = 'Moderate' if grade == 'Grade 2' else 'Mild'
        return {
            'modality': 'ultrasound',
            'modality_display': 'Abdominal Ultrasound (USG)',
            'condition_name': f'Hepatic Steatosis ({grade} Fatty Liver)',
            'affected_organ': 'liver',
            'organ_display': 'Liver (Hepatic Parenchyma)',
            'severity': severity,
            'urgency': 'Gastroenterology / Lifestyle consultation recommended',
            'primary_finding': f'Diffuse increase in hepatic parenchymal echogenicity with deep acoustic beam attenuation ({grade}).',
            'simple_explanation': {
                'en': 'Extra fat has accumulated inside your liver cells. In its early stages, this can be completely reversed through healthy diet, exercise, and avoiding alcohol or processed sugars.',
                'hi': 'लिवर की कोशिकाओं में अतिरिक्त चर्बी (फैट) जमा हो गई है। सही खान-पान, व्यायाम और मीठा कम करके इसे पूरी तरह ठीक किया जा सकता है।',
                'mr': 'लिव्हरच्या पेशींमध्ये अतिरिक्त चरबी साचली आहे (फॅटी लिव्हर). योग्य आहार, नियमित व्यायाम व वजनावर नियंत्रण ठेवून हा आजार पूर्णपणे बरा करता येतो.'
            },
            'pathological_details': [
                {'region': 'Liver Size', 'finding': 'Mildly enlarged liver span (~15.8 cm, hepatomegaly)', 'status': 'Mild'},
                {'region': 'Hepatic Parenchyma', 'finding': 'Diffusely increased bright echoes with posterior attenuation', 'status': 'Abnormal'},
                {'region': 'Intrahepatic Ducts', 'finding': 'No biliary dilatation seen', 'status': 'Normal'},
                {'region': 'Portal Vein', 'finding': 'Normal calibre and hepatopetal flow', 'status': 'Normal'}
            ],
            'specialist_recommended': 'Gastroenterologist / Hepatologist',
            'specialist_qualification': 'MBBS + MD + DM (Gastroenterology) or DNB',
            'specialist_reason': 'Assessment of liver enzymes (ALT/AST), dietary modification counseling, and metabolic risk factor management.',
            'recommended_organ_3d': 'liver'
        }

    # Gallstones (Cholelithiasis)
    if _has_positive_finding(txt, ['cholelithiasis', 'gall stone', 'gallbladder stone', 'gallstones', 'acoustic shadow']):
        return {
            'modality': 'ultrasound',
            'modality_display': 'Hepatobiliary Ultrasound (USG)',
            'condition_name': 'Cholelithiasis (Gallbladder Stones)',
            'affected_organ': 'liver',
            'organ_display': 'Gallbladder & Biliary Tree',
            'severity': 'Moderate',
            'urgency': 'Consult general surgeon for symptomatic evaluation',
            'primary_finding': 'Intraluminal echogenic foci visualized within the gallbladder lumen casting prominent posterior acoustic shadowing.',
            'simple_explanation': {
                'en': 'Solid crystalline stones have formed in your gallbladder. If they block bile drainage, they cause severe right upper abdominal pain after oily meals.',
                'hi': 'पित्ताशय (गॉलब्लेडर) में पथरी पाई गई है। तला-भुना खाने के बाद पेट के ऊपरी हिस्से में दर्द हो सकता है।',
                'mr': 'पित्ताशयामध्ये (Gallbladder) खडे झाले आहेत (पित्ताशयातील खडे). तेलकट अन्न खाल्यानंतर पोटात कळा येणे संभवते.'
            },
            'pathological_details': [
                {'region': 'Gallbladder Lumen', 'finding': 'Multiple mobile echogenic calculi largest measuring 11 mm', 'status': 'Abnormal'},
                {'region': 'Gallbladder Wall', 'finding': 'Normal thickness (< 3 mm), no acute pericholecystic fluid', 'status': 'Normal'},
                {'region': 'Common Bile Duct', 'finding': 'Normal diameter (4.2 mm) without choledocholithiasis', 'status': 'Normal'}
            ],
            'specialist_recommended': 'General & Laparoscopic Surgeon',
            'specialist_qualification': 'MBBS + MS (General Surgery)',
            'specialist_reason': 'Evaluation for elective laparoscopic cholecystectomy or symptomatic medical observation.',
            'recommended_organ_3d': 'liver'
        }

    # Renal Calculi / Hydronephrosis on Ultrasound
    if _has_positive_finding(txt, ['renal calculus', 'kidney stone', 'nephrolithiasis', 'hydronephrosis', 'ureteric calculus', 'renal stone']):
        return {
            'modality': 'ultrasound',
            'modality_display': 'Renal & Pelvis Ultrasound (USG KUB)',
            'condition_name': 'Renal Calculus / Hydronephrosis (Kidney Stone)',
            'affected_organ': 'kidneys',
            'organ_display': 'Kidneys & Urinary Tract',
            'severity': 'Moderate',
            'urgency': 'Urology / Nephrology consultation advised for stone clearance',
            'primary_finding': 'Echogenic renal calculus with posterior acoustic shadowing and mild-to-moderate pelvicalyceal fullness.',
            'simple_explanation': {
                'en': 'The ultrasound detected a kidney stone or urine back-pressure in the kidney. Increasing water intake and seeing a urologist/nephrologist is advised.',
                'hi': 'अल्ट्रासाउंड में गुर्दे (किडनी) की पथरी या मूत्र नली में सूजन दिखी है। खूब पानी पिएं और यूरोलॉजिस्ट से मिलें।',
                'mr': 'सोनोग्राफीमध्ये मूत्रपिंडात (किडनी) मुतखडा किंवा लघवी साचल्याचे आढळले आहे; भरपूर पाणी प्या व डॉक्टरांचा सल्ला घ्या.'
            },
            'pathological_details': [
                {'region': 'Renal Parenchyma', 'finding': 'Echogenic calculus casting acoustic shadow', 'status': 'Abnormal'},
                {'region': 'Collecting System', 'finding': 'Mild-to-moderate hydronephrosis', 'status': 'Abnormal'}
            ],
            'specialist_recommended': 'Urologist / Nephrologist',
            'specialist_qualification': 'MBBS + MS + MCh (Urology) / DM (Nephrology)',
            'specialist_reason': 'Stone sizing, medical expulsive therapy, and preservation of kidney drainage.',
            'recommended_organ_3d': 'kidneys'
        }

    # Adaptive clinical fallback for appendicitis, ovarian cyst, PCOS, thyroid nodule, ascites, or no-text film
    dynamic_res = _analyze_unmatched_clinical_text('ultrasound', text, filename)
    if dynamic_res:
        return dynamic_res

    # Default USG
    return {
        'modality': 'ultrasound',
        'modality_display': 'Abdominopelvic Ultrasound',
        'condition_name': 'Normal Abdominal Sonogram',
        'affected_organ': 'liver',
        'organ_display': 'Abdominal Cavity',
        'severity': 'Normal',
        'urgency': 'Routine health maintenance',
        'primary_finding': 'All abdominal viscera (liver, kidneys, spleen, pancreas, urinary bladder) within normal size and echotexture.',
        'simple_explanation': {
            'en': 'Your ultrasound scan looks completely normal. No stones, cysts, fatty changes, or fluid collections were seen.',
            'hi': 'सोनोग्राफी (अल्ट्रासाउंड) में पेट के सभी अंग पूरी तरह स्वस्थ और सामान्य पाए गए हैं।',
            'mr': 'सोनोग्राफी तपासणीत पोटातील सर्व अवयव पूर्णपणे निरोगी आणि व्यवस्थित आढळले आहेत.'
        },
        'pathological_details': [
            {'region': 'Liver & Gallbladder', 'finding': 'Normal echogenicity and wall thickness', 'status': 'Normal'},
            {'region': 'Bilateral Kidneys', 'finding': 'Normal cortical thickness, no stones', 'status': 'Normal'},
            {'region': 'Pelvic Organs', 'finding': 'No free fluid in pouch of Douglas', 'status': 'Normal'}
        ],
        'specialist_recommended': 'General Physician',
        'specialist_qualification': 'MBBS or MD (General Medicine)',
        'specialist_reason': 'Routine health check-up and balanced lifestyle maintenance.',
        'recommended_organ_3d': 'liver'
    }


def analyze_ecg(text: str, filename: str = "") -> Dict[str, Any]:
    """Analyzes Electrocardiogram (ECG / EKG) reports and rhythm strips."""
    txt = f"{_normalize_medical_tokens(text)} {_normalize_medical_tokens(filename)} {text.lower()}"

    # Acute STEMI / Myocardial Infarction (Critical Emergency)
    if _has_positive_finding(txt, ['st elevation', 'stemi', 'hyperacute', 'myocardial infarction', 'anterior wall', 'inferior wall']):
        return {
            'modality': 'ecg',
            'modality_display': '12-Lead Electrocardiogram (ECG)',
            'condition_name': 'Acute ST-Elevation Myocardial Infarction (Heart Attack)',
            'affected_organ': 'heart',
            'organ_display': 'Heart (Coronary Circulation)',
            'severity': 'Critical',
            'urgency': 'CRITICAL EMERGENCY: Call 108 immediately! Rush to nearest Cath Lab / Cardiac ICU!',
            'primary_finding': 'Significant convex ST-segment elevation (> 2 mm) with reciprocal ST depression indicating acute transmural myocardial ischemia.',
            'simple_explanation': {
                'en': 'The ECG shows a critical lack of blood flow and oxygen to your heart muscle (Heart Attack). This requires immediate emergency hospitalization and clot-busting or stent treatment within minutes!',
                'hi': 'ईसीजी में दिल के दौरे (हार्ट अटैक) का स्पष्ट संकेत है! यह जानलेवा स्थिति है, तुरंत 108 पर एम्बुलेंस बुलाएं और कार्डियक अस्पताल पहुंचें!',
                'mr': 'ईसीजी तपासणीत तीव्र हृदयविकाराचा झटका (Heart Attack) स्पष्टपणे दिसत आहे. एका क्षणाचाही विलंब न करता ताबडतोब 108 वर फोन करून रुग्णालयात दाखल व्हा!'
            },
            'pathological_details': [
                {'region': 'ST-T Segments', 'finding': 'Significant elevation in V1-V4 with reciprocal depression in II, III, aVF', 'status': 'Critical'},
                {'region': 'Heart Rate', 'finding': 'Sinus tachycardia (108 bpm)', 'status': 'Abnormal'},
                {'region': 'Rhythm', 'finding': 'Acute transmural ischemic pattern', 'status': 'Critical'}
            ],
            'specialist_recommended': 'Interventional Cardiologist',
            'specialist_qualification': 'MBBS + MD + DM (Cardiology) / FACC',
            'specialist_reason': 'Emergency primary percutaneous coronary intervention (angioplasty / stenting) or thrombolytic therapy.',
            'recommended_organ_3d': 'heart'
        }

    # Cardiac Arrhythmia / Atrial Fibrillation
    if _has_positive_finding(txt, ['atrial fibrillation', 'afib', 'arrhythmia', 'irregularly irregular', 'absent p waves', 'fibrillatory']):
        return {
            'modality': 'ecg',
            'modality_display': '12-Lead Electrocardiogram (ECG)',
            'condition_name': 'Atrial Fibrillation (Cardiac Arrhythmia)',
            'affected_organ': 'heart',
            'organ_display': 'Heart (Atrial Chambers)',
            'severity': 'Severe',
            'urgency': 'Urgent cardiology evaluation for stroke risk reduction',
            'primary_finding': 'Irregularly irregular R-R intervals with absent P waves and fine baseline fibrillatory waves.',
            'simple_explanation': {
                'en': 'Your heart is beating with an irregular and often fast rhythm. This can cause palpitations and increases the risk of blood clots traveling to the brain.',
                'hi': 'दिल की धड़कन की लय अनियमित (अतालता) हो गई है। इससे दिल तेजी से धड़कता है और खून का थक्का जमने का खतरा बढ़ जाता है।',
                'mr': 'हृदयाचे ठोके अनियमित पडत आहेत (Atrial Fibrillation). यामुळे छातीत धडधड होणे व रक्ताची गाठ तयार होण्याचा धोका वाढतो.'
            },
            'pathological_details': [
                {'region': 'P Waves', 'finding': 'Absent, replaced by fibrillatory waves', 'status': 'Abnormal'},
                {'region': 'R-R Intervals', 'finding': 'Completely irregular rhythm', 'status': 'Abnormal'},
                {'region': 'Ventricular Response', 'finding': 'Controlled rate (~88 bpm)', 'status': 'Mild'}
            ],
            'specialist_recommended': 'Cardiologist / Electrophysiologist',
            'specialist_qualification': 'MBBS + MD + DM (Cardiology)',
            'specialist_reason': 'Rate/rhythm control medications, echocardiogram to rule out atrial clot, and anticoagulation therapy.',
            'recommended_organ_3d': 'heart'
        }

    # Adaptive clinical fallback for LBBB, RBBB, bradycardia, tachycardia, LVH, T-wave inversion, or no-text strip
    dynamic_res = _analyze_unmatched_clinical_text('ecg', text, filename)
    if dynamic_res:
        return dynamic_res

    # Normal Sinus Rhythm
    return {
        'modality': 'ecg',
        'modality_display': '12-Lead Electrocardiogram (ECG)',
        'condition_name': 'Normal Sinus Rhythm',
        'affected_organ': 'heart',
        'organ_display': 'Heart (Electrical Conduction)',
        'severity': 'Normal',
        'urgency': 'Routine preventive cardiovascular health',
        'primary_finding': 'Regular sinus rhythm with normal P-wave morphology, PR interval (150 ms), narrow QRS complex (82 ms), and normal repolarization.',
        'simple_explanation': {
            'en': 'Your ECG is completely normal. The heart is beating at a healthy, steady pace with normal electrical conduction.',
            'hi': 'आपका ईसीजी बिल्कुल सामान्य है। दिल की धड़कन और बिजली का प्रवाह पूरी तरह स्वस्थ है।',
            'mr': 'तुमचा ईसीजी पूर्णपणे सामान्य आहे. हृदयाचे ठोके आणि रक्ताभिसरणाची गती अत्यंत निरोगी आहे.'
        },
        'pathological_details': [
            {'region': 'Heart Rate', 'finding': '72 bpm (Normal 60-100 bpm)', 'status': 'Normal'},
            {'region': 'PR Interval', 'finding': '152 ms (Normal 120-200 ms)', 'status': 'Normal'},
            {'region': 'QRS Duration', 'finding': '84 ms (Normal < 100 ms)', 'status': 'Normal'},
            {'region': 'ST-T Waves', 'finding': 'Isoelectric ST segment without T-wave inversion', 'status': 'Normal'}
        ],
        'specialist_recommended': 'General Physician',
        'specialist_qualification': 'MBBS or MD (General Medicine)',
        'specialist_reason': 'Routine wellness monitoring and cardiovascular fitness.',
        'recommended_organ_3d': 'heart'
    }


def build_comprehensive_biomarker_explanation(
    affected_organ: str,
    condition_name: str,
    abnormal_parameters: List[Dict[str, Any]],
    all_parameters: List[Dict[str, Any]],
    specialist: str,
    severity: str
) -> Tuple[Dict[str, str], Dict[str, Any], str]:
    """
    Constructs an easy, thorough, multi-section clinical explanation (NOT a one-line string).
    Breaks down bodily mechanisms with physical analogies, patient values vs safe ranges,
    physical symptoms to monitor, wholesome local nutrition (foods to eat vs avoid),
    daily lifestyle/hydration targets, and empowered questions to ask the doctor.
    Supports English, Hindi, and Marathi.
    """
    total_count = len(all_parameters)
    abnormal_count = len(abnormal_parameters)

    # CASE 1: No biomarkers detected (e.g. image uploaded without OCR or blank text)
    if total_count == 0:
        ocr_status = "manual_verification_required"
        overview_en = (
            "We have received your medical report document. Because automated local image text extraction was unable "
            "to parse the exact numeric values from this photo, please enter or confirm your key test numbers "
            "(such as Calcium, Blood Sugar, Creatinine, or Hemoglobin) in the Quick Biomarker Entry form below.\n\n"
            "Once entered, you will immediately see your exact 3D anatomical organ twin highlighting the localized body part "
            "along with a comprehensive specialist breakdown."
        )
        overview_hi = (
            "आपकी मेडिकल रिपोर्ट प्राप्त हो गई है। फोटो से स्वचालित रूप से संख्याओं को पढ़ने में समस्या आई है। "
            "कृपया नीचे दिए गए क्विक एंट्री फॉर्म में अपने मुख्य टेस्ट मान (जैसे कैल्शियम, ब्लड शुगर, क्रिएटिनिन, या हीमोग्लोबिन) दर्ज करें।\n\n"
            "दर्ज करते ही आपको तुरंत 3D शरीर मॉडल और विस्तृत डॉक्टर सलाह मिल जाएगी।"
        )
        overview_mr = (
            "तुमची वैद्यकीय रिपोर्ट प्राप्त झाली आहे. फोटोमधील आकडे स्वयंचलितपणे वाचता आले नाहीत. "
            "3D शरीराचा अचूक नकाशा आणि सविस्तर डॉक्टरी मार्गदर्शन मिळवण्यासाठी कृपया खालील क्विक एंट्री फॉर्ममध्ये "
            "तुमच्या चाचणीचे आकडे (उदा. कॅल्शियम, शुगर, क्रिएटिनिन, हिमोग्लोबिन) नोंदवा."
        )

        simple_exp = {
            'en': overview_en,
            'hi': overview_hi,
            'mr': overview_mr
        }

        comprehensive = {
            'en': {
                'status': 'verification_needed',
                'overview': overview_en,
                'organ_analogy': 'Your biological twin requires verified biomarker numbers to calibrate 3D organ physiology.',
                'what_happened': 'Document uploaded; waiting for patient verification of biomarker values.',
                'abnormal_findings': [],
                'symptoms': ['Please enter your lab values to generate a personalized symptom checklist.'],
                'foods_to_eat': ['Whole grains, seasonal fruits, fresh vegetables, and 2.5L clean water daily.'],
                'foods_to_avoid': ['Ultra-processed junk food, excessive refined sugars, and high-sodium packaged snacks.'],
                'lifestyle_routine': ['Stay hydrated with 2.5 to 3 liters of water daily.', 'Walk for 30 minutes every day.'],
                'doctor_questions': [
                    'What routine annual tests are recommended for my age group?',
                    'Are my previous test results stable?',
                    'Should I begin any preventative vitamin supplementation?'
                ]
            },
            'hi': {
                'status': 'verification_needed',
                'overview': overview_hi,
                'organ_analogy': '3D शरीर मॉडल को सक्रिय करने के लिए आपकी जांच रिपोर्ट के सही मान आवश्यक हैं।',
                'what_happened': 'दस्तावेज़ प्राप्त हुआ; मापदंडों की पुष्टि की प्रतीक्षा है।',
                'abnormal_findings': [],
                'symptoms': ['कृपया लक्षण सूची प्राप्त करने के लिए अपनी टेस्ट वैल्यू दर्ज करें।'],
                'foods_to_eat': ['साबुत अनाज, ताजे मौसमी फल, हरी सब्जियां और पर्याप्त पानी।'],
                'foods_to_avoid': ['तली-भुनी चीजें, अत्यधिक चीनी और पैकेज्ड नमकीन स्नैक्स।'],
                'lifestyle_routine': ['रोजाना 2.5 से 3 लीटर पानी पिएं।', 'रोजाना 30 मिनट टहलें।'],
                'doctor_questions': [
                    'मेरी उम्र के अनुसार कौन से वार्षिक टेस्ट जरूरी हैं?',
                    'क्या मुझे कोई विटामिन सप्लीमेंट लेना चाहिए?'
                ]
            },
            'mr': {
                'status': 'verification_needed',
                'overview': overview_mr,
                'organ_analogy': '3D शरीराचा नकाशा अचूक दिसण्यासाठी चाचणीतील योग्य आकडे आवश्यक आहेत.',
                'what_happened': 'रिपोर्ट प्राप्त झाली; तपासणी घटक नोंदीची प्रतीक्षा आहे.',
                'abnormal_findings': [],
                'symptoms': ['वैयक्तिक लक्षणे जाणून घेण्यासाठी कृपया तपासणी घटक नोंदवा.'],
                'foods_to_eat': ['धान्ये, ताजी फळे, हिरव्या पालेभाज्या आणि भरपूर पाणी.'],
                'foods_to_avoid': ['तळलेले पदार्थ, जास्त साखर आणि जंक फूड.'],
                'lifestyle_routine': ['दररोज २.५ ते ३ लिटर पाणी प्या.', 'रोज ३० मिनिटे वेगाने चाला.'],
                'doctor_questions': [
                    'माझ्या वयानुसार कोणत्या नियमित तपासण्या कराव्यात?',
                    'मला व्हिटॅमिनची औषधे घेण्याची गरज आहे का?'
                ]
            }
        }
        return simple_exp, comprehensive, ocr_status

    # CASE 2: All parameters are normal
    if abnormal_count == 0:
        ocr_status = "success"
        overview_en = (
            f"Great news! All {total_count} evaluated clinical biomarkers are within healthy, optimal physiological reference intervals.\n\n"
            "Your organ systems are currently functioning in harmonious metabolic balance. To sustain this optimal health profile, "
            "continue your balanced whole-foods nutrition, maintain daily hydration, and engage in regular physical activity."
        )
        overview_hi = (
            f"शुभ समाचार! जांच किए गए सभी {total_count} रक्त मापदंड पूरी तरह सामान्य और सुरक्षित सीमा के भीतर हैं।\n\n"
            "आपके शरीर के सभी अंग स्वस्थ और संतुलित तरीके से काम कर रहे हैं। इस अच्छे स्वास्थ्य को बनाए रखने के लिए संतुलित आहार, "
            "नियमित व्यायाम और पर्याप्त पानी का सेवन जारी रखें।"
        )
        overview_mr = (
            f"आनंदाची बातमी! तपासणी केलेले सर्व {total_count} घटक सुरक्षित आणि निरोगी मर्यादेत आहेत.\n\n"
            "तुमचे सर्व अवयव अत्यंत सुस्थितीत कार्य करत आहेत. हे उत्तम आरोग्य टिकवून ठेवण्यासाठी सकस आहार, "
            "नियमित व्यायाम आणि भरपूर पाण्याचे सेवन सुरू ठेवा."
        )

        simple_exp = {
            'en': overview_en,
            'hi': overview_hi,
            'mr': overview_mr
        }

        comprehensive = {
            'en': {
                'status': 'optimal',
                'overview': overview_en,
                'organ_analogy': 'Your biological systems are operating like a well-tuned engine with optimal fluid and fuel regulation.',
                'what_happened': f'All {total_count} biomarkers evaluated are within normal clinical intervals.',
                'abnormal_findings': [],
                'symptoms': ['No pathological variances detected. Maintain general wellness and vitality.'],
                'foods_to_eat': [
                    'Fresh seasonal fruits (apples, papayas, citrus)',
                    'High-fiber vegetables and whole lentils/sprouts',
                    'Nuts and seeds (almonds, walnuts, flaxseeds)',
                    'Adequate clean hydration (2.5 to 3 liters daily)'
                ],
                'foods_to_avoid': [
                    'Excessive refined white sugar and sweetened beverages',
                    'Trans fats, reheated cooking oils, and deep-fried fast foods',
                    'High-sodium packaged snacks and processed foods'
                ],
                'lifestyle_routine': [
                    'Hydration: Drink 2.5 to 3 liters of water throughout the day.',
                    'Exercise: 30 to 45 minutes of brisk walking or aerobic movement 5 days a week.',
                    'Sleep: 7 to 8 hours of consistent, restorative sleep every night.',
                    'Routine Check: Repeat preventive annual health profiling in 12 months.'
                ],
                'doctor_questions': [
                    'Are there any specific lifestyle modifications recommended for my age group?',
                    'When should my next routine preventative health checkup take place?',
                    'Are my vaccine boosters and wellness screenings up to date?'
                ]
            },
            'hi': {
                'status': 'optimal',
                'overview': overview_hi,
                'organ_analogy': 'आपका शरीर एक अच्छी तरह से काम करने वाले सुचारु तंत्र की तरह पूरी तरह स्वस्थ है।',
                'what_happened': f'जांच किए गए सभी {total_count} मापदंड सामान्य सीमा में हैं।',
                'abnormal_findings': [],
                'symptoms': ['कोई बीमारी का संकेत नहीं। ऊर्जा और ताजगी बनाए रखें।'],
                'foods_to_eat': ['ताजे मौसमी फल', 'हरी पत्तेदार सब्जियां और दालें', 'बादाम और अखरोट', 'रोज 2.5-3 लीटर पानी'],
                'foods_to_avoid': ['अधिक चीनी व कोल्ड ड्रिंक्स', 'तला-भुना खाना और जंक फूड', 'अत्यधिक नमक वाले स्नैक्स'],
                'lifestyle_routine': [
                    'पानी: रोजाना 2.5 से 3 लीटर पानी पिएं।',
                    'व्यायाम: हफ्ते में 5 दिन 30-45 मिनट तेज गति से टहलें।',
                    'नींद: 7-8 घंटे की गहरी नींद लें।',
                    'वार्षिक जांच: अगले 12 महीनों में नियमित चेकअप कराएं।'
                ],
                'doctor_questions': [
                    'क्या मुझे वर्तमान आहार में कोई बदलाव करने की जरूरत है?',
                    'मुझे अगली नियमित जांच कब करानी चाहिए?'
                ]
            },
            'mr': {
                'status': 'optimal',
                'overview': overview_mr,
                'organ_analogy': 'तुमचे शरीर एका उत्तम व निरोगी यंत्रणेसारखे संतुलितपणे कार्य करत आहे.',
                'what_happened': f'तपासणीतील सर्व {total_count} घटक सुरक्षित मर्यादेत आहेत.',
                'abnormal_findings': [],
                'symptoms': ['कोणताही दोष आढळलेला नाही. आरोग्य उत्तम आहे.'],
                'foods_to_eat': ['ताजी फळे व पालेभाज्या', 'कडधान्ये व डाळी', 'बदाम आणि अक्रोड', 'दररोज २.५-३ लिटर पाणी'],
                'foods_to_avoid': ['जास्त साखर व गोड पदार्थ', 'तळलेले व तेलकट अन्न', 'खारट पदार्थ व वेफर्स'],
                'lifestyle_routine': [
                    'पाणी: दररोज २.५ ते ३ लिटर पाणी प्या.',
                    'व्यायाम: रोज ३० ते ४५ मिनिटे वेगाने चाला.',
                    'झोप: ७ ते ८ तास शांत झोप घ्या.',
                    'वार्षिक तपासणी: पुढील वर्षी पुन्हा नियमित तपासणी करा.'
                ],
                'doctor_questions': [
                    'माझे आरोग्य उत्तम राहण्यासाठी आहारात काही विशेष बदल करावेत का?',
                    'पुढील वार्षिक तपासणी कधी करावी?'
                ]
            }
        }
        return simple_exp, comprehensive, ocr_status

    # CASE 3: Abnormal parameters detected - Build rich organ-specific clinical deep-dive
    ocr_status = "success"

    # Clinical Organ Content Library
    ORGAN_KNOWLEDGE = {
        'bones': {
            'organ_name': {'en': 'Skeletal System (Bones & Joints)', 'hi': 'कंकाल तंत्र (हड्डियां व जोड़)', 'mr': 'हाडे व सांगाडा (अस्थी संस्था)'},
            'analogy': {
                'en': 'Think of your skeleton as the living steel-and-concrete foundation of a skyscraper. Bones are not dry calcium stones—they are dynamic, honeycomb living matrices that constantly break down old bone and build fresh bone using Calcium, Phosphorus, and Vitamin D3 as the essential bricks and mortar.',
                'hi': 'अपनी हड्डियों को किसी इमारत की मजबूत नींव की तरह समझें। हड्डियां कोई बेजान ढांचा नहीं हैं, बल्कि यह जीवित कोशिकाएं हैं जो लगातार नई हड्डी बनाती हैं। कैल्शियम, फॉस्फोरस और विटामिन D3 इस ढांचे की ईंट और सीमेंट की तरह काम करते हैं।',
                'mr': 'आपली हाडे म्हणजे शरीराचा जिवंत पाया आणि सांगाडा आहे. हाडे निर्जीव नसून ती सतत जुनी झीज भरून काढून नवीन पेशी तयार करत असतात. कॅल्शियम, फॉस्फरस आणि व्हिटॅमिन D3 हे या हाडांच्या रचनेचे मुख्य घटक (विटा व सिमेंट) आहेत.'
            },
            'mechanism': {
                'en': 'Your blood tests show an imbalance in your skeletal mineral markers (such as Calcium, Vitamin D3, or Alkaline Phosphatase). When circulating calcium is low or bone turnover enzyme (ALP) is altered, the body is forced to "borrow" calcium from your bones to maintain blood levels, which gradually thins out your bone density (osteopenia/osteoporosis risk) and strains your joints.',
                'hi': 'आपकी जांच में हड्डियों के प्रमुख खनिजों (जैसे कैल्शियम, विटामिन D3, या अल्कलाइन फॉस्फेटेस) में असंतुलन मिला है। जब खून में कैल्शियम कम होता है, तो शरीर हड्डियों से कैल्शियम खींचने लगता है। इससे हड्डियां धीरे-धीरे कमजोर व भुरभुरी होने लगती हैं और जोड़ों में दर्द बढ़ता है।',
                'mr': 'तपासणीत हाडांच्या खनिजांमध्ये (कॅल्शियम, व्हिटॅमिन D3, किंवा अल्कलाईन फॉस्फेटेस) असंतुलन आढळले आहे. रक्तात कॅल्शियम कमी पडल्यास शरीर हाडांमधून कॅल्शियम शोषू लागते, ज्यामुळे हाडांची घनता कमी होऊन ती ठिसूळ होतात आणि सांधेदुखी उद्भवते.'
            },
            'symptoms': {
                'en': [
                    'Aching bones, lower back stiffness, or persistent joint discomfort',
                    'Sudden muscle twitches, tingling sensations, or nocturnal leg cramps',
                    'General tiredness, low physical stamina, and muscle weakness',
                    'Weak, fragile, or easily brittle fingernails',
                    'Difficulty climbing stairs or standing comfortably for long durations'
                ],
                'hi': [
                    'हड्डियों और जोड़ों में दर्द या कमर में लगातार अकड़न',
                    'मांसपेशियों में खिंचाव, ऐंठन या रात में पैरों में क्रैम्प',
                    'कमजोरी, जल्दी थकान होना और चलने-फिरने में दर्द',
                    'नाखूनों का कमजोर होकर जल्दी टूटना',
                    'सीढ़ियां चढ़ने में परेशानी या घुटनों में कमजोरी'
                ],
                'mr': [
                    'हाडे आणि सांध्यांमध्ये सतत दुखणे किंवा कंबरदुखी',
                    'स्नायूंना मुंग्या येणे किंवा रात्री पायात गोळे येणे (क्रॅम्प्स)',
                    'सतत थकवा आणि स्नायूंमधील ताकद कमी होणे',
                    'नखे ठिसूळ होऊन सहज तुटणे',
                    'जिने चढताना किंवा जास्त वेळ उभे राहताना त्रास होणे'
                ]
            },
            'foods_to_eat': {
                'en': [
                    'Ragi (Finger Millet) — exceptionally rich in plant-based calcium (up to 340mg per 100g)',
                    'White Sesame Seeds (Til) and Roasted Almonds',
                    'Low-fat Milk, Curd/Yogurt, and Fresh Paneer',
                    'Dark Leafy Greens: Spinach (Palak), Fenugreek (Methi), and Drumstick leaves (Moringa)',
                    'Vitamin D fortified milk, egg yolks, or sun-dried mushrooms'
                ],
                'hi': [
                    'रागी (मड़ुआ) — प्राकृतिक कैल्शियम का सर्वोत्तम स्रोत (प्रति 100 ग्राम 340 मिलीग्राम)',
                    'सफेद तिल और भुने हुए बादाम',
                    'गाय का दूध, ताजा दही और पनीर',
                    'हरी पत्तेदार सब्जियां: पालक, मेथी और सहजन (मोरिंगा) के पत्ते',
                    'विटामिन D युक्त दूध, अंडे का पीला भाग और मशरूम'
                ],
                'mr': [
                    'नाचणी (रागी) — कॅल्शियमचा उत्कृष्ट नैसर्गिक स्रोत (१०० ग्रॅममध्ये ३४० मिग्रॅ)',
                    'पांढरे तीळ आणि बदाम',
                    'दूध, ताजे दही आणि पनीर',
                    'हिरव्या पालेभाज्या: पालक, मेथी आणि शेवग्याची पाने',
                    'व्हिटॅमिन D समृद्ध अंडी, दूध आणि मशरूम'
                ]
            },
            'foods_to_avoid': {
                'en': [
                    'Excessive carbonated colas and dark sodas (phosphoric acid leaches calcium from bones)',
                    'Heavy caffeine and energy drinks (increases urinary calcium loss)',
                    'High-sodium packaged chips, papads, and processed snacks',
                    'Excessive alcohol and smoking (inhibits bone-building osteoblast cells)'
                ],
                'hi': [
                    'कोल्ड ड्रिंक्स और सोडा (फॉस्फोरिक एसिड हड्डियों से कैल्शियम खींचता है)',
                    'अत्यधिक चाय और कॉफी (मूत्र के माध्यम से कैल्शियम बाहर निकलता है)',
                    'अधिक नमक वाले चिप्स, पापड़ और पैकेज्ड स्नैक्स',
                    'शराब और धूम्रपान (हड्डियों की नई कोशिकाओं को नुकसान पहुंचाते हैं)'
                ],
                'mr': [
                    'कोल्ड ड्रिंक्स आणि सोडा (यातील ॲसिड हाडांमधील कॅल्शियम नष्ट करते)',
                    'अतिप्रमाणात चहा व कॉफी (कॅल्शियम लघवीवाटे बाहेर टाकले जाते)',
                    'जास्त मिठाचे पॅकेट फूड, पापड आणि वेफर्स',
                    'मद्यपान व धूम्रपान (हाडांच्या वाढीस घातक)'
                ]
            },
            'lifestyle': {
                'en': [
                    'Sunlight Exposure: 20-30 minutes of gentle morning sunlight (8 AM - 10 AM) with arms/face exposed to trigger natural skin Vitamin D3 synthesis.',
                    'Weight-Bearing Exercise: 30 minutes of brisk walking or light stair climbing daily to stimulate bone density remodeling.',
                    'Hydration: Drink 2.5 to 3 liters of clean water daily to assist mineral metabolism.',
                    'Posture: Avoid slouching; keep spine erect while sitting and working.'
                ],
                'hi': [
                    'धूप का सेवन: सुबह 8 से 10 बजे के बीच 20-30 मिनट हल्की धूप लें ताकि शरीर खुद विटामिन D3 बना सके।',
                    'नियमित चलना: रोजाना 30 मिनट तेज चाल से चलें, इससे हड्डियों की मजबूती बढ़ती है।',
                    'पानी: रोजाना 2.5 से 3 लीटर पानी पिएं।',
                    'उचित मुद्रा: रीढ़ की हड्डी को सीधा रखें और झुककर बैठने से बचें।'
                ],
                'mr': [
                    'सकाळचे कोवळे ऊन: सकाळी ८ ते १० दरम्यान २०-३० मिनिटे अंगावर कोवळे ऊन घ्या, यामुळे शरीरात नैसर्गिक व्हिटॅमिन D3 तयार होते.',
                    'नियमित चालणे: रोज ३० मिनिटे वेगाने चालल्याने हाडे मजबूत होतात.',
                    'भरपूर पाणी: दररोज २.५ ते ३ लिटर पाणी प्या.',
                    'बसण्याची पद्धत: पाठ ताठ ठेवून बसा, वाकून बसणे टाळा.'
                ]
            },
            'doctor_questions': {
                'en': [
                    '1. Do I need a DEXA bone density scan to assess my T-score and osteoporosis risk?',
                    '2. Should I start a clinical course of Vitamin D3 (e.g., 60,000 IU weekly) and elemental calcium?',
                    '3. Are my kidneys and parathyroid glands balancing my calcium levels properly?',
                    '4. When should we re-test my serum calcium, Vitamin D, and ALP levels?'
                ],
                'hi': [
                    '1. क्या मुझे हड्डियों के घनत्व की जांच (DEXA स्कैन) कराने की आवश्यकता है?',
                    '2. क्या मुझे विटामिन D3 (60,000 IU) और कैल्शियम सप्लीमेंट शुरू करना चाहिए?',
                    '3. क्या मेरे गुर्दे और थायरॉयड/पैराथायरॉयड ग्रंथियां कैल्शियम को सही तरीके से संतुलित कर रही हैं?',
                    '4. मुझे दोबारा यह टेस्ट कब कराना चाहिए?'
                ],
                'mr': [
                    '1. मला हाडांच्या घनतेची तपासणी (DEXA Scan) करण्याची गरज आहे का?',
                    '2. मी व्हिटॅमिन D3 (उदा. आठवड्यातून ६०,००० IU) आणि कॅल्शियमच्या गोळ्या सुरू कराव्यात का?',
                    '3. माझ्या किडनी आणि इतर ग्रंथी कॅल्शियमचे प्रमाण योग्य प्रकारे राखत आहेत का?',
                    '4. मला पुन्हा रक्ताची तपासणी कधी करावी लागेल?'
                ]
            }
        },
        'kidneys': {
            'organ_name': {'en': 'Kidneys (Renal Filtration)', 'hi': 'गुर्दे (किडनी)', 'mr': 'मूत्रपिंड (किडनी)'},
            'analogy': {
                'en': 'Think of your kidneys as your body master water purification and dialysis plant. Every single minute, your two kidneys filter about 1.2 liters of blood through over one million microscopic filtration units called nephrons, removing toxic waste (creatinine, urea, uric acid) into urine while balancing essential fluids and blood pressure.',
                'hi': 'अपने गुर्दों (किडनी) को शरीर का सबसे बड़ा जल शोधन संयंत्र (वॉटर फिल्टर प्लांट) समझें। हर मिनट आपकी दोनों किडनियां लाखों सूक्ष्म फिल्टरों (नेफ्रॉन्स) से लगभग 1.2 लीटर खून को साफ करती हैं। यह विषाक्त अपशिष्ट (क्रिएटिनिन, यूरिया) को पेशाब के रास्ते बाहर निकालती हैं।',
                'mr': 'आपल्या दोन्ही किडन्या म्हणजे शरीराचा २४ तास चालणारा नैसर्गिक वॉटर फिल्टर आहे. दर मिनिटाला किडन्या लाखो सूक्ष्म चाळण्यांमधून (नेफ्रॉन्स) रक्त गाळतात आणि शरीरातील विषारी घटक (क्रिएटिनिन, युरिया) लघवीवाटे बाहेर टाकतात.'
            },
            'mechanism': {
                'en': 'Your report indicates elevated kidney biomarkers (such as Creatinine, Blood Urea, or Uric Acid). When kidneys experience stress, reduced blood flow, or cellular strain, their filtration efficiency slows down. As a result, waste products that should have been cleared out begin to linger and accumulate in your bloodstream.',
                'hi': 'आपकी रिपोर्ट में किडनी के मापदंडों (जैसे क्रिएटिनिन, ब्लड यूरिया, या यूरिक एसिड) में वृद्धि देखी गई है। जब किडनियों पर दबाव पड़ता है या पानी की कमी होती है, तो उनकी छनाई की गति धीमी हो जाती है और अपशिष्ट तत्व खून में जमा होने लगते हैं।',
                'mr': 'तुमच्या रिपोर्टमध्ये किडनीचे घटक (क्रिएटिनिन, युरिया, किंवा युरिक ॲसिड) वाढलेले दिसत आहेत. किडनीच्या गाळणी प्रक्रियेवर ताण आल्यामुळे विषारी घटक रक्तात साचू लागले आहेत.'
            },
            'symptoms': {
                'en': [
                    'Morning puffiness or swelling around the eyes',
                    'Swelling or fluid buildup in ankles, feet, or hands',
                    'Unexplained fatigue, weakness, and heavy feeling in the body',
                    'Changes in urination (foaming urine, waking up multiple times at night to urinate)',
                    'Metallic taste in the mouth or reduced appetite'
                ],
                'hi': [
                    'सुबह उठने पर आंखों के नीचे सूजन',
                    'पैरों के पंजों और टखनों में सूजन (पानी भरना)',
                    'असामान्य कमजोरी और शरीर में भारीपन',
                    'पेशाब में झाग आना या रात में बार-बार पेशाब जाना',
                    'मुंह का स्वाद कड़वा/धातु जैसा होना या भूख कम लगना'
                ],
                'mr': [
                    'सकाळी डोळ्यांखाली किंवा चेहऱ्यावर सूज येणे',
                    'पायांवर व घोट्यांवर सूज येणे',
                    'सतत थकवा व आळस वाटणे',
                    'लघवीमध्ये फेस येणे किंवा रात्री वारंवार लघवीला जावे लागणे',
                    'तोंड कडू पडणे किंवा भूक मंदावणे'
                ]
            },
            'foods_to_eat': {
                'en': [
                    'Fresh Apples, Berries, and Red Grapes (rich in protective antioxidants)',
                    'Boiled Bottle Gourd (Lauki), Ridge Gourd (Turai), and Cucumber',
                    'Cauliflower and Cabbage (low potassium, kidney-friendly)',
                    'Garlic and Onions (natural anti-inflammatory properties)',
                    'Boiled egg whites as a high-quality, clean protein'
                ],
                'hi': [
                    'सेब, पपीता और जामुन (एंटीऑक्सीडेंट से भरपूर)',
                    'उबली हुई लौकी, तोरई और खीरा',
                    'पत्तागोभी और फूलगोभी (किडनी के लिए सुरक्षित)',
                    'लहसुन और प्याज (सूजन कम करने में मददगार)',
                    'उबले अंडे की सफेदी (हल्का और सुपाच्य प्रोटीन)'
                ],
                'mr': [
                    'सफरचंद, पपई आणि बेरी फळे',
                    'उकडलेली दुधी भोपळा, दोडका आणि काकडी',
                    'कोबी आणि फ्लॉवर (किडनीसाठी अनुकूल)',
                    'लसूण आणि कांदा (सूज कमी करणारे)',
                    'उकडलेल्या अंड्याचा पांढरा भाग'
                ]
            },
            'foods_to_avoid': {
                'en': [
                    'High-sodium foods, pickles, papads, and added table salt',
                    'Processed meats, sausages, and heavy red meat',
                    'Unprescribed painkiller pills (NSAIDs like Brufen, Diclofenac) — highly damaging to kidneys',
                    'Excessive dark colas and sugary energy drinks',
                    'Spinach and tomatoes in large quantities if uric acid or potassium is high'
                ],
                'hi': [
                    'अधिक नमक, अचार, पापड़ और नमकीन स्नैक्स',
                    'बिना डॉक्टर की सलाह के दर्द निवारक दवाएं (पेनकिलर) — यह किडनी को नुकसान पहुंचाती हैं',
                    'अधिक लाल मांस (रेड मीट) और पैकेज्ड फूड',
                    'कोल्ड ड्रिंक्स और बहुत अधिक चाय-कॉफ़ी',
                    'यूरिक एसिड बढ़ा होने पर पालक, टमाटर और दालों का अत्यधिक सेवन'
                ],
                'mr': [
                    'जास्त मीठ, लोणचे, पापड आणि खारट पदार्थ',
                    'डॉक्टरांच्या सल्ल्याशिवाय पेनकिलर (वेदनानाशक) गोळ्या खाणे टाळा — यामुळे किडनीवर थेट आघात होतो',
                    'अतिप्रमाणात मांसाहार व जंक फूड',
                    'कोल्ड ड्रिंक्स व सोडा',
                    'यूरिक ॲसिड जास्त असल्यास पालक, टोमॅटोचे अतिसेवन टाळा'
                ]
            },
            'lifestyle': {
                'en': [
                    'Strict Blood Pressure Control: High blood pressure is the primary stressor on delicate kidney blood vessels; keep it under 130/80 mmHg.',
                    'Hydration: Drink 2.5 to 3 liters of water daily unless your doctor has placed you on fluid restriction.',
                    'Daily Light Walk: 30 minutes of gentle aerobic walking.',
                    'Avoid Self-Medication: Never take over-the-counter painkillers without checking with your doctor.'
                ],
                'hi': [
                    'ब्लड प्रेशर पर नियंत्रण: उच्च रक्तचाप किडनी का सबसे बड़ा दुश्मन है; इसे 130/80 के अंदर रखें।',
                    'पर्याप्त पानी: रोजाना 2.5 से 3 लीटर पानी पिएं (जब तक डॉक्टर ने पानी सीमित न किया हो)।',
                    'हल्का टहलना: रोजाना 30 मिनट टहलें।',
                    'बिना पर्ची पेनकिलर न लें: सिरदर्द या बदन दर्द में अपने मन से पेनकिलर न खाएं।'
                ],
                'mr': [
                    'रक्तदाब (BP) नियंत्रणात ठेवा: उच्च रक्तदाबामुळे किडनीच्या नसांवर ताण येतो; BP १३०/८० च्या आत ठेवा.',
                    'योग्य प्रमाणात पाणी: दररोज २.५ ते ३ लिटर पाणी प्या.',
                    'दररोज चालणे: रोज ३० मिनिटे फिरा.',
                    'पेनकिलर टाळा: अंगावर दुखणे असल्यास परस्पर मेडिकलमधून पेनकिलर घेऊ नका.'
                ]
            },
            'doctor_questions': {
                'en': [
                    '1. What is my estimated Glomerular Filtration Rate (eGFR) and current kidney stage?',
                    '2. Should we do a spot urine Albumin-to-Creatinine Ratio (ACR) test?',
                    '3. Are any of my routine medications (BP pills, painkillers) straining my kidneys?',
                    '4. What is my personalized daily fluid and protein allowance?'
                ],
                'hi': [
                    '1. मेरा eGFR (किडनी की छनाई दर) कितना है और मेरी किडनी किस स्टेज में है?',
                    '2. क्या मुझे पेशाब में प्रोटीन (एल्ब्यूमिन) की जांच करानी चाहिए?',
                    '3. क्या मेरी कोई मौजूदा दवा किडनी पर दबाव डाल रही है?',
                    '4. मुझे रोजाना कितना पानी और प्रोटीन लेना चाहिए?'
                ],
                'mr': [
                    '1. माझे eGFR (किडनीची गाळणी क्षमता) किती आहे?',
                    '2. लघवीतून प्रथिने (Albumin) जात आहेत का याची तपासणी करावी का?',
                    '3. माझ्या चालू असलेल्या औषधांमुळे किडनीवर काही ताण येत आहे का?',
                    '4. मी दररोज किती पाणी व प्रथिनयुक्त आहार घ्यावा?'
                ]
            }
        },
        'pancreas': {
            'organ_name': {'en': 'Pancreas (Endocrine System)', 'hi': 'अग्न्याशय (पैंक्रियाज)', 'mr': 'स्वादुपिंड (इन्सुलिन नियंत्रण)'},
            'analogy': {
                'en': 'Think of your pancreas as an automated fuel dispatcher and insulin keymaker. Every time you eat, food is broken down into glucose (blood sugar), which flows through your bloodstream like fuel trucks. The pancreas produces insulin, which acts as the master golden key to unlock the doors of your muscle and tissue cells so they can absorb glucose for energy.',
                'hi': 'अपने पैंक्रियाज (अग्न्याशय) को एक स्वचालित ऊर्जा द्वारपाल समझें। भोजन के बाद खून में ग्लूकोज (शर्करा) बनता है। पैंक्रियाज इंसुलिन नामक एक चाबी बनाता है, जो कोशिकाओं के दरवाजे खोलती है ताकि वह ग्लूकोज को ऊर्जा के रूप में उपयोग कर सकें।',
                'mr': 'स्वादुपिंड (Pancreas) हे शरीराचा ऊर्जा नियंत्रक आहे. जेवणानंतर रक्तामध्ये साखर (ग्लुकोज) निर्माण होते. स्वादुपिंड इन्सुलिनची निर्मिती करते, जे पेशींची दारे उघडून साखरेचे ऊर्जेत रूपांतर करते.'
            },
            'mechanism': {
                'en': 'Your blood test indicates high glycemic levels (such as Fasting Sugar, Postprandial Sugar, or HbA1c). When insulin keys are either insufficient or cell locks become resistant (insulin resistance), glucose cannot enter cells. It remains trapped in your bloodstream, elevating sugar levels and irritating blood vessel linings throughout your body.',
                'hi': 'आपकी रिपोर्ट में ब्लड शुगर (फास्टिंग, पीपी या HbA1c) सामान्य सीमा से अधिक है। जब इंसुलिन कम बनता है या कोशिकाएं इंसुलिन के प्रति प्रतिरोधी (इंसुलिन रेजिस्टेंस) हो जाती हैं, तो शुगर खून में ही जमा होने लगती है, जो नसों और अंगों पर बुरा असर डालती है।',
                'mr': 'तुमच्या रक्तातील साखरेचे प्रमाण (उपाशीपोटी, जेवणानंतर किंवा HbA1c) मर्यादेपेक्षा जास्त आहे. इन्सुलिनची कमतरता किंवा पेशींचा विरोध यामुळे साखर रक्तातच साचून राहते आणि अवयवांवर ताण येतो.'
            },
            'symptoms': {
                'en': [
                    'Unusual thirst and dry mouth, even after drinking water',
                    'Frequent urination, especially having to wake up multiple times at night',
                    'Post-meal energy crashes, sluggishness, and afternoon fatigue',
                    'Sudden intense cravings for sweet or carbohydrate-heavy foods',
                    'Slow healing of minor cuts, wounds, or skin scratches'
                ],
                'hi': [
                    'बार-बार प्यास लगना और मुंह सूखना',
                    'रात में बार-बार पेशाब के लिए उठना',
                    'खाना खाने के बाद बहुत सुस्ती और भारीपन महसूस होना',
                    'मीठा खाने की तीव्र इच्छा होना',
                    'चोट या घाव का देर से भरना'
                ],
                'mr': [
                    'वारंवार तहान लागणे आणि तोंड सुकणे',
                    'रात्री वारंवार लघवीला जावे लागणे',
                    'जेवणानंतर तीव्र सुस्ती आणि आळस येणे',
                    'गोड खाण्याची तीव्र इच्छा होणे',
                    'जखम भरण्यास जास्त वेळ लागणे'
                ]
            },
            'foods_to_eat': {
                'en': [
                    'Fenugreek (Methi) seeds soaked overnight — proven natural glycemic modulator',
                    'Bitter Gourd (Karela) juice or lightly cooked sabzi',
                    'Millets and Whole Grains: Jowar, Bajra, and whole oats (low glycemic index)',
                    'High-Fiber Lentils, Sprouted Moong, and Chana',
                    'Cinnamon (Dalchini) tea and fresh Jamun / Amla'
                ],
                'hi': [
                    'रात भर भीगी हुई मेथी का दाना और पानी — ब्लड शुगर को नियंत्रित करता है',
                    'करेला, लौकी और परवल की सब्जी',
                    'मोटा अनाज: ज्वार, बाजरा, रागी और ओट्स',
                    'अंकुरित मूंग, चना और छिलके वाली दालें',
                    'दालचीनी की चाय, जामुन और ताजा आंवला'
                ],
                'mr': [
                    'रात्रभर भिजवलेले मेथीचे दाणे व पाणी — साखर नियंत्रणात ठेवण्यास उत्तम',
                    'कारले, दुधी भोपळा आणि पालेभाज्या',
                    'भरड धान्ये: ज्वारी, बाजरी, नाचणी आणि ओट्स',
                    'मोड आलेली कडधान्ये (मूग, मटकी, चणे)',
                    'दालचिनीचा चहा, जांभूळ आणि आवळा'
                ]
            },
            'foods_to_avoid': {
                'en': [
                    'Refined white sugar, jaggery in excess, honey, and sweets/mithai',
                    'Packaged fruit juices, carbonated colas, and sweetened sodas',
                    'White flour (Maida), white bread, and bakery biscuits',
                    'Deep-fried snacks (samosas, pakoras, potato chips)',
                    'Late-night carbohydrate-heavy dinners'
                ],
                'hi': [
                    'सफेद चीनी, अधिक गुड़, मिठाइयां और पेस्ट्री',
                    'पैकेज्ड जूस और कोल्ड ड्रिंक्स',
                    'मैदा, सफेद ब्रेड और बेकरी के बिस्कुट',
                    'तले हुए समोसे, कचौड़ी और चिप्स',
                    'देर रात अधिक कार्बोहाइड्रेट युक्त भोजन'
                ],
                'mr': [
                    'पांढरी साखर, गोड पदार्थ, पेढे आणि मिठाई',
                    'पॅकेटमधील ज्यूस आणि कोल्ड ड्रिंक्स',
                    'मैदा, पांढरा ब्रेड आणि बेकरी बिस्किटे',
                    'तळलेले पदार्थ (समोसे, भजी, बटाटा वडे)',
                    'रात्री उशिरा जास्त भात किंवा जड जेवण'
                ]
            },
            'lifestyle': {
                'en': [
                    'Post-Meal Walks: Take a 15-20 minute brisk walk 20 minutes after major meals; this immediately forces leg muscles to absorb blood glucose without needing extra insulin.',
                    'Daily 40-Minute Moderate Aerobic Exercise: Brisk walking, cycling, or swimming.',
                    'Consistent Sleep Schedule: 7 to 8 hours; sleep deprivation spikes cortisol and morning fasting sugars.',
                    'Stress Management: Chronic mental stress releases adrenaline, driving sugars upward.'
                ],
                'hi': [
                    'भोजन के बाद टहलना: भोजन के 20 मिनट बाद 15-20 मिनट अवश्य टहलें। इससे मांसपेशियां सीधे शुगर सोख लेती हैं।',
                    'रोजाना 40 मिनट व्यायाम: तेज चलना या साइकिल चलाना।',
                    'पूरी नींद: 7-8 घंटे की गहरी नींद लें; नींद की कमी से शुगर बढ़ती है।',
                    'तनाव से बचें: मानसिक तनाव से खून में शुगर का स्तर बढ़ता है।'
                ],
                'mr': [
                    'जेवणानंतर चालणे: जेवण झाल्यानंतर २० मिनिटांनी १५-२० मिनिटे चालावे. यामुळे रक्तातील साखर स्नायू लगेच शोषून घेतात.',
                    'दररोज ४० मिनिटे व्यायाम: नियमित वेगाने चालणे.',
                    'शांत झोप: रोज ७ ते ८ तास पुरेशी झोप घ्या.',
                    'ताणतणाव कमी करा: मन शांत ठेवण्यासाठी ध्यान किंवा प्राणायाम करा.'
                ]
            },
            'doctor_questions': {
                'en': [
                    '1. Does my HbA1c indicate prediabetes or established type 2 diabetes?',
                    '2. What are my personalized target ranges for fasting and post-meal glucose?',
                    '3. Should I start oral glycemic medications or begin with 3 months of strict lifestyle management?',
                    '4. Should I get a home glucometer for self-monitoring?'
                ],
                'hi': [
                    '1. क्या मेरा HbA1c प्रीडायबिटीज या पूरी तरह से डायबिटीज का संकेत देता है?',
                    '2. मेरे लिए फास्टिंग और खाने के बाद शुगर का सुरक्षित लक्ष्य क्या होना चाहिए?',
                    '3. क्या मुझे तुरंत दवा शुरू करनी होगी या 3 महीने जीवनशैली में बदलाव करके देख सकते हैं?',
                    '4. क्या मुझे घर पर जांचने के लिए ग्लूकोमीटर लेना चाहिए?'
                ],
                'mr': [
                    '1. माझे HbA1c प्रीडायबेटीस दर्शवते की पूर्ण डायबेटीस?',
                    '2. माझ्यासाठी उपाशीपोटी आणि जेवणानंतर रक्तातील साखरेची सुरक्षित मर्यादा काय असावी?',
                    '3. मला आत्ताच गोळ्या सुरू कराव्या लागतील की ३ महिने आहारात बदल करून नियंत्रण मिळवता येईल?',
                    '4. मी घरच्या घरी शुगर तपासण्यासाठी ग्लुकोमीटर वापरावे का?'
                ]
            }
        },
        'liver': {
            'organ_name': {'en': 'Liver (Hepatic System)', 'hi': 'यकृत (लिवर)', 'mr': 'यकृत (लिव्हर)'},
            'analogy': {
                'en': 'Think of your liver as your body supreme chemical manufacturing plant, detox center, and metabolic battery. Weighing around 1.5 kg, the liver executes over 500 vital tasks every day: neutralizing ingested toxins and medications, manufacturing blood-clotting proteins, breaking down fats via bile, and storing glycogen for instant energy.',
                'hi': 'अपने लिवर (यकृत) को शरीर की मुख्य रासायनिक प्रयोगशाला और डिटॉक्स फैक्ट्री समझें। लिवर रोजाना 500 से अधिक महत्वपूर्ण कार्य करता है—दवाओं व विषाक्त पदार्थों को निष्क्रिय करना, प्रोटीन बनाना, पित्त (बाइल) बनाकर वसा को पचाना और ऊर्जा जमा रखना।',
                'mr': 'आपले यकृत (लिव्हर) म्हणजे शरीराचा सर्वात मोठा रासायनिक कारखाना आणि डिटॉक्स केंद्र आहे. यकृत दररोज ५०० हून अधिक कामे करते — विषारी घटक बाहेर टाकणे, पचनासाठी पित्त तयार करणे आणि शरीरास ऊर्जा पुरवणे.'
            },
            'mechanism': {
                'en': 'Your blood test shows elevated liver transaminases (SGPT/ALT, SGOT/AST) or altered bilirubin. When liver cells (hepatocytes) experience inflammation, fat accumulation (fatty liver), or toxic stress, their cell membranes become permeable, leaking these internal metabolic enzymes into your bloodstream.',
                'hi': 'आपकी जांच में लिवर एंजाइम (SGPT/ALT, SGOT/AST) या बिलीरुबिन बढ़े हुए मिले हैं। जब लिवर की कोशिकाओं में सूजन, चर्बी का जमाव (फैटी लिवर) या तनाव होता है, तो कोशिकाएं अंदर के एंजाइम को खून में छोड़ने लगती हैं।',
                'mr': 'तपासणीत लिव्हरचे एन्झाईम्स (SGPT, SGOT) किंवा बिलिरुबिन वाढलेले आढळले आहे. यकृताच्या पेशींवर सूज किंवा चरबीचा ताण (Fatty Liver) आल्यामुळे हे घटक रक्तात पाझरतात.'
            },
            'symptoms': {
                'en': [
                    'Persistent feeling of heaviness or dull ache in the right upper abdomen',
                    'Sluggish digestion, bloating, and nausea after oily meals',
                    'Unexplained day-long fatigue and low stamina',
                    'Mild yellowish tint in the eyes (sclera) or darker than normal urine',
                    'Loss of appetite or bitter taste in the mouth'
                ],
                'hi': [
                    'पेट के ऊपरी दाहिने हिस्से में भारीपन या हल्का दर्द',
                    'तला-भुना खाने के बाद भारीपन, गैस या जी मिचलाना',
                    'पूरे दिन सुस्ती, कमजोरी और थकान',
                    'आंखों या पेशाब में हल्का पीलापन',
                    'भूख कम लगना या मुंह में कड़वा स्वाद'
                ],
                'mr': [
                    'पोटाच्या उजव्या बाजूला वर जड वाटणे किंवा दुखणे',
                    'तेलकट जेवणानंतर पोट फुगणे किंवा मळमळणे',
                    'सतत थकवा आणि ताजेतवाने न वाटणे',
                    'डोळ्यांमध्ये किंवा लघवीमध्ये पिवळेपणा दिसणे',
                    'भूक मंदावणे किंवा तोंडाला कडवट चव येणे'
                ]
            },
            'foods_to_eat': {
                'en': [
                    'Papaya and Fresh Beetroot (stimulates bile flow and natural hepatic detox)',
                    'Cruciferous Vegetables: Cabbage, Broccoli, and Radish (contains glucosinolates)',
                    'Fresh Indian Gooseberry (Amla) and Lemon Water (potent Vitamin C)',
                    'Turmeric (Curcumin) infused warm water or golden milk',
                    'Green Tea (rich in catechins that reduce liver fat)'
                ],
                'hi': [
                    'पपीता, चुकंदर और गाजर (लिवर की सफाई में सहायक)',
                    'पत्तागोभी, मूली और ब्रोकली',
                    'ताजा आंवला और नींबू पानी (विटामिन C से भरपूर)',
                    'हल्दी वाला गुनगुना पानी',
                    'ग्रीन टी (लिवर की अतिरिक्त चर्बी घटाने में मददगार)'
                ],
                'mr': [
                    'पपई, बीट आणि गाजर',
                    'कोबी, मुळा आणि हिरव्या भाज्या',
                    'ताजा आवळा आणि लिंबू पाणी',
                    'हळदीचे कोमट पाणी',
                    'ग्रीन टी (यकृतावरील चरबी कमी करण्यासाठी उत्तम)'
                ]
            },
            'foods_to_avoid': {
                'en': [
                    'Zero Alcohol: Complete abstinence is essential for liver cell regeneration',
                    'Re-heated cooking oils, deep-fried fast foods, and saturated trans fats',
                    'High-fructose corn syrups, packaged fruit nectars, and sugary pastries',
                    'Unprescribed over-the-counter paracetamol / painkiller overdoses',
                    'Raw or undercooked seafood'
                ],
                'hi': [
                    'शराब का पूर्ण त्याग: लिवर की नई कोशिकाओं के लिए शराब बिल्कुल बंद करें',
                    'बार-बार गर्म किया हुआ तेल, समोसे, पकौड़े और फास्ट फूड',
                    'बहुत अधिक चीनी, कोल्ड ड्रिंक्स और मिठाइयां',
                    'बिना डॉक्टर की सलाह के पैरासिटामोल या पेनकिलर का अत्यधिक सेवन',
                    'बासी या अत्यधिक मसालेदार भोजन'
                ],
                'mr': [
                    'मद्यपान पूर्णपणे बंद: यकृताच्या पुनरुज्जीवनासाठी दारू पूर्णपणे टाळा',
                    'पुन्हा पुन्हा उकळलेले तेल, भजी, वडे आणि तेलकट पदार्थ',
                    'जास्त साखर, कोल्ड ड्रिंक्स आणि गोड पदार्थ',
                    'विनाकारण डोकेदुखीच्या किंवा पेनकिलर गोळ्या खाणे टाळा',
                    'अति तिखट व मसालेदार अन्न'
                ]
            },
            'lifestyle': {
                'en': [
                    'Weight Reduction: A gradual 5% to 7% loss in body weight can reverse hepatic steatosis (fatty liver).',
                    'Daily 30-45 Minute Cardio: Brisk walking stimulates mitochondrial fat oxidation in liver cells.',
                    'Hydration: Drink 2.5 to 3.0 liters of filtered water daily.',
                    'Avoid Quack Tonics: Stay away from unverified herbal decoctions that can cause acute liver injury.'
                ],
                'hi': [
                    'वजन नियंत्रण: शरीर का 5-7% वजन कम करने से फैटी लिवर पूरी तरह ठीक हो सकता है।',
                    'नियमित चलना: रोजाना 30-45 मिनट तेज गति से चलें।',
                    'भरपूर पानी: रोज 2.5 से 3 लीटर पानी पिएं।',
                    'असुरक्षित काढ़े न पिएं: बिना प्रमाण के अज्ञात जड़ी-बूटियों का सेवन न करें।'
                ],
                'mr': [
                    'वजन नियंत्रण: शरीराचे वजन ५ ते ७ टक्के कमी केल्यास फॅटी लिव्हर पूर्णपणे बरे होऊ शकते.',
                    'दररोज चालणे: रोज ३० ते ४५ मिनिटे वेगाने चाला.',
                    'भरपूर पाणी: दररोज २.५ ते ३ लिटर पाणी प्या.',
                    'अनाधिकृत काढे टाळा: खात्री नसलेले आयुर्वेदिक काढे यकृतास हानी पोहोचवू शकतात.'
                ]
            },
            'doctor_questions': {
                'en': [
                    '1. Does this enzyme elevation indicate Non-Alcoholic Fatty Liver Disease (NAFLD) or drug-induced strain?',
                    '2. Do I need an Abdominal Ultrasound or FibroScan to evaluate liver fat and stiffness?',
                    '3. Are any of my routine medications contributing to elevated transaminases?',
                    '4. In how many weeks should we repeat my Liver Function Test (LFT)?'
                ],
                'hi': [
                    '1. क्या मेरे लिवर में फैटी लिवर (NAFLD) या किसी दवा के कारण सूजन है?',
                    '2. क्या मुझे पेट का अल्ट्रासाउंड (सोनोग्राफी) या फाइब्रोस्कैन कराने की जरूरत है?',
                    '3. क्या मेरी कोई मौजूदा दवा लिवर पर असर डाल रही है?',
                    '4. कितने हफ्तों बाद मुझे दोबारा LFT टेस्ट कराना चाहिए?'
                ],
                'mr': [
                    '1. मला फॅटी लिव्हर (Fatty Liver) चा त्रास आहे का?',
                    '2. पोटाची सोनोग्राफी (Ultrasound) किंवा फायब्रोस्कॅन करण्याची आवश्यकता आहे का?',
                    '3. माझ्या चालू औषधांचा यकृतावर काही परिणाम होत आहे का?',
                    '4. मला पुन्हा लिव्हर फंक्शन टेस्ट (LFT) कधी करावी लागेल?'
                ]
            }
        },
        'heart': {
            'organ_name': {'en': 'Cardiovascular System (Heart & Vessels)', 'hi': 'हृदय व रक्तवाहिनियां', 'mr': 'हृदय व रक्तवाहिन्या'},
            'analogy': {
                'en': 'Think of your cardiovascular system as your body central high-pressure pumping station and highway network. The heart pumps over 7,000 liters of blood every single day through 60,000 miles of blood vessels. When lipid levels (cholesterol, triglycerides, LDL) rise, excess fats stick to arterial walls like grease in plumbing pipes, gradually narrowing the channels and forcing the heart to work harder.',
                'hi': 'अपने हृदय को शरीर का मुख्य पंपिंग स्टेशन और रक्तवाहिनियों को पानी के पाइपों की तरह समझें। दिल रोजाना 7,000 लीटर खून को पूरे शरीर में पंप करता है। जब खून में कोलेस्ट्रॉल और ट्राइग्लिसराइड्स बढ़ते हैं, तो यह नसों में ग्रीस की तरह जमने लगते हैं, जिससे नसों में रुकावट आती है और दिल पर दबाव बढ़ता है।',
                'mr': 'आपले हृदय म्हणजे शरीराचे २४ तास चालणारे मुख्य पंपिंग मशीन आहे. हृदय दररोज हजारो लिटर रक्त संपूर्ण शरीरात फिरवते. रक्तात कोलेस्टेरॉल किंवा ट्रायग्लिसराइड्स वाढल्यास ते रक्तवाहिन्यांमध्ये मळाप्रमाणे साचू लागते, ज्यामुळे नसा आकसतात आणि हृदयावर ताण येतो.'
            },
            'mechanism': {
                'en': 'Your report shows cardiovascular biomarker variances (such as elevated LDL/Triglycerides or low Hemoglobin). High lipid fractions increase the risk of arterial plaque formation (atherosclerosis), while low hemoglobin reduces oxygen delivery to cardiac and brain tissues, causing undue strain.',
                'hi': 'आपकी रिपोर्ट में कोलेस्ट्रॉल/ट्राइग्लिसराइड्स बढ़े हुए हैं या हीमोग्लोबिन कम है। कोलेस्ट्रॉल बढ़ने से नसों में रुकावट का खतरा रहता है, जबकि हीमोग्लोबिन कम होने से दिल और दिमाग तक ऑक्सीजन ठीक से नहीं पहुंच पाती।',
                'mr': 'तुमच्या तपासणीत कोलेस्टेरॉल/ट्रायग्लिसराइड्स वाढलेले आहेत किंवा हिमोग्लोबिन कमी आहे. यामुळे रक्तवाहिन्यांमध्ये अडथळा निर्माण होण्याचा धोका असतो आणि शरीरास प्राणवायू कमी मिळतो.'
            },
            'symptoms': {
                'en': [
                    'Heaviness, pressure, or tightness in the chest during fast walking or climbing stairs',
                    'Unusual shortness of breath on mild physical exertion',
                    'Heart palpitations (feeling sudden rapid or fluttering heartbeats)',
                    'Occasional dizziness, lightheadedness, or feeling faint on standing up',
                    'Unexplained fatigue that does not resolve with rest'
                ],
                'hi': [
                    'सीढ़ियां चढ़ते या तेज चलते समय छाती में भारीपन या खिंचाव',
                    'हल्के काम में भी सांस फूलना',
                    'दिल की धड़कन का अचानक तेज होना (घबराहट)',
                    'अचानक खड़े होने पर चक्कर आना या आंखों के आगे अंधेरा छाना',
                    'बिना कारण अत्यधिक थकान महसूस होना'
                ],
                'mr': [
                    'जिने चढताना किंवा वेगाने चालताना छातीत जड वाटणे किंवा भरून येणे',
                    'किरकोळ श्रमानेही धाप लागणे',
                    'छातीत धडधड होणे (धडधड वाढणे)',
                    'अचानक उठून उभे राहिल्यावर चक्कर येणे',
                    'सतत अशक्तपणा जाणवणे'
                ]
            },
            'foods_to_eat': {
                'en': [
                    'Oats and Barley (rich in soluble beta-glucan fiber that sweeps out bad cholesterol)',
                    'Flaxseeds (Alsi), Walnuts, and Chia Seeds (rich in plant Omega-3 fatty acids)',
                    'Fresh Garlic and Onions (natural blood vessel relaxants)',
                    'Apples, Pomegranates, and Citrus Fruits',
                    'Fatty fish (Salmon/Mackerel) or Soy Protein'
                ],
                'hi': [
                    'ओट्स और जौ (घुलनशील फाइबर से भरपूर जो बैड कोलेस्ट्रॉल को घटाता है)',
                    'अलसी के बीज (तीसी), अखरोट और चिया सीड्स (ओमेगा-3 फैटी एसिड)',
                    'कच्चा लहसुन और प्याज (रक्तवाहिनियों को लचीला रखते हैं)',
                    'अनार, सेब और संतरे',
                    'सोयाबीन, टोफू या अलसी'
                ],
                'mr': [
                    'ओट्स आणि जवस (अलशी) — नसांमधील बॅड कोलेस्टेरॉल कमी करण्यास अत्यंत गुणकारी',
                    'अक्रोड, बदाम आणि चिया सीड्स',
                    'लसूण आणि कांदा (रक्तवाहिन्या स्वच्छ ठेवतात)',
                    'डाळिंब, सफरचंद आणि मोसंबी',
                    'सोयाबीन आणि मोड आलेली कडधान्ये'
                ]
            },
            'foods_to_avoid': {
                'en': [
                    'Vanaspati / Dalda hydrogenated vegetable fats and margarine',
                    'Bakery products: puff pastries, cookies, and cream biscuits (trans fat bombs)',
                    'Deep-fried street foods (vada pav, samosas, bhature)',
                    'Processed meats, bacon, and excessive butter/cream',
                    'Tobacco and smoking (causes severe arterial spasm)'
                ],
                'hi': [
                    'डालडा, वनस्पति घी और मार्जरीन (ट्रांस फैट)',
                    'बेकरी के बिस्कुट, पेस्ट्री और पफ (ट्रांस फैट से भरपूर)',
                    'समोसे, वड़ा पाव, पूरी और तली हुई चीजें',
                    'अत्यधिक मक्खन, मलाई और प्रोसेस्ड मीट',
                    'बीड़ी, सिगरेट और तंबाकू (नसों को सिकोड़ते हैं)'
                ],
                'mr': [
                    'डालडा, वनस्पती तूप आणि मार्जरीन',
                    'बेकरीची खारी, टोस्ट, बिस्किटे आणि पेस्ट्री',
                    'वडापाव, भजी, समोसे आणि तेलकट पदार्थ',
                    'अतिप्रमाणात लोणी, साय आणि चरबीयुक्त अन्न',
                    'तंबाखू व सिगारेट (रक्तवाहिन्यांसाठी अत्यंत घातक)'
                ]
            },
            'lifestyle': {
                'en': [
                    'Aerobic Exercise: 150 minutes of moderate aerobic walking or cycling every week.',
                    'Quit Smoking & Tobacco: Immediate cessation lowers heart attack risk by 50% within 1 year.',
                    'Blood Pressure Monitoring: Maintain blood pressure below 120/80 mmHg.',
                    'Stress Reduction: 15 minutes of daily deep breathing or meditation.'
                ],
                'hi': [
                    'हृदय के लिए व्यायाम: हफ्ते में कम से कम 150 मिनट तेज चाल से टहलें।',
                    'धूम्रपान बंद करें: तंबाकू और सिगरेट तुरंत छोड़ें।',
                    'रक्तचाप (BP) की जांच: BP को 120/80 के आसपास रखें।',
                    'तनाव प्रबंधन: रोज 15 मिनट प्राणायाम या ध्यान करें।'
                ],
                'mr': [
                    'नियमित व्यायाम: आठवड्यातून किमान १५० मिनिटे वेगाने चाला.',
                    'तंबाखू व धूम्रपान बंद करा: यामुळे हृदयविकाराचा झटका येण्याचा धोका ५०% कमी होतो.',
                    'रक्तदाब (BP) नियंत्रणात ठेवा: BP १२०/८० च्या जवळ ठेवा.',
                    'दररोज प्राणायाम: दररोज १५ मिनिटे ध्यान किंवा दीर्घ श्वसन करा.'
                ]
            },
            'doctor_questions': {
                'en': [
                    '1. What is my calculated 10-year cardiovascular risk score?',
                    '2. Do I need prescription statin therapy to lower my LDL cholesterol, or can I try 3 months of strict diet?',
                    '3. Should we perform a baseline resting ECG or 2D-Echocardiogram?',
                    '4. What is my target LDL-C and non-HDL cholesterol number?'
                ],
                'hi': [
                    '1. मेरे कोलेस्ट्रॉल के अनुसार मुझे हृदय रोग का कितना जोखिम है?',
                    '2. क्या मुझे कोलेस्ट्रॉल घटाने की दवा (स्टेटिन) शुरू करनी चाहिए या 3 महीने परहेज करके देखें?',
                    '3. क्या मुझे ईसीजी (ECG) या इकोकार्डियोग्राम (2D-Echo) कराने की आवश्यकता है?',
                    '4. मेरे लिए LDL (खराब कोलेस्ट्रॉल) का सुरक्षित स्तर क्या होना चाहिए?'
                ],
                'mr': [
                    '1. माझ्या या कोलेस्टेरॉलमुळे मला हृदयविकाराचा धोका किती आहे?',
                    '2. मला कोलेस्टेरॉल कमी करण्यासाठी औषध (Statin) सुरू करावे लागेल की ३ महिने पथ्य पाळावे?',
                    '3. मला ईसीजी (ECG) किंवा २D-इको तपासणी करण्याची गरज आहे का?',
                    '4. माझ्यासाठी सुरक्षित बॅड कोलेस्टेरॉलची (LDL) मर्यादा काय असावी?'
                ]
            }
        },
        'lungs': {
            'organ_name': {'en': 'Respiratory & Immune System (Lungs)', 'hi': 'श्वसन एवं प्रतिरक्षा तंत्र (फेफड़े)', 'mr': 'श्वसन व रोगप्रतिकारक संस्था (फुफ्फुस)'},
            'analogy': {
                'en': 'Your lungs and white blood cells work together like clean-air filters and security guards, trapping germs and keeping oxygen flowing smoothly into your bloodstream.',
                'hi': 'आपके फेफड़े और श्वेत रक्त कोशिकाएं एक सुरक्षा प्रहरी की तरह काम करते हैं जो संक्रमण से लड़कर शरीर को स्वच्छ ऑक्सीजन देते हैं।',
                'mr': 'तुमची फुफ्फुसे आणि पांढऱ्या रक्तपेशी एकत्रितपणे सुरक्षा रक्षकाप्रमाणे कार्य करून संसर्गापासून संरक्षण देतात.'
            },
            'mechanism': {
                'en': 'Elevated white blood cells, neutrophils, eosinophils, ESR, or CRP signal your immune system actively combating infection, allergy, or airway inflammation.',
                'hi': 'बढ़े हुए WBC, न्यूट्रोफिल, ESR या CRP यह दर्शाते हैं कि शरीर किसी संक्रमण, एलर्जी या सूजन से सक्रिय रूप से लड़ रहा है।',
                'mr': 'वाढलेले WBC, न्यूट्रोफिल्स, इओसिनोफिल्स किंवा CRP शरीरात संसर्ग, ॲलर्जी किंवा सूज असल्याचे दर्शवतात.'
            },
            'symptoms': {
                'en': ['Fever, chills, or unexplained body aches', 'Persistent cough, wheezing, or throat irritation', 'Breathlessness on exertion or chest congestion'],
                'hi': ['बुखार, ठंड लगना या शरीर में दर्द', 'लगातार खांसी, गले में खराश या घरघराहट', 'सांस फूलना या सीने में जकड़न'],
                'mr': ['ताप, थंडी वाजणे किंवा अंगदुखी', 'सतत खोकला, घशात खवखव किंवा दम लागणे', 'छातीत कफ किंवा जडपणा जाणवणे']
            },
            'foods_to_eat': {
                'en': ['Warm herbal soups, turmeric milk, ginger, garlic, vitamin-C fruits (amla, oranges), and light protein.'],
                'hi': ['गर्म सूप, हल्दी दूध, अदरक, तुलसी, आंवला/संतरा और हल्का पौष्टिक भोजन।'],
                'mr': ['गरम सूप, हळद-दूध, आले, लसूण, आवळा/संत्र्यासारखी फळे आणि हलका आहार.']
            },
            'foods_to_avoid': {
                'en': ['Ice-cold drinks, smoky/dusty environments, deep-fried food, and tobacco smoke.'],
                'hi': ['बर्फ वाला ठंडा पानी, धूल-धुआं, तली चीजें और धूम्रपान।'],
                'mr': ['थंडगार पेये, धूळ व धूर, तळलेले अन्न आणि तंबाखू/धूम्रपान.']
            },
            'lifestyle': {
                'en': ['Wear a mask in dusty areas, take steam inhalation if congested, stay hydrated with warm water, and rest well.'],
                'hi': ['धूल में मास्क पहनें, जरूरत पर भाप लें, गुनगुना पानी पिएं और पूरा आराम करें।'],
                'mr': ['धुळीच्या ठिकाणी मास्क वापरा, कोमट पाणी प्या, वाफ घ्या आणि पुरेशी विश्रांती घ्या.']
            },
            'doctor_questions': {
                'en': ['1. Do these inflammatory/WBC markers indicate bacterial or viral infection?', '2. Is a Chest X-Ray or sputum culture required?'],
                'hi': ['1. क्या यह संक्रमण बैक्टीरियल है या वायरल?', '2. क्या मुझे छाती का एक्स-रे या बलगम जांच करानी चाहिए?'],
                'mr': ['1. हा संसर्ग जिवाणूंमुळे (Bacterial) आहे की विषाणूंमुळे?', '2. मला छातीचा एक्स-रे किंवा थुंकीची तपासणी करण्याची गरज आहे का?']
            }
        },
        'brain': {
            'organ_name': {'en': 'Neurological & Endocrine System (Brain / Thyroid)', 'hi': 'मस्तिष्क एवं थायरॉयड तंत्र', 'mr': 'मेंदू व थायरॉईड संस्था'},
            'analogy': {
                'en': 'Your brain and thyroid act like the thermostat and electrical command grid of the body, setting metabolic speed, nerve clarity, and daily energy rhythm.',
                'hi': 'मस्तिष्क और थायरॉयड शरीर के थर्मोस्टेट और नियंत्रण केंद्र हैं, जो ऊर्जा, याददाश्त और नसों की सक्रियता तय करते हैं।',
                'mr': 'मेंदू व थायरॉईड ग्रंथी शरीराच्या नियंत्रण केंद्राप्रमाणे काम करून चयापचय वेग, स्मरणशक्ती व ऊर्जा संतुलित ठेवतात.'
            },
            'mechanism': {
                'en': 'Imbalances in TSH/T3/T4 hormones or B12/Folate slow or over-stimulate cellular energy production and nerve myelin insulation.',
                'hi': 'TSH, T3/T4 हार्मोन या विटामिन B12 के असंतुलन से चयापचय व नसों की कार्यक्षमता प्रभावित होती है।',
                'mr': 'TSH, T3/T4 संप्रेरके किंवा व्हिटॅमिन B12 मधील असंतुलनामुळे चयापचय व मज्जातंतूंचे कार्य मंदावते किंवा वेगवान होते.'
            },
            'symptoms': {
                'en': ['Unexplained fatigue, lethargy, or sudden weight shift', 'Tingling/numbness in hands & feet or brain fog', 'Heat/cold intolerance or palpitations'],
                'hi': ['अकारण थकान, आलस्य या अचानक वजन बदलना', 'हाथ-पैरों में झनझनाहट, सुन्नपन या एकाग्रता में कमी', 'अधिक ठंड/गर्मी लगना या धड़कन बढ़ना'],
                'mr': ['अकारण थकवा, सुस्ती किंवा वजनात अचानक बदल', 'हात-पायांना मुंग्या येणे किंवा विसरभोळेपणा', 'जास्त थंडी/उष्णता जाणवणे किंवा छातीत धडधडणे']
            },
            'foods_to_eat': {
                'en': ['Iodized salt in moderation, Brazil nuts (selenium), dairy/curd, fortified cereals, walnuts, and leafy greens.'],
                'hi': ['संतुलित आयोडीन नमक, दूध-दही, अखरोट, साबुत अनाज और हरी सब्जियां।'],
                'mr': ['योग्य प्रमाणात आयोडीनयुक्त मीठ, दूध-दही, अक्रोड, अंडी/पनीर व हिरव्या पालेभाज्या.']
            },
            'foods_to_avoid': {
                'en': ['Irregular meal skipping, heavy ultra-processed soy snacks right around thyroid medicine, and excess caffeine.'],
                'hi': ['दवा के तुरंत बाद सोया/कैफीन का सेवन और अनियमित खान-पान।'],
                'mr': ['थायरॉईडच्या गोळीनंतर लगेच सोया पदार्थ व अति चहा/कॉफी टाळा.']
            },
            'lifestyle': {
                'en': ['Take thyroid medication on an empty stomach at the same morning time if prescribed, get 7-8 hours sleep, and re-test in 6-8 weeks.'],
                'hi': ['यदि दवा दी गई हो तो रोज सुबह खाली पेट एक ही समय पर लें, पर्याप्त नींद लें और 6-8 हफ्ते में पुनः जांच कराएं।'],
                'mr': ['औषध सुरू असल्यास दररोज सकाळी उपाशीपोटी एकाच वेळी घ्या, ७-८ तास झोप घ्या व ६-८ आठवड्यांनी तपासणी करा.']
            },
            'doctor_questions': {
                'en': ['1. Do I need thyroid hormone adjustment or Vitamin B12 supplementation?', '2. When should I repeat my TSH / Free T4 / B12 panel?'],
                'hi': ['1. क्या मुझे थायरॉयड दवा या विटामिन B12 सप्लीमेंट की जरूरत है?', '2. मुझे अगली जांच कितने दिनों बाद करानी चाहिए?'],
                'mr': ['1. मला थायरॉईड गोळीच्या डोसमध्ये बदल किंवा व्हिटॅमिन B12 ची गरज आहे का?', '2. पुढील तपासणी किती दिवसांनी करावी?']
            }
        }
    }

    # Fallback cleanly to brain/lungs/heart dynamically based on organ match
    organ_data = ORGAN_KNOWLEDGE.get(affected_organ, ORGAN_KNOWLEDGE['heart'])
    # Direction-aware override for Hypoglycemia so low sugar never shows diabetes sugar-avoidance advice
    if affected_organ == 'pancreas' and 'hypoglycemia' in (condition_name or '').lower():
        organ_data = {
            **organ_data,
            'mechanism': {
                'en': 'Your blood test shows low glycemic levels (Hypoglycemia — glucose below the safe physiological floor of 70 mg/dL). Without adequate circulating glucose, brain and muscle cells experience an immediate energy shortage, triggering weakness, dizziness, tremor, and sweating.',
                'hi': 'आपकी रिपोर्ट में ब्लड शुगर सामान्य सीमा (70 mg/dL) से कम पाई गई है (हाइपोग्लाइसीमिया)। पर्याप्त ग्लूकोज न मिलने से दिमाग और मांसपेशियों को ऊर्जा की कमी होती है, जिससे कमजोरी, चक्कर, पसीना और कंपकंपी हो सकती है।',
                'mr': 'तुमच्या तपासणीत रक्तातील साखर सुरक्षित मर्यादेपेक्षा (७० mg/dL) कमी आढळली आहे (हायपोग्लायसेमिया). मेंदू व स्नायूंना पुरेशी ऊर्जा न मिळाल्यामुळे चक्कर येणे, थरथर कापणे, घाम येणे व अशक्तपणा जाणवतो.'
            },
            'symptoms': {
                'en': [
                    'Sudden dizziness, lightheadedness, or feeling faint',
                    'Shakiness, trembling hands, and sudden cold sweats',
                    'Rapid heartbeat / palpitations and acute anxiety',
                    'Intense sudden hunger or blurred vision',
                    'Difficulty concentrating or sudden fatigue'
                ],
                'hi': [
                    'अचानक चक्कर आना या आंखों के आगे अंधेरा छाना',
                    'हाथों में कंपकंपी और अचानक ठंडा पसीना आना',
                    'दिल की धड़कन तेज होना और घबराहट',
                    'अचानक तेज भूख लगना या धुंधला दिखना',
                    'ध्यान केंद्रित करने में कठिनाई या अचानक कमजोरी'
                ],
                'mr': [
                    'अचानक चक्कर येणे किंवा डोळ्यांसमोर अंधारी येणे',
                    'हात थरथरणे आणि अचानक थंड घाम येणे',
                    'हृदयाचे ठोके वाढणे आणि अस्वस्थ वाटणे',
                    'अचानक खूप भूक लागणे किंवा धूसर दिसणे',
                    'एकाग्रता कमी होणे किंवा अचानक गळून गेल्यासारखे वाटणे'
                ]
            },
            'foods_to_eat': {
                'en': [
                    'If experiencing acute symptoms (<70 mg/dL): take 15g fast-acting sugar (glucose tablets, half cup fruit juice, 2-3 dates, or 1 tbsp honey) and recheck in 15 minutes',
                    'Follow up with slow-release complex carbs + protein (whole wheat toast with peanut butter, oats with nuts, dal-roti, or curd)',
                    'Eat small balanced meals every 3–4 hours rather than skipping breakfast or lunch',
                    'Keep healthy emergency carbs handy (bananas, dates, roasted chana)'
                ],
                'hi': [
                    'तुरंत राहत (<70 mg/dL लक्षण होने पर): आधा गिलास फलों का जूस, 2-3 खजूर, ग्लूकोज या 1 चम्मच शहद लें और 15 मिनट बाद शुगर जांचें',
                    'इसके बाद जटिल कार्बोहाइड्रेट और प्रोटीन युक्त भोजन लें (दलिया-दही, दाल-रोटी, मूंगफली या अंडा)',
                    'हर 3-4 घंटे में थोड़ा-थोड़ा संतुलित भोजन करें और नाश्ता कभी न छोड़ें',
                    'बाहर जाते समय केला, खजूर या भुना चना साथ रखें'
                ],
                'mr': [
                    'तातडीचे लक्षण (<७० mg/dL) असल्यास: अर्धा कप फळांचा रस, २-३ खजूर, ग्लुकोज किंवा १ चमचा मध घ्या आणि १५ मिनिटांनी पुन्हा तपासा',
                    'त्यानंतर प्रथिने व पौष्टिक आहार घ्या (डाळ-पोळी, ओट्स, दही-भाकरी किंवा शेंगदाणे)',
                    'दर ३-४ तासांनी थोडे-थोडे नियमित जेवण करा; सकाळचा नाश्ता अजिबात टाळू नका',
                    'प्रवासात केळी, खजूर किंवा भाजलेले चणे जवळ ठेवा'
                ]
            },
            'foods_to_avoid': {
                'en': [
                    'Skipping meals or prolonged overnight/daytime fasting without medical advice',
                    'Alcohol consumption on an empty stomach (can trigger dangerous delayed hypoglycemia)',
                    'Heavy exercise without an energy snack beforehand',
                    'Unsupervised dose escalation of any diabetes/glucose-lowering medication'
                ],
                'hi': [
                    'बिना डॉक्टर की सलाह के लंबे समय तक भूखे रहना या उपवास करना',
                    'खाली पेट शराब का सेवन (गंभीर लो शुगर का खतरा)',
                    'बिना कुछ खाए अचानक भारी व्यायाम करना',
                    'शुगर कम करने की किसी भी दवा की खुराक खुद से बढ़ाना'
                ],
                'mr': [
                    'दीर्घकाळ उपाशी राहणे किंवा जेवण टाळणे',
                    'रिकाम्या पोटी मद्यपान करणे (धोकादायक लो शुगर होऊ शकते)',
                    'काहीही न खाता अचानक तीव्र व्यायाम करणे',
                    'डॉक्टरांच्या सल्ल्याशिवाय साखर कमी करण्याच्या गोळ्यांचा डोस घेणे'
                ]
            },
            'lifestyle': {
                'en': [
                    'Follow the 15-15 Rule during any low dip: 15g fast carbs, wait 15 minutes, then re-test glucose.',
                    'Maintain regular meal timing every 3–4 hours with fiber + protein.',
                    'Review any glucose-lowering medications with your physician if fasting dips occur repeatedly.'
                ],
                'hi': [
                    'शुगर कम होने पर 15-15 नियम अपनाएं: 15 ग्राम मीठा/ग्लूकोज लें और 15 मिनट बाद पुनः जांच करें।',
                    'हर 3-4 घंटे में नियमित व संतुलित आहार लें।',
                    'बार-बार सुबह शुगर कम हो तो अपनी दवाओं की डॉक्टर से समीक्षा कराएं।'
                ],
                'mr': [
                    'साखर कमी झाल्यास १५-१५ नियम पाळा: १५ ग्रॅम ग्लुकोज घेऊन १५ मिनिटांनी पुन्हा तपासा.',
                    'दर ३-४ तासांनी नियमित वेळेवर सकस आहार घ्या.',
                    'वारंवार उपाशीपोटी साखर कमी येत असल्यास डॉक्टरांकडून औषधांची तपासणी करून घ्या.'
                ]
            },
            'doctor_questions': {
                'en': [
                    '1. What caused my fasting blood glucose to drop below 70 mg/dL (Hypoglycemia)?',
                    '2. Could prolonged fasting intervals, diet timing, or medication be triggering these low dips?',
                    '3. Should I check fasting insulin, cortisol, or repeat a lab glucose test?'
                ],
                'hi': [
                    '1. मेरी फास्टिंग ब्लड शुगर 70 mg/dL से कम (हाइपोग्लाइसीमिया) क्यों आई?',
                    '2. क्या लंबे समय तक भूखे रहने या किसी दवा के कारण शुगर कम हो रही है?',
                    '3. क्या मुझे दोबारा ब्लड शुगर या अन्य हार्मोन जांच करानी चाहिए?'
                ],
                'mr': [
                    '1. माझी उपाशीपोटी साखर ७० mg/dL पेक्षा कमी (हायपोग्लायसेमिया) का आली?',
                    '2. जास्त वेळ उपाशी राहिल्यामुळे किंवा औषधांमुळे साखर कमी होत आहे का?',
                    '3. मला पुन्हा साखर तपासणी किंवा इतर वैद्यकीय चाचण्या करण्याची गरज आहे का?'
                ]
            }
        }
    organ_display = organ_data['organ_name']

    # Build abnormal findings list
    findings_list = []
    for p in abnormal_parameters:
        findings_list.append({
            'name': p.get('name', ''),
            'value': p.get('value', 0),
            'unit': p.get('unit', ''),
            'reference': p.get('reference_range', ''),
            'status': p.get('status', 'High'),
            'what_it_does': p.get('meaning', {}).get('en', ''),
            'why_it_changed': p.get('guidance', {}).get('en', '')
        })

    abnormal_bullets_en = "\n".join([f"• {p['name']}: {p['value']} {p['unit']} (Standard Safe Range: {p['reference_range']}) — {p['status']}" for p in abnormal_parameters])
    abnormal_bullets_hi = "\n".join([f"• {p['name']}: {p['value']} {p['unit']} (सामान्य सीमा: {p['reference_range']}) — {p['status']}" for p in abnormal_parameters])
    abnormal_bullets_mr = "\n".join([f"• {p['name']}: {p['value']} {p['unit']} (सुरक्षित संदर्भ मर्यादा: {p['reference_range']}) — {p['status']}" for p in abnormal_parameters])

    # Construct rich, multi-paragraph plain text explanations (NO # or raw markdown markers)
    full_narrative_en = (
        f"CLINICAL SUMMARY: {condition_name}\n\n"
        f"Primary Affected Body Part: {organ_display['en']}\n\n"
        f"How This Organ Normally Works in Your Body:\n"
        f"{organ_data['analogy']['en']}\n\n"
        f"What Happened in Your Body:\n"
        f"{organ_data['mechanism']['en']}\n\n"
        f"Detected Parameter Deviations:\n"
        f"{abnormal_bullets_en}\n\n"
        f"Specialist Recommendation: Consult a certified {specialist} to discuss targeted therapeutic steps and confirm clinical progress."
    )

    full_narrative_hi = (
        f"स्वास्थ्य विश्लेषण सारांश: {condition_name}\n\n"
        f"मुख्य प्रभावित अंग: {organ_display['hi']}\n\n"
        f"यह अंग सामान्य रूप से कैसे काम करता है:\n"
        f"{organ_data['analogy']['hi']}\n\n"
        f"आपके शरीर में क्या हुआ है:\n"
        f"{organ_data['mechanism']['hi']}\n\n"
        f"परिवर्तित जांच मापदंड:\n"
        f"{abnormal_bullets_hi}\n\n"
        f"विशेषज्ञ डॉक्टर की सलाह: कृपया आगे के मार्गदर्शन और उचित उपचार के लिए {specialist} से परामर्श अवश्य लें।"
    )

    full_narrative_mr = (
        f"आरोग्य विश्लेषण अहवाल: {condition_name}\n\n"
        f"नेमका बाधित अवयव: {organ_display['mr']}\n\n"
        f"हा अवयव सामान्यतः कसा कार्य करतो:\n"
        f"{organ_data['analogy']['mr']}\n\n"
        f"तुमच्या शरीरात नेमके काय घडले:\n"
        f"{organ_data['mechanism']['mr']}\n\n"
        f"मर्यादेबाहेर गेलेले तपासणी घटक:\n"
        f"{abnormal_bullets_mr}\n\n"
        f"डॉक्टरांचा सल्ला: कृपया पुढील योग्य उपचारांसाठी तज्ज्ञ {specialist} यांचा सल्ला घ्यावा."
    )

    simple_exp = {
        'en': full_narrative_en,
        'hi': full_narrative_hi,
        'mr': full_narrative_mr
    }

    comprehensive = {
        'en': {
            'status': 'action_recommended',
            'overview': full_narrative_en,
            'organ_analogy': organ_data['analogy']['en'],
            'what_happened': organ_data['mechanism']['en'],
            'abnormal_findings': findings_list,
            'symptoms': organ_data['symptoms']['en'],
            'foods_to_eat': organ_data['foods_to_eat']['en'],
            'foods_to_avoid': organ_data['foods_to_avoid']['en'],
            'lifestyle_routine': organ_data['lifestyle']['en'],
            'doctor_questions': organ_data['doctor_questions']['en']
        },
        'hi': {
            'status': 'action_recommended',
            'overview': full_narrative_hi,
            'organ_analogy': organ_data['analogy']['hi'],
            'what_happened': organ_data['mechanism']['hi'],
            'abnormal_findings': findings_list,
            'symptoms': organ_data['symptoms']['hi'],
            'foods_to_eat': organ_data['foods_to_eat']['hi'],
            'foods_to_avoid': organ_data['foods_to_avoid']['hi'],
            'lifestyle_routine': organ_data['lifestyle']['hi'],
            'doctor_questions': organ_data['doctor_questions']['hi']
        },
        'mr': {
            'status': 'action_recommended',
            'overview': full_narrative_mr,
            'organ_analogy': organ_data['analogy']['mr'],
            'what_happened': organ_data['mechanism']['mr'],
            'abnormal_findings': findings_list,
            'symptoms': organ_data['symptoms']['mr'],
            'foods_to_eat': organ_data['foods_to_eat']['mr'],
            'foods_to_avoid': organ_data['foods_to_avoid']['mr'],
            'lifestyle_routine': organ_data['lifestyle']['mr'],
            'doctor_questions': organ_data['doctor_questions']['mr']
        }
    }

    return simple_exp, comprehensive, ocr_status


def analyze_blood_test(text: str, filename: str = "", manual_data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Analyzes Laboratory Blood Tests (CBC, Sugar, Lipids, LFT, KFT, Electrolytes, Thyroid, and custom biomarkers)."""
    from services.ocr_service import MEDICAL_DICTIONARY, parse_medical_report_text

    parameters, multilingual_summary = parse_medical_report_text(text, manual_data=manual_data)

    # If no numeric biomarkers matched, check if text holds qualitative clinical findings (e.g. Dengue/Typhoid Positive, Impression: UTI)
    if len(parameters) == 0 and text and text.strip():
        qualitative_finding = _analyze_unmatched_clinical_text('blood_test', text, filename)
        if qualitative_finding:
            qualitative_finding['parameters'] = []
            qualitative_finding['multilingual_summary'] = multilingual_summary
            return qualitative_finding

    # Track organ deviation scores to accurately identify the primary affected body part
    organ_scores = {
        'bones': 0,
        'kidneys': 0,
        'liver': 0,
        'pancreas': 0,
        'heart': 0,
        'lungs': 0,
        'brain': 0
    }
    
    abnormal_parameters = []
    condition_entries = []  # List of (organ, is_critical, label) so condition_name aligns with affected_organ
    high_critical = False

    def _add_condition(organ_tag, label, is_crit=False):
        if not any(lbl == label for _, _, lbl in condition_entries):
            condition_entries.append((organ_tag, is_crit, label))

    for p in parameters:
        key = p.get('key', '')
        val = p.get('value', 0)
        status = p.get('status', 'Normal')
        organ = p.get('associated_organ', 'heart')

        if status != 'Normal':
            abnormal_parameters.append(p)
            weight = 2 if status in ['High', 'Low', 'Abnormal'] else 1
            if organ in organ_scores:
                organ_scores[organ] += weight

            # Critical threshold checks
            if key == 'platelets' and val < 0.2:  # < 20,000 / cu mm
                high_critical = True
                _add_condition('liver', 'Critical Thrombocytopenia (Risk of spontaneous hemorrhage)', True)
                organ_scores['liver'] += 10
            elif key == 'hemoglobin' and val < 6.5:
                high_critical = True
                _add_condition('heart', 'Severe Life-Threatening Anemia', True)
                organ_scores['heart'] += 10
            elif key in ('glucose_fasting', 'glucose_pp', 'glucose_random') and val < 54:
                high_critical = True
                _add_condition('pancreas', 'Critical Hypoglycemia (Dangerously Low Blood Sugar)', True)
                organ_scores['pancreas'] += 10
            elif key in ('glucose_fasting', 'glucose_pp', 'glucose_random') and val > 250:
                high_critical = True
                _add_condition('pancreas', 'Severe Hyperglycemia / Diabetic Ketoacidosis Risk', True)
                organ_scores['pancreas'] += 10
            elif key == 'creatinine' and val > 3.5:
                high_critical = True
                _add_condition('kidneys', 'Severe Acute / Chronic Renal Impairment', True)
                organ_scores['kidneys'] += 10
            elif key == 'potassium' and (val >= 6.0 or val < 2.8):
                high_critical = True
                _add_condition('kidneys', 'Critical Electrolyte Imbalance (Hyperkalemia / Hypokalemia)', True)
                organ_scores['kidneys'] += 10
            elif key == 'sodium' and (val < 122 or val > 158):
                high_critical = True
                _add_condition('kidneys', 'Critical Sodium Imbalance (Severe Hyponatremia / Hypernatremia)', True)
                organ_scores['kidneys'] += 10
            elif key == 'troponin' and val > 0.04:
                high_critical = True
                _add_condition('heart', 'Acute Myocardial Injury / Troponin Elevation', True)
                organ_scores['heart'] += 10
            elif key == 'calcium' and val < 7.0:
                high_critical = True
                _add_condition('bones', 'Severe Hypocalcemia / Bone Mineral Crisis', True)
                organ_scores['bones'] += 10

            # Organ-specific, direction-aware conditions
            if key in ['calcium', 'alkaline_phosphatase', 'vitamin_d', 'phosphorus']:
                organ_scores['bones'] += 3
                cond_lbl = 'Hypercalcemia / Elevated Bone Mineral Turnover' if (key == 'calcium' and status == 'High') else 'Bone Mineral Deficiency / Altered Bone Turnover'
                _add_condition('bones', cond_lbl)
            elif key in ['glucose_fasting', 'glucose_pp', 'glucose_random', 'hba1c']:
                organ_scores['pancreas'] += 3
                if status == 'Low' and key != 'hba1c':
                    _add_condition('pancreas', 'Hypoglycemia (Low Blood Sugar)')
                else:
                    _add_condition('pancreas', 'Type 2 Diabetes / Glycemic Dysregulation')
            elif key in ['amylase', 'lipase']:
                organ_scores['pancreas'] += 4
                cond_lbl = 'Low Pancreatic Enzyme Variance' if status == 'Low' else 'Pancreatic Enzyme Elevation (Pancreatic Stress)'
                _add_condition('pancreas', cond_lbl)
            elif key in ['cholesterol', 'triglycerides', 'ldl', 'hdl', 'vldl', 'homocysteine', 'troponin', 'ckmb', 'd_dimer']:
                organ_scores['heart'] += 3
                if key == 'd_dimer':
                    cond_lbl = 'Coagulation / Thrombotic Marker Elevation (D-Dimer)'
                elif key in ('troponin', 'ckmb') and status == 'High':
                    cond_lbl = 'Myocardial Injury / Cardiac Enzyme Elevation'
                elif key == 'hdl' and status == 'Low':
                    cond_lbl = 'Low HDL Cholesterol (Reduced Cardioprotective Lipid)'
                else:
                    cond_lbl = 'Hyperlipidemia / Cardiovascular Atheroma Risk'
                _add_condition('heart', cond_lbl)
            elif key in ['sgpt', 'sgot', 'bilirubin_total', 'bilirubin_direct', 'total_protein', 'albumin', 'ggt', 'inr']:
                organ_scores['liver'] += 3
                if key in ('albumin', 'total_protein') and status == 'Low':
                    cond_lbl = 'Hypoalbuminemia / Hepatic Synthetic Strain'
                elif key in ('bilirubin_total', 'bilirubin_direct') and status == 'High':
                    cond_lbl = 'Hyperbilirubinemia (Jaundice Risk) / Liver Strain'
                else:
                    cond_lbl = 'Hepatic Dysfunction / Elevated Liver Enzymes'
                _add_condition('liver', cond_lbl)
            elif key in ['creatinine', 'blood_urea', 'bun', 'uric_acid', 'egfr', 'sodium', 'potassium', 'chloride']:
                organ_scores['kidneys'] += 3
                if key in ['sodium', 'potassium', 'chloride']:
                    cond_lbl = 'Electrolyte Deficiency (Hyponatremia / Hypokalemia)' if status == 'Low' else 'Electrolyte Excess / Renal Balance Shift'
                elif key == 'uric_acid' and status == 'High':
                    cond_lbl = 'Hyperuricemia / Gout & Renal Strain'
                else:
                    cond_lbl = 'Renal Biomarker Elevation / Kidney Strain'
                _add_condition('kidneys', cond_lbl)
            elif key in ['hemoglobin', 'rbc', 'hematocrit', 'mcv', 'mch', 'mchc', 'rdw', 'ferritin']:
                organ_scores['heart'] += 2
                if status == 'High' and key in ('hemoglobin', 'rbc', 'hematocrit', 'ferritin'):
                    _add_condition('heart', 'Elevated Hemoglobin / Polycythemia Risk')
                else:
                    _add_condition('heart', 'Anemia (Nutritional / Microcytic)')
            elif key in ['wbc', 'esr', 'crp', 'neutrophils', 'lymphocytes', 'eosinophils']:
                organ_scores['lungs'] += 3
                cond_lbl = 'Leukopenia / Reduced White Cell Count' if status == 'Low' else 'Inflammatory / Leukocyte Elevation'
                _add_condition('lungs', cond_lbl)
            elif key in ['tsh', 't3', 't4', 'vitamin_b12']:
                organ_scores['brain'] += 3
                if key == 'vitamin_b12' and status == 'Low':
                    cond_lbl = 'Vitamin B12 Deficiency / Neuropathy Risk'
                elif (key == 'tsh' and status == 'Low') or (key in ('t3', 't4') and status == 'High'):
                    cond_lbl = 'Hyperthyroidism (Overactive Thyroid Risk)'
                elif (key == 'tsh' and status == 'High') or (key in ('t3', 't4') and status == 'Low'):
                    cond_lbl = 'Hypothyroidism (Underactive Thyroid Risk)'
                else:
                    cond_lbl = 'Thyroid / Neurological Imbalance'
                _add_condition('brain', cond_lbl)
            elif key == 'platelets':
                organ_scores['liver'] += 3
                cond_lbl = 'Thrombocytopenia (Low Platelet Count)' if status == 'Low' else 'Thrombocytosis (Elevated Platelet Count)'
                _add_condition('liver', cond_lbl)
            else:
                # Dynamic condition candidate for ANY new/unlisted custom biomarker!
                if organ in organ_scores:
                    organ_scores[organ] += 3
                dyn_cond = f"{status} {p.get('name', 'Biomarker')} Variance"
                _add_condition(organ, dyn_cond)

    condition_candidates = [lbl for _, _, lbl in condition_entries]

    # Determine primary affected body part
    abnormal_count = len(abnormal_parameters)
    best_organ = max(organ_scores, key=organ_scores.get)
    if organ_scores[best_organ] > 0:
        affected_organ = best_organ
    elif len(parameters) > 0:
        affected_organ = parameters[0].get('associated_organ') or 'general'
    else:
        affected_organ = 'general'

    # Ensure primary condition matches affected_organ (critical conditions always take priority)
    ordered_conditions = []
    for org_tag, is_crit, lbl in condition_entries:
        if is_crit and lbl not in ordered_conditions:
            ordered_conditions.append(lbl)
    for org_tag, is_crit, lbl in condition_entries:
        if org_tag == affected_organ and lbl not in ordered_conditions:
            ordered_conditions.append(lbl)
    for org_tag, is_crit, lbl in condition_entries:
        if lbl not in ordered_conditions:
            ordered_conditions.append(lbl)
    condition_candidates = ordered_conditions

    # Severity decision
    if len(parameters) == 0:
        severity = 'Verification Needed'
        urgency = 'Image received. Select the scan type (e.g. X-Ray / Fracture) or confirm lab values in Quick Biomarker Entry.'
    elif high_critical:
        severity = 'Critical'
        urgency = 'CRITICAL: Urgent physician evaluation required immediately'
    elif abnormal_count >= 4 or any('Severe' in c for c in condition_candidates):
        severity = 'Severe'
        urgency = 'Specialist review needed within 24-48 hours'
    elif abnormal_count >= 2:
        severity = 'Moderate'
        urgency = 'Scheduled doctor consultation recommended'
    elif abnormal_count == 1:
        severity = 'Mild'
        urgency = 'Mild variance; lifestyle & dietary adjustments advised'
    else:
        severity = 'Normal'
        urgency = 'All evaluated biomarkers are within standard reference intervals'

    if len(parameters) == 0:
        condition_name = 'Report Received - Scan Type or Biomarker Entry Required'
    elif not condition_candidates:
        condition_name = 'Optimal Baseline Health Profile'
    else:
        secondary_lbl = next(
            (lbl for org_tag, _, lbl in condition_entries if org_tag != affected_organ and lbl != condition_candidates[0]),
            None
        )
        condition_name = f"{condition_candidates[0]} + {secondary_lbl}" if secondary_lbl else condition_candidates[0]

    # Map specialist based on exact affected body part (never blame heart on empty/general docs)
    if len(parameters) == 0 or affected_organ == 'general':
        specialist = 'General Physician (Report Review)'
        qualification = 'MBBS or MD (General Medicine)'
        reason = 'Automated text/biomarker extraction was limited for this image. Choose the X-Ray / body region or enter numeric values in Quick Entry.'
    elif affected_organ == 'bones':
        specialist = 'Orthopedic Surgeon / Bone Specialist'
        qualification = 'MBBS + MS (Orthopaedics) or DNB (Orthopaedics)'
        reason = 'Comprehensive bone density evaluation, calcium-vitamin D homeostasis, and skeletal fracture prevention.'
    elif affected_organ == 'pancreas':
        specialist = 'Diabetologist / Endocrinologist'
        qualification = 'MBBS + MD (Medicine) + DM (Endocrinology) or Dip. Diab'
        reason = 'Comprehensive glycemic monitoring, HbA1c optimization, and microvascular complication prevention.'
    elif affected_organ == 'liver':
        specialist = 'Gastroenterologist / Hepatologist'
        qualification = 'MBBS + MD + DM (Gastroenterology)'
        reason = 'Investigation of liver enzyme elevation, viral screen, and hepatic metabolic recovery.'
    elif affected_organ == 'kidneys':
        specialist = 'Nephrologist'
        qualification = 'MBBS + MD + DM (Nephrology)'
        reason = 'Glomerular filtration assessment, electrolytes balancing, and renal preservation protocols.'
    elif affected_organ == 'lungs':
        specialist = 'Pulmonologist / General Physician'
        qualification = 'MBBS + MD (Pulmonary Medicine) or MD (Medicine)'
        reason = 'Evaluation of inflammatory markers, respiratory function, and infection management.'
    elif affected_organ == 'brain':
        specialist = 'Neurologist / Endocrinologist'
        qualification = 'MBBS + MD + DM (Neurology / Endocrinology)'
        reason = 'Thyroid gland regulation, neurological vitamin optimization, and metabolic recovery.'
    else:
        specialist = 'Cardiologist / General Physician'
        qualification = 'MBBS + MD (General Medicine) / DM (Cardiology)'
        reason = 'Lipid profile management, cardiovascular risk score calculation, and blood pressure control.'

    # Refine specialist & reasoning according to disease severity
    from services.doctor_recommendation_service import resolve_severity_specialist_text
    sev_specialist = resolve_severity_specialist_text(
        affected_organ=affected_organ,
        severity=severity,
        default_specialist=specialist,
        default_qualification=qualification,
        default_reason=reason,
    )
    specialist = sev_specialist['specialist_recommended']
    qualification = sev_specialist['specialist_qualification']
    reason = sev_specialist['specialist_reason']
    care_level = sev_specialist['care_level']
    consultation_window = sev_specialist['consultation_window']
    severity_tier = sev_specialist['severity_tier']

    organ_names_display = {
        'bones': {'en': 'Skeletal System (Bones & Joints)', 'hi': 'कंकाल तंत्र (हड्डियां व जोड़)', 'mr': 'हाडे व सांगाडा (अस्थी संस्था)'},
        'kidneys': {'en': 'Kidneys (Renal Filtration)', 'hi': 'गुर्दे (किडनी)', 'mr': 'मूत्रपिंड (किडनी)'},
        'liver': {'en': 'Liver (Hepatic System)', 'hi': 'यकृत (लिवर)', 'mr': 'यकृत (लिव्हर)'},
        'pancreas': {'en': 'Pancreas (Endocrine System)', 'hi': 'अग्न्याशय (पैंक्रियाज)', 'mr': 'स्वादुपिंड (इन्सुलिन नियंत्रण)'},
        'heart': {'en': 'Cardiovascular System (Heart & Vessels)', 'hi': 'हृदय व रक्तवाहिनियां', 'mr': 'हृदय व रक्तवाहिन्या'},
        'lungs': {'en': 'Respiratory System (Lungs)', 'hi': 'श्वसन तंत्र (फेफड़े)', 'mr': 'श्वसन संस्था (फुफ्फुसे)'},
        'brain': {'en': 'Neurological & Endocrine System (Brain / Thyroid)', 'hi': 'मस्तिष्क व तंत्रिका तंत्र', 'mr': 'मेंदू व मज्जासंस्था'},
        'general': {'en': 'General Clinical Evaluation (Verification Needed)', 'hi': 'सामान्य चिकित्सा जांच (सत्यापन आवश्यक)', 'mr': 'सामान्य वैद्यकीय तपासणी (पडताळणी आवश्यक)'}
    }

    display_organ = organ_names_display.get(affected_organ, {'en': affected_organ.capitalize(), 'hi': affected_organ, 'mr': affected_organ})

    # Generate the comprehensive multi-section explanation
    simple_explanation, comprehensive_explanation, ocr_status = build_comprehensive_biomarker_explanation(
        affected_organ=affected_organ,
        condition_name=condition_name,
        abnormal_parameters=abnormal_parameters,
        all_parameters=parameters,
        specialist=specialist,
        severity=severity
    )

    primary_finding = (
        f"Evaluated {len(parameters)} biomarkers in {display_organ['en']}: {abnormal_count} parameter(s) outside standard physiological intervals."
        if len(parameters) > 0 else
        "Document uploaded successfully; select an imaging modality / bone region or enter numeric test values in Quick Entry."
    )

    return {
        'modality': 'blood_test',
        'modality_display': 'Clinical Report Review' if len(parameters) == 0 else 'Blood Investigation / Clinical Pathology',
        'condition_name': condition_name,
        'affected_organ': affected_organ,
        'organ_display': display_organ['en'],
        'severity': severity,
        'urgency': urgency,
        'primary_finding': primary_finding,
        'simple_explanation': simple_explanation,
        'comprehensive_explanation': comprehensive_explanation,
        'parameters': parameters,
        'multilingual_summary': multilingual_summary,
        'specialist_recommended': specialist,
        'specialist_qualification': qualification,
        'specialist_reason': reason,
        'care_level': care_level,
        'consultation_window': consultation_window,
        'severity_tier': severity_tier,
        'recommended_organ_3d': None if affected_organ == 'general' else affected_organ,
        'ocr_status': ocr_status
    }


# ==============================================================================
# 3. UNIFIED REPORT ANALYSIS DISPATCHER
# ==============================================================================

def process_medical_report(
    text: str,
    filename: str = "",
    user_specified_modality: Optional[str] = None,
    manual_data: Optional[Dict[str, Any]] = None,
    is_radiograph: bool = False,
    bone_part_hint: Optional[str] = None,
    visual_bone_part: Optional[str] = None,
    visual_anatomy: Optional[Dict[str, Any]] = None,
    file_info: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Unified entry point for medical report analysis:
    1. Identifies modality (X-Ray, MRI, CT, USG, ECG, Urine test, Blood test).
    2. Dispatches cleanly without cross-request contamination.
    3. Runs independent anatomical consistency validation before returning final output.
    4. Separates extracted original observations from AI-generated explanations & safety limits.
    """
    from services.validation_service import validate_radiology_output
    from services.radiology_service import has_validated_radiology_model
    from services.ocr_service import extract_clinical_metadata

    request_analysis_id = str(uuid.uuid4())
    has_manual_values = bool(manual_data and any(
        (isinstance(v, list) and len(v) > 0) or (not isinstance(v, list) and v is not None and str(v).strip() != '')
        for v in manual_data.values()
    ))
    raw_explicit_mod = user_specified_modality.strip().lower() if isinstance(user_specified_modality, str) else ''
    explicit_mod = MODALITY_ALIASES.get(raw_explicit_mod)
    auto_detected = detect_report_modality(text, filename, is_radiograph=is_radiograph)

    if has_manual_values and explicit_mod is None and not is_radiograph:
        modality = 'blood_test'
    elif bone_part_hint and str(bone_part_hint).strip().lower() not in ('', 'auto', 'general') and explicit_mod is None:
        modality = 'xray'
    elif explicit_mod:
        modality = explicit_mod
    elif is_radiograph or auto_detected in ('xray', 'mri', 'ct_scan', 'ultrasound', 'ecg'):
        modality = 'xray' if (is_radiograph and auto_detected in ('blood_test', 'urine_test')) else auto_detected
    elif has_manual_values:
        modality = 'blood_test'
    else:
        modality = auto_detected

    # Privacy guard: never log filenames/text containing patient identifiers
    safe_ext = (os.path.splitext(filename or '')[1].lstrip('.').upper() or 'TEXT')
    logger.info(
        f"Processing report id={request_analysis_id[:8]} ext={safe_ext} modality={modality} "
        f"is_radiograph={is_radiograph} hint_set={bool(bone_part_hint)}"
    )

    if modality == 'xray':
        result = analyze_xray(
            text,
            filename,
            bone_part_hint=bone_part_hint,
            is_radiograph=is_radiograph,
            visual_bone_part=visual_bone_part,
            visual_anatomy=visual_anatomy,
        )
    elif modality == 'mri':
        result = analyze_mri(text, filename)
    elif modality == 'ct_scan':
        result = analyze_ct(text, filename)
    elif modality == 'ultrasound':
        result = analyze_ultrasound(text, filename)
    elif modality == 'ecg':
        result = analyze_ecg(text, filename)
    elif modality == 'urine_test':
        result = analyze_blood_test(text, filename, manual_data=manual_data)
        result['modality'] = 'urine_test'
        result['modality_display'] = 'Urine Routine / Urinalysis Report'
        if result.get('affected_organ') == 'general' and result.get('parameters'):
            result['affected_organ'] = 'kidneys'
            result['recommended_organ_3d'] = 'kidneys'
    else:
        result = analyze_blood_test(text, filename, manual_data=manual_data)

    # Independent anatomical consistency validation gate BEFORE doctor lookup and final payload
    result = validate_radiology_output(
        result,
        visual_anatomy=visual_anatomy,
        text=text,
        filename=filename,
        explicit_hint=bone_part_hint,
        is_radiograph=is_radiograph,
    )

    # Attach severity-calibrated specialist guidance & live verified doctor suggestions
    from services.doctor_recommendation_service import (
        resolve_severity_specialist_text,
        get_severity_based_doctor_recommendations,
    )

    if 'severity_tier' not in result or result.get('validation', {}).get('status') == 'failed_blocked':
        sev_tuned = resolve_severity_specialist_text(
            affected_organ=result.get('affected_organ') or 'general',
            severity=result.get('severity', 'Moderate'),
            default_specialist=result.get('specialist_recommended', 'General Physician'),
            default_qualification=result.get('specialist_qualification', 'MBBS / MD (General Medicine)'),
            default_reason=result.get('specialist_reason', 'Clinical consultation advised.'),
        )
        result.update(sev_tuned)

    rec_payload = get_severity_based_doctor_recommendations(
        severity=result.get('severity', 'Moderate'),
        affected_organ=result.get('affected_organ') or 'general',
        specialization=result.get('specialist_recommended', ''),
        condition=result.get('condition_name', ''),
        limit=4,
    )
    result['severity_triage'] = rec_payload.get('severity_triage')
    result['emergency_notice'] = rec_payload.get('emergency_notice')
    result['suggested_doctors'] = rec_payload.get('doctors', [])

    # Clear separation of extracted report evidence vs AI interpretation + explicit clinical safety disclosure
    extracted_meta = extract_clinical_metadata(text)
    impression_line = _extract_impression_line(text)
    sev_low = (result.get('severity') or '').lower()
    is_uncertain = ('verification' in sev_low) or (result.get('validation', {}).get('status') in ('failed_blocked', 'passed_with_warnings'))
    result['request_analysis_id'] = request_analysis_id
    result['anatomical_region'] = result.get('anatomical_region') or result.get('bone_part') or result.get('affected_organ')
    if file_info:
        result['file_info'] = file_info
    result['extracted_report_data'] = {
        'metadata': extracted_meta,
        'impressions_in_report': [impression_line] if impression_line else [],
        'measurements': [
            {
                'name': p.get('name'),
                'value': p.get('value'),
                'unit': p.get('unit'),
                'reference_range': p.get('reference_range'),
                'status': p.get('status'),
            }
            for p in (result.get('parameters') or [])
        ],
        'has_original_text': bool(text and text.strip()),
    }
    result['ai_interpretation'] = {
        'label': 'AI-Generated Educational Summary (Not a Confirmed Medical Diagnosis)',
        'condition_hypothesis': result.get('condition_name'),
        'possible_abnormalities': [
            f"{p.get('name')}: {p.get('value')} {p.get('unit')} ({p.get('status')})"
            for p in (result.get('parameters') or [])
            if p.get('status') != 'Normal'
        ] or [d.get('finding') for d in (result.get('pathological_details') or []) if d.get('status') not in ('Normal', None)],
        'uncertain_findings': (
            result.get('validation', {}).get('warnings')
            or ([result.get('primary_finding')] if 'verification' in sev_low else [])
        ),
        'confidence_level': (
            'low' if is_uncertain else ('high' if (result.get('parameters') or impression_line) else 'moderate')
        ),
        'requires_clinician_review': True,
    }
    limitation_txt = (
        'Text OCR cannot substitute for diagnostic radiology image reading; no validated fracture-detection AI model is configured locally.'
        if modality in ('xray', 'mri', 'ct_scan', 'ultrasound') else
        'Verify all extracted numbers, units, and laboratory reference ranges against your printed report.'
    )
    result['uncertainty_and_safety'] = {
        'ai_generated_notice': 'AI-assisted summary only — never treats automated analysis as a confirmed clinical diagnosis.',
        'is_uncertain': is_uncertain,
        'radiologist_review_required': bool(is_uncertain or modality in ('xray', 'mri', 'ct_scan', 'ultrasound')),
        'imaging_model_configured': has_validated_radiology_model(),
        'limitation_disclosure': limitation_txt,
        'model_limitation': limitation_txt if modality in ('xray', 'mri', 'ct_scan', 'ultrasound') else '',
        'recommended_action': result.get('urgency') or 'Consult a qualified clinician or radiologist.',
    }

    # Attach common clinical metadata & safety disclaimer
    result['analysis_timestamp'] = datetime.utcnow().isoformat()
    result['disclaimer'] = (
        "Clinical Decision Support & Educational Visualization Only. "
        "This automated interpretation does not replace certified physician or radiologist diagnosis. "
        "Never self-medicate or delay emergency care based on automated analysis."
    )

    # Sanitize all strings: strip any '#' symbols and raw markdown tags to guarantee clean plain text
    def _clean_plain_text(data):
        if isinstance(data, str):
            cleaned = re.sub(r'#+\s*', '', data)
            cleaned = re.sub(r'\*\*(.*?)\*\*', r'\1', cleaned)
            return cleaned
        elif isinstance(data, dict):
            return {k: _clean_plain_text(v) for k, v in data.items()}
        elif isinstance(data, list):
            return [_clean_plain_text(item) for item in data]
        return data

    return _clean_plain_text(result)


# ==============================================================================
# 4. AUTHENTIC DEMO CLINICAL SCENARIOS
# ==============================================================================

DEMO_SCENARIOS = {
    'xray_pneumonia': {
        'id': 'xray_pneumonia',
        'title': 'Chest X-Ray PA View - Respiratory Infection',
        'modality': 'xray',
        'filename': 'CXR_PA_Pneumonia_Right_Lower_Lobe.pdf',
        'text': """
PATIENT CHEST RADIOGRAPH (PA VIEW)
CLINICAL INDICATION: High fever, productive cough, right-sided pleuritic chest pain for 4 days.
FINDINGS:
Trachea is midline.
There is a dense, inhomogeneous opacity with prominent air bronchograms in the right lower lung zone,
partially silhouetting the right hemidiaphragmatic contour, consistent with right lower lobe lobar pneumonia.
Left lung field is well aerated without focal consolidation.
Costophrenic angles are acute bilaterally.
Cardiothoracic ratio is normal (0.46).
Bony cage and soft tissues appear unremarkable.
IMPRESSION:
Acute right lower lobe consolidation consistent with bacterial lobar pneumonia.
Correlate clinically and follow up post antibiotic therapy.
        """
    },
    'xray_fracture': {
        'id': 'xray_fracture',
        'title': 'Femur X-Ray AP/Lateral - Post-Trauma',
        'modality': 'xray',
        'filename': 'Right_Femur_Trauma_Radiograph.pdf',
        'text': """
RADIOLOGY REPORT: RIGHT THIGH / FEMUR (AP & LATERAL)
CLINICAL HISTORY: Road traffic collision; severe thigh deformity, acute pain and inability to bear weight.
FINDINGS:
There is a complete transverse fracture through the mid-diaphysis of the right femur.
There is mild lateral displacement (approximately 8 mm) of the distal fracture fragment with 5 degrees of varus angulation.
No comminuted bone fragments identified.
Overlying soft tissue swelling is marked.
The hip and knee joints appear anatomically aligned with intact articular surfaces.
IMPRESSION:
Displaced transverse fracture of the right mid-femoral shaft.
Recommend urgent orthopedic surgical reduction and intramedullary fixation.
        """
    },
    'mri_spine': {
        'id': 'mri_spine',
        'title': 'Lumbar Spine MRI - Radicular Sciatica',
        'modality': 'mri',
        'filename': 'Lumbosacral_Spine_MRI_Scan.pdf',
        'text': """
MAGNETIC RESONANCE IMAGING (MRI) OF THE LUMBOSACRAL SPINE
TECHNIQUE: Multiplanar T1, T2, and STIR weighted sequences.
CLINICAL INDICATION: Chronic lower backache radiating down the right lower limb in L5 distribution.
FINDINGS:
Vertebral body heights and alignment are preserved.
L4-L5: Disc desiccation with significant loss of T2 signal. Large posterocentral and right paracentral disc herniation/extrusion
measuring 6.5 mm, indenting the anterior thecal sac and causing significant impingement on the traversing right L5 nerve root.
L5-S1: Mild circumferential disc bulge without significant canal compromise.
Conus medullaris terminates normally at L1 level.
Paraspinal muscles appear symmetric.
IMPRESSION:
Right paracentral L4-L5 disc extrusion with severe compression of the right L5 nerve root (Sciatica).
        """
    },
    'mri_brain_stroke': {
        'id': 'mri_brain_stroke',
        'title': 'Brain MRI DWI - Acute Neurological Deficit',
        'modality': 'mri',
        'filename': 'Brain_MRI_Diffusion_Weighted.pdf',
        'text': """
EMERGENCY BRAIN MRI REPORT
CLINICAL INDICATION: Sudden onset right-sided hemiparesis and expressive aphasia commencing 3 hours ago.
FINDINGS:
Diffusion-weighted imaging (DWI) demonstrates a focal area of marked restricted diffusion with high signal intensity
in the left middle cerebral artery (MCA) frontoparietal territory.
Corresponding ADC map shows prominent hypointensity, confirming acute cytotoxic edema.
No evidence of intracranial hemorrhage on GRE/SWI sequences.
Ventricles and basal cisterns are patent.
IMPRESSION:
Acute non-hemorrhagic ischemic infarction involving the left MCA territory.
CRITICAL ALERT: Immediate acute stroke team evaluation and neurocritical care required.
        """
    },
    'ct_appendicitis': {
        'id': 'ct_appendicitis',
        'title': 'Abdominal CT Scan - Right Lower Quadrant Pain',
        'modality': 'ct_scan',
        'filename': 'Abdominal_CECT_Appendicitis.pdf',
        'text': """
CONTRAST ENHANCED COMPUTED TOMOGRAPHY (CECT) OF ABDOMEN & PELVIS
CLINICAL HISTORY: Acute right lower quadrant pain, localized guarding, vomiting, leukocytosis.
FINDINGS:
The appendix is visualized in the retrocecal position and is dilated, measuring 10.2 mm in maximum outer diameter.
Appendiceal wall shows circumferential mucosal enhancement and thickening.
A calcified appendicolith is noted at the base of the appendix.
Prominent inflammatory fat stranding is observed in the periappendiceal and cecal mesenteric fat.
Minimal localized reactive fluid is noted in the right iliac fossa.
No evidence of extraluminal free air or organized phlegmon.
IMPRESSION:
Acute suppurative appendicitis with obstructing appendicolith.
Prompt surgical consultation recommended.
        """
    },
    'usg_fatty_liver': {
        'id': 'usg_fatty_liver',
        'title': 'Abdominal Sonography - Liver & Gallbladder',
        'modality': 'ultrasound',
        'filename': 'USG_Abdomen_Liver_Gallbladder.pdf',
        'text': """
ULTRASOUND OF UPPER ABDOMEN
CLINICAL INDICATION: Routine executive health screen, dyspepsia, elevated liver enzymes.
FINDINGS:
LIVER: Symmetrically enlarged measuring 15.6 cm in craniocaudal dimension (Hepatomegaly).
The hepatic parenchyma shows diffuse, homogeneous increase in echogenicity with fine echoes.
Visualisation of the deeper posterior parenchyma and intrahepatic vascular architecture is moderately impaired.
Changes are consistent with Grade 2 Hepatic Steatosis (Fatty Liver).
GALLBLADDER: Normal size. Two mobile echogenic foci measuring 6 mm and 8 mm are noted in the gallbladder lumen
with acoustic shadowing, suggestive of cholelithiasis. No gallbladder wall thickening or pericholecystic fluid.
PANCREAS & SPLEEN: Normal in size and echotexture.
KIDNEYS: Normal bilateral cortical thickness with clear corticomedullary differentiation.
IMPRESSION:
1. Grade II Hepatic Steatosis (Fatty Liver) with Hepatomegaly.
2. Cholelithiasis (Gallstones) without signs of acute cholecystitis.
        """
    },
    'ecg_stemi': {
        'id': 'ecg_stemi',
        'title': '12-Lead ECG - Acute Crushing Chest Pain',
        'modality': 'ecg',
        'filename': '12_Lead_ECG_Acute_Ischemia.pdf',
        'text': """
12-LEAD ELECTROCARDIOGRAM (ECG) REPORT
PATIENT SYMPTOMS: Severe retrosternal crushing chest pain radiating to left shoulder, diaphoresis.
ELECTROPHYSIOLOGICAL PARAMETERS:
Heart Rate: 104 bpm (Sinus Tachycardia)
PR Interval: 162 ms
QRS Duration: 90 ms
QT/QTc: 388 / 442 ms
OBSERVATIONS:
Prominent, convex ST-segment elevation (> 3.5 mm) in leads V2, V3, V4, and V5 with hyperacute T waves.
Reciprocal ST-segment depression in leads II, III, and aVF.
Loss of normal anterior R-wave progression.
INTERPRETATION:
Acute Extensive Anterior Wall ST-Elevation Myocardial Infarction (STEMI).
CRITICAL EMERGENCY: Activate Cardiac Cath Lab immediately.
        """
    },
    'blood_diabetic_panel': {
        'id': 'blood_diabetic_panel',
        'title': 'Diabetic, Lipid & Metabolic Investigation Panel',
        'modality': 'blood_test',
        'filename': 'Diabetic_Lipid_Metabolic_Report.pdf',
        'text': """
CENTRAL CLINICAL PATHOLOGY LABORATORY REPORT
PATIENT: Comprehensive Diabetic & Metabolic Evaluation
-----------------------------------------------------------------------------
TEST NAME                       VALUE       UNIT            REFERENCE RANGE
-----------------------------------------------------------------------------
Fasting Blood Sugar (FBS)       184.0       mg/dL           70.0 - 100.0 (High)
Post-Prandial Glucose (PPBS)    262.0       mg/dL           70.0 - 140.0 (High)
HbA1c (Glycated Hemoglobin)      9.4        %               4.0 - 5.6 (High)
Total Cholesterol               248.0       mg/dL           125.0 - 200.0 (High)
Triglycerides                   230.0       mg/dL           50.0 - 150.0 (High)
HDL Cholesterol                  34.0       mg/dL           40.0 - 60.0 (Low)
LDL Cholesterol                 168.0       mg/dL           60.0 - 100.0 (High)
Serum Creatinine                  1.2       mg/dL           0.7 - 1.2 (Normal)
Blood Urea Nitrogen (BUN)        22.0       mg/dL           7.0 - 20.0 (High)
SGPT / ALT                       48.0       U/L             7.0 - 45.0 (High)
Hemoglobin (Hb)                  11.4       g/dL            12.0 - 16.5 (Low)
-----------------------------------------------------------------------------
COMMENTS: Uncontrolled glycemic indices with diabetic dyslipidemia and mild microcytic anemia.
        """
    }
}
