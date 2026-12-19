"""
MediKiosk Dedicated Gemini Vision Medical Image Analysis Service

Runs strictly on the Python backend using GEMINI_API_KEY from environment variables.
Never exposes API credentials to the frontend, never invents measurements or diagnoses,
and enforces structured JSON schema + confidence/uncertainty/error handling.
"""

import os
import io
import json
import time
import errno
import socket
import ssl
import base64
import threading
import logging
import http.client
import urllib.request
import urllib.error
from typing import Dict, Any, Optional, List
from PIL import Image, ImageOps
from services.image_utils import open_image_safe

logger = logging.getLogger(__name__)

DEFAULT_GEMINI_VISION_MODEL = 'gemini-3-flash-preview'
FALLBACK_GEMINI_MODELS = [
    'gemini-3-flash-preview',
    'gemini-3.1-flash-lite-preview',
]
DEFAULT_TIMEOUT_SEC = 25.0
DEFAULT_RPM_LIMIT = 30
MAX_VISION_IMAGE_DIM = 1536
MAX_RETRY_ATTEMPTS = 3
RETRYABLE_HTTP_STATUS_CODES = (408, 429, 500, 502, 503, 504)
MODEL_FALLBACK_HTTP_STATUS_CODES = (404, 408, 500, 502, 503, 504)
_TRANSIENT_ERRNOS = {
    getattr(errno, name, None)
    for name in (
        'ETIMEDOUT', 'ECONNRESET', 'ECONNABORTED', 'ECONNREFUSED',
        'EHOSTUNREACH', 'ENETUNREACH', 'EAGAIN', 'EWOULDBLOCK',
        'EPIPE', 'EAI_AGAIN', 'ESHUTDOWN',
    )
} - {None}
_PERMANENT_URLERROR_TOKENS = (
    'unknown url type',
    'no host given',
    'invalid url',
    'certificate verify failed',
)
_TRANSIENT_URLERROR_TOKENS = (
    'timed out',
    'timeout',
    'temporary failure',
    'connection reset',
    'connection aborted',
    'connection refused',
    'broken pipe',
    'remote end closed',
    'network is unreachable',
    'host is unreachable',
    'name resolution',
    'try again',
    'eof occurred in violation of protocol',
)

CANONICAL_CATEGORIES = {
    'xray', 'mri', 'ct_scan', 'ultrasound', 'ecg',
    'lab_report', 'urine_report', 'non_medical', 'uncertain',
}

CANONICAL_REGIONS = {
    'thumb', 'hand', 'fingers', 'palm', 'wrist', 'forearm', 'elbow', 'shoulder', 'arm',
    'foot', 'toes', 'ankle', 'lower_leg', 'knee', 'femur', 'pelvis',
    'spine', 'ribs', 'chest', 'skull', 'brain', 'heart', 'lungs',
    'liver', 'kidneys', 'stomach', 'intestines', 'abdomen', 'general', 'uncertain',
}

CANONICAL_SEVERITIES = {
    'Normal', 'Mild', 'Moderate', 'Severe', 'Critical', 'Verification Needed',
}

_RATE_LOCK = threading.Lock()
_REQUEST_TIMESTAMPS: List[float] = []


def is_gemini_vision_configured() -> bool:
    """Returns True only when a non-empty backend GEMINI_API_KEY is present."""
    return bool((os.environ.get('GEMINI_API_KEY') or '').strip())


def get_gemini_model_name() -> str:
    return (os.environ.get('GEMINI_VISION_MODEL') or DEFAULT_GEMINI_VISION_MODEL).strip() or DEFAULT_GEMINI_VISION_MODEL


def _get_timeout_sec() -> float:
    raw = (os.environ.get('GEMINI_VISION_TIMEOUT_SEC') or '').strip()
    if not raw:
        return DEFAULT_TIMEOUT_SEC
    try:
        val = float(raw)
        return max(3.0, min(val, 120.0))
    except Exception:
        return DEFAULT_TIMEOUT_SEC


def _get_rpm_limit() -> int:
    raw = (os.environ.get('GEMINI_VISION_RPM_LIMIT') or '').strip()
    if not raw:
        return DEFAULT_RPM_LIMIT
    try:
        val = int(raw)
        return max(1, min(val, 300))
    except Exception:
        return DEFAULT_RPM_LIMIT


def _check_and_record_rate_limit() -> bool:
    """Thread-safe sliding-window per-minute rate limiter."""
    now = time.monotonic()
    limit = _get_rpm_limit()
    with _RATE_LOCK:
        cutoff = now - 60.0
        while _REQUEST_TIMESTAMPS and _REQUEST_TIMESTAMPS[0] < cutoff:
            _REQUEST_TIMESTAMPS.pop(0)
        if len(_REQUEST_TIMESTAMPS) >= limit:
            return False
        _REQUEST_TIMESTAMPS.append(now)
        return True


def _reset_rate_limiter_for_tests():
    """Test helper to reset sliding-window timestamps between isolated unit tests."""
    with _RATE_LOCK:
        _REQUEST_TIMESTAMPS.clear()


def _prepare_image_payload(file_path: str) -> Dict[str, Any]:
    """
    Safely decodes an image with EXIF orientation applied (including valid JPEGs lacking
    trailing EOI bytes), preserves anatomical detail up to 1536px, and encodes clean
    PNG/JPEG bytes for Gemini Vision API.
    """
    im, _ = open_image_safe(file_path)
    orig_w, orig_h = im.size
    im = ImageOps.exif_transpose(im)
    if im.mode not in ('RGB', 'L'):
        rgb = im.convert('RGB')
    elif im.mode == 'L':
        rgb = im.convert('RGB')
    else:
        rgb = im.copy()

    if max(rgb.size) > MAX_VISION_IMAGE_DIM:
        rgb.thumbnail((MAX_VISION_IMAGE_DIM, MAX_VISION_IMAGE_DIM), Image.Resampling.LANCZOS)

    buf = io.BytesIO()
    ext = os.path.splitext(file_path or '')[1].lower()
    if ext in ('.jpg', '.jpeg'):
        rgb.save(buf, format='JPEG', quality=92, optimize=True)
        mime_type = 'image/jpeg'
    else:
        rgb.save(buf, format='PNG', optimize=True)
        mime_type = 'image/png'

    return {
        'mime_type': mime_type,
        'base64_data': base64.b64encode(buf.getvalue()).decode('ascii'),
        'original_width': orig_w,
        'original_height': orig_h,
    }


_SYSTEM_PROMPT = (
    "You are an objective medical imaging triage & anatomical localization assistant. "
    "Examine ONLY the visual image pixels carefully. Do NOT rely on filenames or external assumptions. "
    "Strictly follow these patient-safety rules:\n"
    "1. First decide whether this is a real medical image/document (X-ray, MRI, CT, Ultrasound, ECG strip, "
    "or photographed lab report) vs a non-medical picture (selfie, scenery, screenshot of random app, blank, meme).\n"
    "2. Identify modality (`image_category`) and exact `anatomical_region` strictly from what is visible in the pixels. "
    "For radiographs, carefully distinguish upper extremity (hand, thumb, fingers, palm, wrist, forearm, elbow, shoulder, arm) "
    "from lower extremity (foot, toes, ankle, lower_leg, knee, femur, pelvis) and axial/cranial/thoracic (chest, ribs, spine, skull). "
    "Never confuse a hand with a foot or ankle.\n"
    "3. Only report `visual_findings_only` directly observable in the image. NEVER invent measurements (like mm, CTR %, degrees), "
    "fracture claims, or normal claims for structures not clearly seen.\n"
    "4. If image resolution, cropping, motion blur, or contrast prevents confident identification, set `anatomical_region` to 'uncertain', "
    "set `confidence` below 0.55, and set `suspected_severity` to 'Verification Needed'.\n"
    "5. Never present findings as a confirmed clinical diagnosis; note limitations in `uncertainty_notes`.\n"
    "6. If `image_category` is `'lab_report'` or `'urine_report'`, transcribe EVERY test row visible in the document "
    "into `extracted_lab_tests` (`test_name`, `value_text`, `unit`, `reference_range`, `report_label` exactly as printed e.g. HIGH/LOW/NORMAL/ABNORMAL or empty string if none) "
    "and list ALL printed impressions, comments, interpretations, qualitative findings, or clinical notes into `report_important_points`. "
    "Read exact numbers, units, and reference ranges verbatim; never invent missing values or ranges.\n"
    "Return ONLY valid JSON matching the requested schema."
)

_RESPONSE_SCHEMA = {
    'type': 'OBJECT',
    'properties': {
        'is_medical_image': {'type': 'BOOLEAN'},
        'image_category': {
            'type': 'STRING',
            'enum': sorted(CANONICAL_CATEGORIES),
        },
        'anatomical_region': {
            'type': 'STRING',
            'enum': sorted(CANONICAL_REGIONS),
        },
        'projection_or_view': {'type': 'STRING'},
        'image_quality': {'type': 'STRING', 'enum': ['good', 'moderate', 'poor']},
        'quality_notes': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'confidence': {'type': 'NUMBER'},
        'fracture_or_acute_sign': {
            'type': 'STRING',
            'enum': ['none_visible', 'suspected', 'uncertain', 'not_applicable'],
        },
        'visual_findings_only': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'structure': {'type': 'STRING'},
                    'observation': {'type': 'STRING'},
                    'status': {
                        'type': 'STRING',
                        'enum': ['Normal', 'Possible Abnormality', 'Uncertain'],
                    },
                },
                'required': ['structure', 'observation', 'status'],
            },
        },
        'primary_summary': {'type': 'STRING'},
        'uncertainty_notes': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
        'suspected_severity': {
            'type': 'STRING',
            'enum': sorted(CANONICAL_SEVERITIES),
        },
        'extracted_lab_tests': {
            'type': 'ARRAY',
            'items': {
                'type': 'OBJECT',
                'properties': {
                    'test_name': {'type': 'STRING'},
                    'value_text': {'type': 'STRING'},
                    'unit': {'type': 'STRING'},
                    'reference_range': {'type': 'STRING'},
                    'report_label': {'type': 'STRING'},
                },
                'required': ['test_name', 'value_text'],
            },
        },
        'report_important_points': {'type': 'ARRAY', 'items': {'type': 'STRING'}},
    },
    'required': [
        'is_medical_image',
        'image_category',
        'anatomical_region',
        'image_quality',
        'confidence',
        'fracture_or_acute_sign',
        'visual_findings_only',
        'primary_summary',
        'uncertainty_notes',
        'suspected_severity',
    ],
}


def _normalize_gemini_payload(raw_json: Dict[str, Any], img_meta: Dict[str, Any]) -> Dict[str, Any]:
    """Validates and clamps Gemini Vision JSON fields to safe canonical enums and bounds."""
    is_med = bool(raw_json.get('is_medical_image', False))
    cat = str(raw_json.get('image_category') or 'uncertain').strip().lower()
    if cat not in CANONICAL_CATEGORIES:
        cat = 'uncertain'

    reg = str(raw_json.get('anatomical_region') or 'uncertain').strip().lower()
    if reg not in CANONICAL_REGIONS:
        reg = 'uncertain'

    qual = str(raw_json.get('image_quality') or 'moderate').strip().lower()
    if qual not in ('good', 'moderate', 'poor'):
        qual = 'moderate'

    try:
        conf = float(raw_json.get('confidence', 0.0))
    except Exception:
        conf = 0.0
    conf = max(0.0, min(1.0, round(conf, 3)))

    fracture_sign = str(raw_json.get('fracture_or_acute_sign') or 'uncertain').strip().lower()
    if fracture_sign not in ('none_visible', 'suspected', 'uncertain', 'not_applicable'):
        fracture_sign = 'uncertain'

    sev = str(raw_json.get('suspected_severity') or 'Verification Needed').strip()
    if sev not in CANONICAL_SEVERITIES:
        sev = 'Verification Needed'

    findings_clean = []
    for item in (raw_json.get('visual_findings_only') or [])[:12]:
        if isinstance(item, dict):
            st = str(item.get('status') or 'Uncertain').strip()
            if st not in ('Normal', 'Possible Abnormality', 'Uncertain'):
                st = 'Uncertain'
            findings_clean.append({
                'structure': str(item.get('structure') or 'Observed Structure')[:100],
                'observation': str(item.get('observation') or '').strip()[:300],
                'status': st,
            })

    uncertainties = [
        str(u).strip()[:240]
        for u in (raw_json.get('uncertainty_notes') or [])
        if str(u).strip()
    ]
    quality_notes = [
        str(q).strip()[:200]
        for q in (raw_json.get('quality_notes') or [])
        if str(q).strip()
    ]

    extracted_lab_tests = []
    for row in (raw_json.get('extracted_lab_tests') or [])[:80]:
        if isinstance(row, dict):
            t_name = str(row.get('test_name') or '').strip()[:120]
            t_val = str(row.get('value_text') or '').strip()[:60]
            if not t_name:
                continue
            extracted_lab_tests.append({
                'test_name': t_name,
                'value_text': t_val or 'Unreadable',
                'unit': str(row.get('unit') or '').strip()[:40],
                'reference_range': str(row.get('reference_range') or '').strip()[:80],
                'report_label': str(row.get('report_label') or '').strip().upper()[:30],
            })

    report_important_points = []
    seen_pts = set()
    for pt in (raw_json.get('report_important_points') or [])[:30]:
        clean_pt = str(pt or '').strip()[:300]
        if clean_pt and clean_pt.lower() not in seen_pts:
            seen_pts.add(clean_pt.lower())
            report_important_points.append(clean_pt)

    # Safety clamp: poor quality or low confidence (< 0.55) cannot emit definitive non-uncertain result
    if not is_med or cat == 'non_medical':
        cat = 'non_medical'
        reg = 'uncertain'
        sev = 'Verification Needed'
    elif qual == 'poor' or conf < 0.55 or reg == 'uncertain':
        if cat not in ('lab_report', 'urine_report'):
            sev = 'Verification Needed'
            if conf < 0.55 and 'Low model confidence for anatomical/pathological certainty.' not in uncertainties:
                uncertainties.append('Low model confidence; qualified clinician or radiologist film review required.')

    return {
        'status': 'ok',
        'configured': True,
        'provider': 'gemini_vision',
        'model': get_gemini_model_name(),
        'is_medical_image': is_med,
        'image_category': cat,
        'anatomical_region': reg,
        'projection_or_view': str(raw_json.get('projection_or_view') or 'Unspecified')[:80],
        'image_quality': qual,
        'quality_notes': quality_notes,
        'confidence': conf,
        'confidence_label': 'high' if conf >= 0.8 else ('medium' if conf >= 0.58 else 'low'),
        'fracture_or_acute_sign': fracture_sign,
        'visual_findings_only': findings_clean,
        'primary_summary': str(raw_json.get('primary_summary') or '').strip()[:500],
        'uncertainty_notes': uncertainties,
        'suspected_severity': sev,
        'extracted_lab_tests': extracted_lab_tests,
        'report_important_points': report_important_points,
        'original_dimensions': [img_meta.get('original_width', 0), img_meta.get('original_height', 0)],
    }


def format_vision_lab_tests_as_text(vision_result: Optional[Dict[str, Any]]) -> str:
    """
    Converts structured Gemini Vision lab extraction into canonical single-row text
    lines so `ocr_service.parse_medical_report_text` preserves exact columns, printed
    units/ranges/labels, and clinical notes when an image or scanned lab page is uploaded.
    """
    if not isinstance(vision_result, dict) or vision_result.get('status') != 'ok':
        return ''
    lines = []
    for row in vision_result.get('extracted_lab_tests') or []:
        if not isinstance(row, dict):
            continue
        name = (row.get('test_name') or '').strip()
        val = (row.get('value_text') or '').strip()
        if not name or not val:
            continue
        unit = (row.get('unit') or '').strip()
        ref = (row.get('reference_range') or '').strip()
        lbl = (row.get('report_label') or '').strip()
        parts = [f"{name}: {val}"]
        if unit:
            parts.append(unit)
        if ref and ref.lower() not in ('not provided', 'n/a', 'none', '-'):
            parts.append(f"({ref})")
        if lbl:
            parts.append(lbl)
        lines.append(" ".join(parts))

    for pt in vision_result.get('report_important_points') or []:
        clean_pt = str(pt or '').strip()
        if clean_pt:
            lines.append(f"Report Note: {clean_pt}")

    return "\n".join(lines).strip()


def _compute_backoff_delay(attempt: int) -> float:
    """Returns exponential backoff delay in seconds (1s, 2s, capped at 8s)."""
    return float(min(8.0, 2 ** attempt))


def _is_transient_url_error(exc: urllib.error.URLError) -> bool:
    """Returns True only when URLError wraps a timeout or temporary connection failure."""
    reason = getattr(exc, 'reason', None)
    if isinstance(reason, (TimeoutError, socket.timeout, ConnectionError, http.client.HTTPException)):
        return True
    if isinstance(reason, ssl.SSLCertVerificationError):
        return False
    if isinstance(reason, ssl.SSLEOFError):
        return True
    if isinstance(reason, ssl.SSLError):
        return 'timed out' in str(reason).lower()
    if isinstance(reason, OSError) and getattr(reason, 'errno', None) in _TRANSIENT_ERRNOS:
        return True

    reason_text = str(reason if reason is not None else exc).lower()
    if any(tok in reason_text for tok in _PERMANENT_URLERROR_TOKENS):
        return False
    return any(tok in reason_text for tok in _TRANSIENT_URLERROR_TOKENS)


def _call_gemini_generate_content(
    endpoint: str,
    api_key: str,
    body: Dict[str, Any],
    timeout_sec: float
) -> Dict[str, Any]:
    """POST to Gemini, retrying only temporary HTTP/timeout/connection failures (max 3 attempts)."""
    encoded = json.dumps(body).encode("utf-8")

    for attempt in range(MAX_RETRY_ATTEMPTS):
        req = urllib.request.Request(
            endpoint,
            data=encoded,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": api_key,
            },
        )

        try:
            with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
                return json.loads(resp.read().decode("utf-8"))

        except urllib.error.HTTPError as exc:
            if exc.code not in RETRYABLE_HTTP_STATUS_CODES or attempt >= MAX_RETRY_ATTEMPTS - 1:
                raise

            delay = _compute_backoff_delay(attempt)
            logger.warning(
                "Gemini temporary HTTP %s; retry %s/%s after %.1fs",
                exc.code, attempt + 1, MAX_RETRY_ATTEMPTS - 1, delay
            )
            time.sleep(delay)

        except urllib.error.URLError as exc:
            if not _is_transient_url_error(exc) or attempt >= MAX_RETRY_ATTEMPTS - 1:
                raise

            delay = _compute_backoff_delay(attempt)
            reason_name = type(getattr(exc, 'reason', exc)).__name__
            logger.warning(
                "Gemini transient URLError (%s); retry %s/%s after %.1fs",
                reason_name, attempt + 1, MAX_RETRY_ATTEMPTS - 1, delay
            )
            time.sleep(delay)

        except (TimeoutError, socket.timeout, ConnectionError, http.client.HTTPException) as exc:
            if attempt >= MAX_RETRY_ATTEMPTS - 1:
                raise

            delay = _compute_backoff_delay(attempt)
            logger.warning(
                "Gemini connection/timeout error (%s); retry %s/%s after %.1fs",
                type(exc).__name__, attempt + 1, MAX_RETRY_ATTEMPTS - 1, delay
            )
            time.sleep(delay)

    raise RuntimeError("Gemini request failed after retries")


def analyze_medical_image_with_gemini(file_path: str) -> Dict[str, Any]:
    """
    Sends the actual medical image pixels to Gemini Vision and returns structured
    anatomical & clinical JSON, or an explicit unavailable/error status without
    ever inventing simulated medical findings or leaking secrets.
    """
    api_key = (os.environ.get('GEMINI_API_KEY') or '').strip()
    if not api_key:
        return {
            'status': 'unconfigured',
            'configured': False,
            'provider': 'gemini_vision',
            'message': (
                'Medical image interpretation is unavailable because GEMINI_API_KEY is not configured '
                'on the server. Please configure GEMINI_API_KEY on the backend or upload a written clinical/lab report.'
            ),
        }

    if not _check_and_record_rate_limit():
        return {
            'status': 'rate_limited',
            'configured': True,
            'provider': 'gemini_vision',
            'message': 'Vision AI request rate limit reached. Please wait a minute and retry.',
        }

    try:
        img_meta = _prepare_image_payload(file_path)
    except Exception as exc:
        return {
            'status': 'corrupted_image',
            'configured': True,
            'provider': 'gemini_vision',
            'message': f'Unable to decode uploaded image for vision analysis ({str(exc)[:100]}).',
        }

    candidate_models = []
    primary_model = get_gemini_model_name()
    for m in [primary_model] + FALLBACK_GEMINI_MODELS:
        if m and m not in candidate_models:
            candidate_models.append(m)

    timeout_sec = _get_timeout_sec()

    request_body = {
        'system_instruction': {'parts': [{'text': _SYSTEM_PROMPT}]},
        'contents': [
            {
                'role': 'user',
                'parts': [
                    {
                        'text': (
                            'Analyze this uploaded medical image strictly from visible pixels. '
                            'Identify modality, exact anatomical region, image quality, confidence, '
                            'observable findings only, and clinical uncertainty notes.'
                        )
                    },
                    {
                        'inline_data': {
                            'mime_type': img_meta['mime_type'],
                            'data': img_meta['base64_data'],
                        }
                    },
                ],
            }
        ],
        'generationConfig': {
            'temperature': 0.1,
            'responseMimeType': 'application/json',
            'responseSchema': _RESPONSE_SCHEMA,
        },
    }

    used_model = primary_model
    resp_json = None
    try:
        for idx, m_name in enumerate(candidate_models):
            used_model = m_name
            endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{m_name}:generateContent"
            try:
                resp_json = _call_gemini_generate_content(endpoint, api_key, request_body, timeout_sec)
                break
            except urllib.error.HTTPError as http_err:
                code = getattr(http_err, "code", 0)
                if code in MODEL_FALLBACK_HTTP_STATUS_CODES and idx < len(candidate_models) - 1:
                    logger.warning(
                        "Gemini model %s returned HTTP %s; trying fallback model.",
                        m_name, code
                    )
                    continue
                raise
            except urllib.error.URLError as url_err:
                if _is_transient_url_error(url_err) and idx < len(candidate_models) - 1:
                    logger.warning(
                        "Gemini model %s hit transient URLError; trying fallback model.",
                        m_name
                    )
                    continue
                raise
            except (TimeoutError, socket.timeout, ConnectionError, http.client.HTTPException) as conn_err:
                if idx < len(candidate_models) - 1:
                    logger.warning(
                        "Gemini model %s failed (%s); trying fallback model.",
                        m_name, type(conn_err).__name__
                    )
                    continue
                raise

        if resp_json is None:
            return {
                'status': 'error',
                'configured': True,
                'provider': 'gemini_vision',
                'message': 'No compatible Gemini Vision model endpoint responded.',
            }

        candidates = resp_json.get('candidates') or []
        if not candidates:
            return {
                'status': 'error',
                'configured': True,
                'provider': 'gemini_vision',
                'message': 'Gemini Vision returned no candidate response for this image; radiologist review required.',
            }

        parts = (candidates[0].get('content') or {}).get('parts') or []
        text_out = "".join(str(p.get('text') or '') for p in parts).strip()
        if not text_out:
            return {
                'status': 'error',
                'configured': True,
                'provider': 'gemini_vision',
                'message': 'Gemini Vision returned an empty analysis payload; radiologist review required.',
            }

        # Strip optional markdown json fences just in case
        clean_out = text_out
        if clean_out.startswith('```'):
            clean_out = clean_out.strip('`')
            if clean_out.lower().startswith('json'):
                clean_out = clean_out[4:].strip()

        parsed = json.loads(clean_out)
        if not isinstance(parsed, dict):
            raise ValueError('Gemini Vision JSON root is not an object')

        normalized = _normalize_gemini_payload(parsed, img_meta)
        normalized['model'] = used_model
        return normalized

    except urllib.error.HTTPError as http_err:
        code = getattr(http_err, 'code', 0)
        logger.warning("Gemini Vision HTTPError status=%s", code)
        if code == 429:
            return {
                'status': 'rate_limited',
                'configured': True,
                'provider': 'gemini_vision',
                'message': 'Gemini Vision API rate limit exceeded (HTTP 429). Please try again shortly.',
            }
        if code in (401, 403):
            return {
                'status': 'auth_error',
                'configured': True,
                'provider': 'gemini_vision',
                'message': 'Gemini Vision authentication failed on the backend. Check GEMINI_API_KEY configuration.',
            }
        if code == 404:
            return {
                'status': 'error',
                'configured': True,
                'provider': 'gemini_vision',
                'message': 'No compatible Gemini Vision model endpoint responded (HTTP 404).',
            }
        return {
            'status': 'error',
            'configured': True,
            'provider': 'gemini_vision',
            'message': f'Gemini Vision service error (HTTP {code}). Automated image interpretation is unavailable.',
        }
    except (TimeoutError, socket.timeout):
        logger.warning("Gemini Vision request timed out")
        return {
            'status': 'timeout',
            'configured': True,
            'provider': 'gemini_vision',
            'message': 'Medical image analysis timed out waiting for Gemini Vision. Please retry or request radiologist review.',
        }
    except urllib.error.URLError as url_err:
        reason = getattr(url_err, 'reason', url_err)
        reason_str = str(reason)
        is_to = (
            isinstance(reason, (TimeoutError, socket.timeout))
            or 'timed out' in reason_str.lower()
            or 'timeout' in reason_str.lower()
        )
        logger.warning("Gemini Vision URLError timeout=%s", is_to)
        return {
            'status': 'timeout' if is_to else 'network_error',
            'configured': True,
            'provider': 'gemini_vision',
            'message': (
                'Medical image analysis timed out waiting for Gemini Vision.'
                if is_to else
                'Could not reach Gemini Vision service from the backend server.'
            ),
        }
    except (ConnectionError, http.client.HTTPException) as conn_err:
        logger.warning("Gemini Vision connection error (%s)", type(conn_err).__name__)
        return {
            'status': 'network_error',
            'configured': True,
            'provider': 'gemini_vision',
            'message': 'Could not reach Gemini Vision service from the backend server.',
        }
    except Exception as exc:
        logger.warning(f"Gemini Vision parse/runtime failure: {type(exc).__name__}")
        return {
            'status': 'error',
            'configured': True,
            'provider': 'gemini_vision',
            'message': 'Unable to parse structured response from Gemini Vision. Radiologist review required.',
        }
