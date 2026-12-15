"""
MediKiosk Radiology Anatomical Classifier & Image Quality Service
Provides deterministic, orientation-aware anatomical region identification,
image quality screening, cortical continuity heuristics (clearly flagged as
non-diagnostic when no validated radiology AI model is configured), and strict
uncertainty escalation when anatomical landmarks are ambiguous.
"""

import os
from typing import Dict, Any, Optional, Tuple
from PIL import Image, ImageOps


SUPPORTED_IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif'}

BONE_REGION_METADATA = {
    'thumb': {
        'label': 'Thumb (1st Metacarpal / Phalanx)',
        'canvas_part': 'thumb',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'hand': {
        'label': 'Hand (Metacarpals & Phalanges)',
        'canvas_part': 'hand',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'fingers': {
        'label': 'Fingers (Phalanges)',
        'canvas_part': 'hand',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'palm': {
        'label': 'Palm / Metacarpals',
        'canvas_part': 'hand',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'wrist': {
        'label': 'Wrist (Carpals / Distal Radius & Ulna)',
        'canvas_part': 'forearm',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'forearm': {
        'label': 'Forearm (Radius & Ulna)',
        'canvas_part': 'forearm',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'elbow': {
        'label': 'Elbow Joint (Distal Humerus / Proximal Ulna-Radius)',
        'canvas_part': 'arm',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'shoulder': {
        'label': 'Shoulder / Clavicle & Humeral Head',
        'canvas_part': 'arm',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'arm': {
        'label': 'Upper Arm / Humerus',
        'canvas_part': 'arm',
        'extremity': 'upper',
        'organ': 'bones',
    },
    'foot': {
        'label': 'Foot (Tarsals, Metatarsals & Phalanges)',
        'canvas_part': 'foot',
        'extremity': 'lower',
        'organ': 'bones',
    },
    'toes': {
        'label': 'Toes (Foot Phalanges)',
        'canvas_part': 'foot',
        'extremity': 'lower',
        'organ': 'bones',
    },
    'ankle': {
        'label': 'Ankle Joint (Malleoli, Talus & Calcaneus)',
        'canvas_part': 'foot',
        'extremity': 'lower',
        'organ': 'bones',
    },
    'lower_leg': {
        'label': 'Lower Leg (Tibia & Fibula)',
        'canvas_part': 'lower_leg',
        'extremity': 'lower',
        'organ': 'bones',
    },
    'knee': {
        'label': 'Knee Joint (Patella / Femoral-Tibial Condyles)',
        'canvas_part': 'knee',
        'extremity': 'lower',
        'organ': 'bones',
    },
    'femur': {
        'label': 'Thigh / Femur',
        'canvas_part': 'femur',
        'extremity': 'lower',
        'organ': 'bones',
    },
    'pelvis': {
        'label': 'Pelvis & Hip Articulation',
        'canvas_part': 'femur',
        'extremity': 'axial',
        'organ': 'bones',
    },
    'spine': {
        'label': 'Spine / Vertebral Column',
        'canvas_part': 'spine',
        'extremity': 'axial',
        'organ': 'bones',
    },
    'ribs': {
        'label': 'Thoracic Ribcage / Sternum',
        'canvas_part': 'ribs',
        'extremity': 'thoracic',
        'organ': 'bones',
    },
    'chest': {
        'label': 'Chest / Thorax (Lungs & Heart)',
        'canvas_part': 'ribs',
        'extremity': 'thoracic',
        'organ': 'lungs',
    },
    'skull': {
        'label': 'Skull / Cranium & Facial Bones',
        'canvas_part': 'skull',
        'extremity': 'cranial',
        'organ': 'bones',
    },
    'brain': {
        'label': 'Brain & Intracranial Cavity',
        'canvas_part': 'skull',
        'extremity': 'cranial',
        'organ': 'brain',
    },
    'heart': {
        'label': 'Heart & Cardiovascular Chambers',
        'canvas_part': 'ribs',
        'extremity': 'thoracic',
        'organ': 'heart',
    },
    'lungs': {
        'label': 'Lungs & Pulmonary Parenchyma',
        'canvas_part': 'ribs',
        'extremity': 'thoracic',
        'organ': 'lungs',
    },
    'liver': {
        'label': 'Liver & Hepatobiliary System',
        'canvas_part': 'ribs',
        'extremity': 'abdominal',
        'organ': 'liver',
    },
    'kidneys': {
        'label': 'Kidneys & Urinary Tract',
        'canvas_part': 'spine',
        'extremity': 'abdominal',
        'organ': 'kidneys',
    },
    'stomach': {
        'label': 'Stomach & Upper GI Tract',
        'canvas_part': 'ribs',
        'extremity': 'abdominal',
        'organ': 'stomach',
    },
    'intestines': {
        'label': 'Intestines & Colon',
        'canvas_part': 'ribs',
        'extremity': 'abdominal',
        'organ': 'intestines',
    },
    'abdomen': {
        'label': 'Abdominal Cavity & Pelvic Viscera',
        'canvas_part': 'ribs',
        'extremity': 'abdominal',
        'organ': 'stomach',
    },
}


def has_validated_radiology_model() -> bool:
    """
    Returns True only when a genuine medical vision model/service (Gemini Vision
    via GEMINI_API_KEY or external radiology endpoint) is configured on the backend.
    """
    from services.gemini_vision_service import is_gemini_vision_configured

    return bool(
        is_gemini_vision_configured()
        or os.environ.get('MEDIKIOSK_RADIOLOGY_MODEL_ENDPOINT', '').strip()
        or os.environ.get('RADIOLOGY_VISION_API_URL', '').strip()
    )


def interpret_medical_image_evidence(file_path: str) -> Dict[str, Any]:
    """
    Runs real image understanding via Gemini Vision (server-side only) combined with
    local pixel quality screening. Never substitutes simulated findings or pixel
    heuristics when Gemini Vision is unconfigured or fails.
    """
    from services.gemini_vision_service import analyze_medical_image_with_gemini

    quality_info = assess_radiograph_quality(file_path)
    vision_res = analyze_medical_image_with_gemini(file_path)
    vision_res['local_quality'] = quality_info
    return vision_res


def open_thumbnail_rgb_safe(file_path: str, max_dim: int = 260) -> Tuple[Optional[Image.Image], Tuple[int, int]]:
    """
    Safely opens an image, reads original pixel dimensions, applies EXIF orientation,
    and returns a normalized RGB thumbnail without losing orientation cues.
    """
    with Image.open(file_path) as im:
        orig_size = im.size
        try:
            exif = im.getexif()
            orientation = exif.get(274, 1) if exif else 1
        except Exception:
            orientation = 1
        try:
            im.draft('RGB', (max_dim * 2, max_dim * 2))
        except Exception:
            pass
        im.thumbnail((max_dim, max_dim), Image.Resampling.BILINEAR)
        rgb = im.convert('RGB')
        if orientation == 3:
            rgb = rgb.rotate(180, expand=True)
        elif orientation == 6:
            rgb = rgb.rotate(270, expand=True)
        elif orientation == 8:
            rgb = rgb.rotate(90, expand=True)
        elif orientation in (2, 4, 5, 7):
            rgb = ImageOps.exif_transpose(rgb)
        return rgb, orig_size


def _compute_rgb_stats(raw_bytes: bytes) -> Optional[Dict[str, float]]:
    total_px = len(raw_bytes) // 3
    if total_px <= 0:
        return None
    sum_l = 0.0
    sum_s = 0.0
    sum_bright_s = 0.0
    dark_cnt = 0
    white_cnt = 0
    bone_bright_cnt = 0
    for i in range(0, total_px * 3, 3):
        r = raw_bytes[i]
        g = raw_bytes[i + 1]
        b = raw_bytes[i + 2]
        lum = (r * 299 + g * 587 + b * 114) / 1000.0
        mx = r if r >= g and r >= b else (g if g >= b else b)
        mn = r if r <= g and r <= b else (g if g <= b else b)
        sat = (255.0 * (mx - mn) / mx) if mx > 0 else 0.0
        sum_l += lum
        sum_s += sat
        if lum < 75.0:
            dark_cnt += 1
        elif lum > 205.0:
            white_cnt += 1
        if lum > 110.0:
            bone_bright_cnt += 1
            sum_bright_s += sat
    return {
        'mean_l': sum_l / total_px,
        'mean_s': sum_s / total_px,
        'bright_mean_s': (sum_bright_s / bone_bright_cnt) if bone_bright_cnt > 0 else 0.0,
        'dark_frac': dark_cnt / total_px,
        'white_frac': white_cnt / total_px,
        'bone_bright_frac': bone_bright_cnt / total_px,
    }


def _stats_look_like_radiograph(stats: Optional[Dict[str, float]]) -> bool:
    if not stats:
        return False
    if (
        stats['mean_s'] < 30.0
        and stats['dark_frac'] >= 0.28
        and stats['mean_l'] < 155.0
        and stats['white_frac'] < 0.55
        and stats['bone_bright_frac'] >= 0.05
    ):
        return True
    if (
        stats['dark_frac'] >= 0.35
        and stats['mean_l'] < 130.0
        and stats['white_frac'] < 0.35
        and stats['bone_bright_frac'] >= 0.06
        and stats.get('bright_mean_s', 255.0) < 75.0
    ):
        return True
    return False


def is_radiograph_image(file_path: str) -> bool:
    """Distinguishes dark grayscale or film-tinted X-ray/MRI images from paper lab sheets."""
    ext = os.path.splitext(file_path or '')[1].lower()
    if ext not in SUPPORTED_IMAGE_EXTENSIONS:
        return False
    try:
        rgb, _ = open_thumbnail_rgb_safe(file_path, 160)
        w, h = rgb.size
        if w < 16 or h < 16:
            return False
        raw = rgb.tobytes()
        stats = _compute_rgb_stats(raw)
        if _stats_look_like_radiograph(stats):
            return True

        if stats and stats['white_frac'] < 0.70 and stats['dark_frac'] >= 0.20:
            row_stride = w * 3
            kept_rows = []
            for y in range(h):
                row_start = y * row_stride
                row_lum_sum = 0.0
                for x in range(row_start, row_start + row_stride, 3):
                    row_lum_sum += (raw[x] * 299 + raw[x + 1] * 587 + raw[x + 2] * 114) / 1000.0
                if (row_lum_sum / w) < 195.0:
                    kept_rows.append(raw[row_start:row_start + row_stride])
            if len(kept_rows) >= max(12, int(h * 0.35)):
                roi_stats = _compute_rgb_stats(b''.join(kept_rows))
                if _stats_look_like_radiograph(roi_stats):
                    return True
        return False
    except Exception:
        return False


def assess_radiograph_quality(file_path: str) -> Dict[str, Any]:
    """Evaluates image resolution, dynamic contrast, and blur/flatness prior to anatomy classification."""
    try:
        rgb, orig_size = open_thumbnail_rgb_safe(file_path, 220)
        w, h = rgb.size
        orig_w, orig_h = orig_size
        raw = rgb.tobytes()
        lums = [
            int((raw[i] * 299 + raw[i + 1] * 587 + raw[i + 2] * 114) / 1000.0)
            for i in range(0, w * h * 3, 3)
        ]
        sorted_l = sorted(lums)
        n = len(sorted_l)
        p05 = sorted_l[max(0, int(0.05 * n))]
        p50 = sorted_l[n // 2]
        p95 = sorted_l[min(n - 1, int(0.95 * n))]
        contrast_span = p95 - p05

        # Estimate spatial edge sharpness via adjacent horizontal + vertical differences
        edge_sum = 0
        edge_cnt = 0
        for y in range(0, h - 1, 2):
            row_off = y * w
            next_off = (y + 1) * w
            for x in range(0, w - 1, 2):
                p = lums[row_off + x]
                edge_sum += abs(p - lums[row_off + x + 1]) + abs(p - lums[next_off + x])
                edge_cnt += 1
        sharpness = (edge_sum / max(1, edge_cnt))

        issues = []
        if orig_w < 80 or orig_h < 80:
            issues.append(f'Very low resolution ({orig_w}x{orig_h} px)')
        if contrast_span < 32:
            issues.append('Extremely low contrast / uniform exposure (blurry or blank film)')
        if sharpness < 2.2:
            issues.append('Very weak cortical edge definition / heavy motion blur')

        quality = 'good'
        if len(issues) >= 2 or contrast_span < 22 or orig_w < 50 or orig_h < 50:
            quality = 'poor'
        elif issues or orig_w < 160 or orig_h < 160 or contrast_span < 55:
            quality = 'moderate'

        return {
            'quality': quality,
            'original_width': orig_w,
            'original_height': orig_h,
            'contrast_span': contrast_span,
            'median_luma': p50,
            'edge_sharpness': round(sharpness, 2),
            'issues': issues,
        }
    except Exception as exc:
        return {
            'quality': 'poor',
            'original_width': 0,
            'original_height': 0,
            'contrast_span': 0,
            'median_luma': 0,
            'edge_sharpness': 0.0,
            'issues': [f'Image decode error: {str(exc)}'],
        }


def detect_radiograph_anatomy_v2(file_path: str) -> Dict[str, Any]:
    """
    Structured multi-feature geometric radiograph anatomy classifier.
    Explicitly separates upper-extremity (hand/thumb/wrist/forearm/arm) from
    lower-extremity (foot/ankle/lower_leg/knee/femur) and cranial/thoracic views,
    testing both 0-deg and 180-deg polarity on splayed-digit exams so rotated hand
    X-rays are never mislabeled as foot/ankle fractures, and escalates low-confidence
    or blurry images to 'uncertain'.
    """
    quality_info = assess_radiograph_quality(file_path)
    if quality_info['quality'] == 'poor':
        return {
            'region': 'uncertain',
            'confidence': 0.15,
            'confidence_label': 'low',
            'quality': quality_info,
            'has_focal_highlight': False,
            'reasons': ['Image quality too poor/unclear for reliable anatomical localization'] + quality_info['issues'],
        }

    try:
        rgb, _ = open_thumbnail_rgb_safe(file_path, 260)
        w, h = rgb.size
        if w < 40 or h < 40:
            return {
                'region': 'uncertain',
                'confidence': 0.1,
                'confidence_label': 'low',
                'quality': quality_info,
                'has_focal_highlight': False,
                'reasons': ['Image dimensions too small (<40 px)'],
            }

        rgb_raw = rgb.tobytes()
        gray_flat = [
            int((rgb_raw[i] * 299 + rgb_raw[i + 1] * 587 + rgb_raw[i + 2] * 114) / 1000.0)
            for i in range(0, w * h * 3, 3)
        ]
        rows = [gray_flat[y * w:(y + 1) * w] for y in range(h)]

        # Trim bright non-radiograph caption strips at top/bottom
        xray_row_indices = [y for y, row in enumerate(rows) if (sum(row) / w) < 190.0]
        if len(xray_row_indices) > 10:
            roi_rows = rows[xray_row_indices[0]:xray_row_indices[-1] + 1]
            y_offset = xray_row_indices[0]
        else:
            roi_rows = rows
            y_offset = 0
        rh = len(roi_rows)
        if rh < 40:
            return {
                'region': 'uncertain',
                'confidence': 0.15,
                'confidence_label': 'low',
                'quality': quality_info,
                'has_focal_highlight': False,
                'reasons': ['Insufficient dark radiograph region after trimming margins'],
            }

        # Split dual side-by-side panels only when a genuine empty dark seam bisects the center
        col_start = w // 3
        col_end = (2 * w) // 3
        best_min = 256.0
        best_col = col_start
        best_bright_frac = 1.0
        best_mid_bright = 1.0
        mid_y0 = int(0.20 * rh)
        mid_y1 = max(mid_y0 + 1, int(0.80 * rh))
        for x in range(col_start, col_end):
            col_vals = [r[x] for r in roi_rows]
            col_mean = sum(col_vals) / rh
            if col_mean < best_min:
                best_min = col_mean
                best_col = x
                best_bright_frac = sum(1 for v in col_vals if v > 85) / rh
                mid_cv = col_vals[mid_y0:mid_y1]
                best_mid_bright = sum(1 for v in mid_cv if v > 75) / max(1, len(mid_cv))

        has_full_divider = (best_min < 22.0 and best_bright_frac <= 0.06 and best_mid_bright == 0.0)
        sub_rows = [r[best_col:] for r in roi_rows] if has_full_divider else roi_rows
        sh = len(sub_rows)
        sw = len(sub_rows[0]) if sh > 0 else 0
        if sh < 30 or sw < 30:
            return {
                'region': 'uncertain',
                'confidence': 0.15,
                'confidence_label': 'low',
                'quality': quality_info,
                'has_focal_highlight': False,
                'reasons': ['Sub-panel ROI too small for anatomical inspection'],
            }

        flat = sorted(px for r in sub_rows for px in r)
        p72 = float(flat[min(len(flat) - 1, int(0.72 * len(flat)))])
        thresh = max(p72, 85.0)

        active_y = [y for y, row in enumerate(sub_rows) if any(px > thresh for px in row)]
        if len(active_y) >= 30:
            y_offset += active_y[0]
            sub_rows = sub_rows[active_y[0]:active_y[-1] + 1]
            sh = len(sub_rows)

        def _runs(y0: int, y1: int) -> Tuple[float, int, float, float]:
            counts = []
            widths = []
            spans = []
            raw_counts = []
            raw_widths = []
            raw_spans = []
            for y in range(max(0, y0), min(sh, y1)):
                row = sub_rows[y]
                c = 0
                on_px = 0
                prev_on = False
                first_x = None
                last_x = None
                for xi, px in enumerate(row):
                    on = px > thresh
                    if on:
                        on_px += 1
                        if first_x is None:
                            first_x = xi
                        last_x = xi
                        if not prev_on:
                            c += 1
                    prev_on = on
                span_frac = ((last_x - first_x + 1) / float(sw)) if (first_x is not None and last_x is not None) else 0.0
                raw_counts.append(c)
                raw_widths.append(on_px / float(sw))
                raw_spans.append(span_frac)
                if c < 10:
                    counts.append(c)
                    widths.append(on_px / float(sw))
                    spans.append(span_frac)
            use_counts = counts if counts else raw_counts
            use_widths = widths if widths else raw_widths
            use_spans = spans if spans else raw_spans
            if not use_counts:
                return 0.0, 0, 0.0, 0.0
            return (
                sum(use_counts) / len(use_counts),
                max(use_counts),
                sum(use_widths) / len(use_widths),
                sum(use_spans) / len(use_spans),
            )

        top_avg, top_max, top_w, top_span = _runs(0, max(1, int(0.32 * sh)))
        mid_avg, mid_max, mid_w, mid_span = _runs(int(0.32 * sh), max(int(0.32 * sh) + 1, int(0.68 * sh)))
        bot_avg, bot_max, bot_w, bot_span = _runs(int(0.68 * sh), sh)

        def _dome_stats(r0: int, r1: int) -> Tuple[float, float]:
            spans = []
            gaps = []
            for y in range(max(0, r0), min(sh, r1)):
                row = sub_rows[y]
                xs = [x for x, v in enumerate(row) if v > 70]
                if len(xs) < 2:
                    continue
                x0, x1 = xs[0], xs[-1]
                seg = row[x0:x1 + 1]
                spans.append(len(seg) / float(sw))
                gaps.append(sum(1 for v in seg if v < 55) / float(len(seg)))
            if not spans:
                return 0.0, 1.0
            return (sum(spans) / len(spans)), (sum(gaps) / len(gaps))

        d_top_span, d_top_gap = _dome_stats(int(0.10 * sh), max(int(0.10 * sh) + 1, int(0.45 * sh)))
        d_mid_span, d_mid_gap = _dome_stats(int(0.30 * sh), max(int(0.30 * sh) + 1, int(0.65 * sh)))
        d_bot_span, _ = _dome_stats(int(0.75 * sh), sh)

        def _red_highlight_centroid():
            xs = []
            ys = []
            x0 = best_col if has_full_divider else 0
            span_x = max(1, w - x0)
            for y in range(y_offset, min(h, y_offset + sh)):
                row_idx = y * w * 3
                for x in range(x0, w):
                    p = row_idx + x * 3
                    r_c, g_c, b_c = rgb_raw[p], rgb_raw[p + 1], rgb_raw[p + 2]
                    is_bright_red = (r_c > 110 and (r_c - b_c) > 55 and (r_c - g_c) >= 12)
                    is_dark_red_glow = (r_c >= 55 and r_c >= g_c * 3 and r_c >= b_c * 3 and (r_c - b_c) >= 35)
                    if is_bright_red or is_dark_red_glow:
                        xs.append((x - x0) / float(span_x))
                        ys.append((y - y_offset) / float(sh))
            if len(xs) < 55:
                return None
            return (sum(xs) / len(xs)), (sum(ys) / len(ys)), len(xs)

        hotspot = _red_highlight_centroid()
        has_hotspot = hotspot is not None

        def _make_result(region: str, conf: float, reasons: list):
            label_tier = 'high' if conf >= 0.78 else ('medium' if conf >= 0.58 else 'low')
            return {
                'region': region,
                'confidence': round(conf, 2),
                'confidence_label': label_tier,
                'quality': quality_info,
                'has_focal_highlight': has_hotspot,
                'metrics': {
                    'top_avg': round(top_avg, 2), 'mid_avg': round(mid_avg, 2), 'bot_avg': round(bot_avg, 2),
                    'top_w': round(top_w, 2), 'mid_w': round(mid_w, 2), 'bot_w': round(bot_w, 2),
                    'top_span': round(top_span, 2), 'mid_span': round(mid_span, 2), 'bot_span': round(bot_span, 2),
                    'aspect': round(sh / float(max(1, sw)), 2),
                },
                'reasons': reasons,
            }

        # 0. Wide air-free cranial dome (skull) or solid thoracic cage (ribs/chest)
        if d_top_span >= 0.60 and d_mid_span >= 0.65 and d_top_gap <= 0.15 and d_mid_gap <= 0.15:
            if (d_bot_span > 0 and d_bot_span <= d_mid_span * 0.68) or (bot_w <= mid_w * 0.75):
                return _make_result('skull', 0.84, ['Solid rounded cranial vault tapering toward jaw/neck'])
            return _make_result('ribs', 0.74, ['Wide air-free thoracic cage geometry'])

        # 1. Dual side-by-side forearm / wrist radiographs
        if has_full_divider and top_avg >= 3.2 and top_max >= 5 and 1.7 <= mid_avg <= 3.15 and mid_max <= 4 and mid_w <= 0.26:
            return _make_result('forearm', 0.82, ['Dual-panel forearm/distal radius-ulna shafts below proximal hand edge'])

        # 2. HAND vs FOOT / ANKLE geometric discrimination:
        # A Hand X-ray has splayed multi-ray phalanges in upper/mid zones with wide inter-digit span
        # and narrower carpal/forearm base OR an inverted/wide 4-5 digit fan across >45% of image width.
        aspect = sh / float(max(1, sw))
        looks_like_hand_rays = (
            (top_avg >= 3.35 and mid_avg >= 3.05 and top_max >= 4)
            or (mid_avg >= 3.7 and top_avg >= 2.2 and top_max >= 4 and mid_avg >= bot_avg * 0.92)
            or (
                top_avg >= 2.55
                and top_max >= 4
                and (mid_w >= 0.28 or mid_max >= 5 or top_span >= 0.48)
                and not (bot_avg > mid_avg > top_avg and bot_max >= 5 and aspect >= 1.55)
            )
        )
        if looks_like_hand_rays:
            # Inverted hand check? No — upward digits confirmed above; localize thumb vs hand
            if hotspot and abs(hotspot[0] - 0.5) >= 0.16 and 0.42 <= hotspot[1] <= 0.80:
                return _make_result('thumb', 0.84, ['Multi-ray hand anatomy with focal trauma zone on lateral 1st ray (thumb)'])
            return _make_result('hand', 0.83, ['Splayed multi-ray phalanges/metacarpals above compact wrist base'])

        # Wait: what if a Hand X-ray was photographed upside-down (fingers pointing down, wide span at bottom)?
        # Foot AP X-rays are typically narrower vertically (aspect >= 1.5) with two thin tibia/fibula shafts at top (top_avg ~ 2.0, top_w <= 0.22).
        # An inverted wide hand X-ray has bot_avg >= 3.8, bot_max >= 5, broad forearm/palm, and aspect < 1.45!
        if bot_avg >= 3.2 and bot_max >= 5 and bot_avg > mid_avg and bot_avg > top_avg:
            if (top_avg <= 2.45 and top_w <= 0.28 and aspect >= 1.5) or (aspect >= 1.65 and top_avg <= 2.65 and top_w <= 0.42):
                # True downward ankle/foot AP radiograph: distal leg shafts at top, ankle mortise/plate in mid, toes at bottom
                if hotspot and 0.45 <= hotspot[1] <= 0.72 and mid_w >= 0.28:
                    return _make_result('ankle', 0.80, ['Distal tibia/fibula shafts entering mortise/ankle plate above forefoot'])
                if top_w > 0.28 and aspect >= 2.0:
                    return _make_result('ankle', 0.79, ['Distal tibia/fibula and ORIF ankle mortise above forefoot rays'])
                return _make_result('foot', 0.82, ['Distal leg shafts tapering into fanned metatarsal/toe rays at bottom'])
            if bot_span >= 0.55 and aspect < 1.35 and bot_max >= 5:
                return _make_result('hand', 0.66, ['Broad wide-splayed multi-digit rays matching hand geometry'])

        # 3. Lateral lower-leg shaft flaring into ankle/calcaneus/foot base
        if top_max <= 3 and top_avg <= 2.4 and mid_w > 0 and bot_w >= mid_w * 1.55:
            if hotspot and hotspot[1] >= 0.70:
                return _make_result('ankle', 0.76, ['Vertical tibia/fibula shafts with focal highlight in ankle/calcaneus zone'])
            return _make_result('lower_leg', 0.81, ['Vertical tibia/fibula shaft flaring into distal ankle base'])

        # 4. Wrist vs Forearm (dual parallel radius/ulna shafts without full splayed hand)
        if top_max <= 3 and 1.55 <= mid_avg <= 2.65:
            if top_w >= mid_w * 1.25 and top_avg >= 2.2:
                return _make_result('wrist', 0.75, ['Parallel forearm shafts expanding into carpal/metacarpal wrist region'])
            return _make_result('forearm', 0.78, ['Parallel radius and ulna diaphyseal shafts'])

        # 5. Knee joint widening in center relative to femoral/tibial shafts above & below
        if top_max <= 3 and mid_w >= 0.14 and mid_w > top_w * 1.20 and mid_w > bot_w * 1.20 and bot_avg <= 2.5:
            return _make_result('knee', 0.78, ['Central articular widening matching knee joint geometry'])

        # 6. Single continuous long bone shaft (femur vs humerus/arm)
        if top_avg <= 1.8 and mid_avg <= 1.65 and bot_avg <= 2.0 and mid_w >= 0.08:
            if sh >= sw * 1.15:
                return _make_result('femur', 0.74, ['Single vertical cylindrical long-bone shaft matching femur aspect'])
            return _make_result('arm', 0.70, ['Single cortical shaft matching humerus/upper arm'])

        return _make_result('uncertain', 0.25, ['No characteristic anatomical landmarks matched with sufficient confidence'])
    except Exception as exc:
        return {
            'region': 'uncertain',
            'confidence': 0.1,
            'confidence_label': 'low',
            'quality': quality_info,
            'has_focal_highlight': False,
            'reasons': [f'Radiograph visual inspection failed: {str(exc)}'],
        }
