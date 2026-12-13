import os
import json
from flask import Blueprint, request, jsonify, current_app
from werkzeug.utils import secure_filename
from models import db, MedicalReport, AuditLog
from auth_helper import token_required, optional_token
from services.ocr_service import extract_text_from_file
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


def _open_thumbnail_rgb(file_path, max_dim):
    """
    Opens an image in low-memory draft mode, shrinks to max_dim before RGB conversion,
    and applies EXIF orientation so high-megapixel mobile photos never exhaust worker RAM.
    """
    from PIL import Image, ImageOps
    with Image.open(file_path) as im:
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
        return rgb


def _compute_rgb_stats(raw_bytes):
    """Computes luminance, saturation, bright-bone saturation, and contrast fractions from packed RGB bytes."""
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


def _stats_look_like_radiograph(stats):
    """Evaluates whether RGB stats match monochrome, film-tinted, or fracture-highlighted radiographs."""
    if not stats:
        return False
    # Classic dark grayscale / subtly film-tinted radiograph
    if (
        stats['mean_s'] < 30.0
        and stats['dark_frac'] >= 0.28
        and stats['mean_l'] < 155.0
        and stats['white_frac'] < 0.55
        and stats['bone_bright_frac'] >= 0.05
    ):
        return True
    # Dark-field medical radiograph with focal red/orange fracture pain highlight glow
    if (
        stats['dark_frac'] >= 0.35
        and stats['mean_l'] < 130.0
        and stats['white_frac'] < 0.35
        and stats['bone_bright_frac'] >= 0.06
        and stats.get('bright_mean_s', 255.0) < 75.0
    ):
        return True
    return False


def is_radiograph_image(file_path):
    """
    Lightweight Pillow-based visual check to distinguish dark grayscale/low-sat
    and highlighted X-ray/MRI images from paper lab sheets (works without OpenCV/NumPy).
    """
    ext = os.path.splitext(file_path or '')[1].lower()
    if ext not in {'.png', '.jpg', '.jpeg', '.webp', '.bmp', '.tiff', '.tif'}:
        return False
    try:
        rgb = _open_thumbnail_rgb(file_path, 160)
        w, h = rgb.size
        if w < 16 or h < 16:
            return False
        raw = rgb.tobytes()
        stats = _compute_rgb_stats(raw)
        if _stats_look_like_radiograph(stats):
            return True

        # Handle X-ray screenshots with white paper borders / caption bars:
        # inspect the sub-region excluding outer bright rows (row mean > 195).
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


def infer_xray_bone_part_from_image(file_path):
    """
    Lightweight Pillow-based structural cue detector for raw X-ray images lacking
    body-part captions: distinguishes hand rays, forearm shafts, and lower-leg/foot
    radiographs (including fracture-highlighted illustrations) without OpenCV/NumPy.
    """
    try:
        rgb = _open_thumbnail_rgb(file_path, 260)
        w, h = rgb.size
        if w < 40 or h < 40:
            return None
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
            return None

        # Only split side-by-side views if there is a true empty black seam through the center band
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
            return None

        flat = sorted(px for r in sub_rows for px in r)
        p72 = float(flat[min(len(flat) - 1, int(0.72 * len(flat)))])
        thresh = max(p72, 85.0)

        # Trim empty dark air-margin rows above/below bone anatomy
        active_y = [y for y, row in enumerate(sub_rows) if any(px > thresh for px in row)]
        if len(active_y) >= 30:
            y_offset += active_y[0]
            sub_rows = sub_rows[active_y[0]:active_y[-1] + 1]
            sh = len(sub_rows)

        def _runs(y0, y1):
            counts = []
            widths = []
            raw_counts = []
            raw_widths = []
            for y in range(y0, y1):
                row = sub_rows[y]
                c = 0
                on_px = 0
                prev_on = False
                for px in row:
                    on = px > thresh
                    if on:
                        on_px += 1
                        if not prev_on:
                            c += 1
                    prev_on = on
                raw_counts.append(c)
                raw_widths.append(on_px / float(sw))
                # Skip rows dominated by high-frequency UI text/watermarks (>=10 tiny glyphs)
                if c < 10:
                    counts.append(c)
                    widths.append(on_px / float(sw))
            use_counts = counts if counts else raw_counts
            use_widths = widths if widths else raw_widths
            if not use_counts:
                return 0.0, 0, 0.0
            return (sum(use_counts) / len(use_counts)), max(use_counts), (sum(use_widths) / len(use_widths))

        top_avg, top_max, top_w = _runs(0, max(1, int(0.30 * sh)))
        mid_avg, mid_max, mid_w = _runs(int(0.35 * sh), max(int(0.35 * sh) + 1, int(0.70 * sh)))
        bot_avg, bot_max, bot_w = _runs(int(0.70 * sh), sh)

        # Interior span and air-gap helper: solid cranial/thoracic structures lack dark inter-finger gaps
        def _dome_stats(r0, r1):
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

        # 0. Wide air-free cranial dome (skull) or solid thoracic cage (ribs)
        if (
            d_top_span >= 0.60
            and d_mid_span >= 0.65
            and d_top_gap <= 0.15
            and d_mid_gap <= 0.15
        ):
            if bot_w <= mid_w * 0.75:
                return 'skull'
            return 'ribs'

        # Helper: detect red/orange fracture highlight centroid inside active ROI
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
                    if r_c > 110 and (r_c - b_c) > 55 and (r_c - g_c) >= 12:
                        xs.append((x - x0) / float(span_x))
                        ys.append((y - y_offset) / float(sh))
            if len(xs) < 60:
                return None
            return (sum(xs) / len(xs)), (sum(ys) / len(ys)), len(xs)

        # 1. Dual-view or upward-facing forearm/wrist vs multi-ray hand (or thumb)
        # Standalone forearm has narrow mid shafts (mid_max <= 4, mid_w <= 0.26) rather than a wide palm
        if top_avg >= 3.2 and top_max >= 5 and 1.7 <= mid_avg <= 3.15 and mid_max <= 4 and mid_w <= 0.26:
            return 'forearm'
        if (
            (top_avg >= 3.4 and mid_avg >= 3.15)
            or (mid_avg >= 3.8 and top_avg >= 2.2 and top_max >= 4 and mid_avg >= bot_avg)
            or (
                top_avg >= 2.6
                and top_max >= 4
                and (mid_w >= 0.28 or mid_max >= 5)
                and not (bot_avg > mid_avg > top_avg and bot_max >= 5)
            )
        ):
            hotspot = _red_highlight_centroid()
            # Lateral lower-mid glow (0.42 <= y <= 0.80) pinpoints thumb; upper-zone glow (y < 0.42) is a finger on the hand
            if hotspot and abs(hotspot[0] - 0.5) >= 0.16 and 0.42 <= hotspot[1] <= 0.80:
                return 'thumb'
            return 'hand'

        # 2. Vertical ankle/foot AP X-ray with downward-fanned metatarsals/toes (rays monotonically widen down to bottom)
        if bot_avg >= 3.2 and bot_max >= 5 and bot_avg > mid_avg and bot_avg > top_avg:
            return 'foot'

        # 3. Lateral lower-leg shaft flaring horizontally into ankle/calcaneus/foot base
        if top_max <= 3 and top_avg <= 2.4 and mid_w > 0 and bot_w >= mid_w * 1.55:
            hotspot = _red_highlight_centroid()
            if hotspot and hotspot[1] >= 0.70:
                return 'foot'
            return 'lower_leg'

        # 4. Dual parallel shafts (standalone forearm without hand/foot flare)
        if top_max <= 3 and 1.55 <= mid_avg <= 2.65:
            return 'forearm'

        # 5. Knee joint widening in center relative to shafts above/below
        if top_max <= 3 and mid_w >= 0.14 and mid_w > top_w * 1.20 and mid_w > bot_w * 1.20 and bot_avg <= 2.5:
            return 'knee'

        # 6. Single continuous cortical shaft (thigh/femur vs upper arm)
        if top_avg <= 1.8 and mid_avg <= 1.65 and bot_avg <= 2.0 and mid_w >= 0.08:
            return 'femur' if sh >= sw * 1.1 else 'arm'

        return None
    except Exception:
        return None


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
    visual_bone_part = None

    if file and (file.filename or resolved_filename):
        if not allowed_file(resolved_filename):
            if not manual_text.strip() and not manual_dict:
                return jsonify({
                    'error': 'Unsupported file format',
                    'message': 'Unsupported file type. Please upload a PDF, PNG, JPG, JPEG, or WebP report.'
                }), 400
        else:
            os.makedirs(current_app.config['UPLOAD_FOLDER'], exist_ok=True)
            user_prefix = f"user_{current_user.id}_" if current_user else "guest_"
            safe_name = secure_filename(resolved_filename) or 'uploaded_report'
            filename = f"{user_prefix}{safe_name}"
            full_path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
            file.save(full_path)
            file_path = filename
            is_radiograph = is_radiograph_image(full_path)
            if is_radiograph and not bone_part_hint:
                visual_bone_part = infer_xray_bone_part_from_image(full_path)

            # Extract text via PDF/OCR
            file_text = extract_text_from_file(full_path)
            if file_text and not file_text.startswith("Error"):
                extracted_text = f"{extracted_text}\n{file_text}".strip()

    # Process through Medical AI Service (guarantees modality-appropriate analysis)
    analysis = process_medical_report(
        text=extracted_text,
        filename=filename_hint,
        user_specified_modality=modality or report_type,
        manual_data=manual_dict,
        is_radiograph=is_radiograph,
        bone_part_hint=bone_part_hint,
        visual_bone_part=visual_bone_part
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
            details=f"Analyzed {detected_modality.upper()} report: {condition_name} ({severity})"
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
        'patient_id': None,
        'title': title or condition_name,
        'report_type': analysis.get('modality_display', detected_modality.capitalize()),
        'modality': detected_modality,
        'severity': severity,
        'affected_organ': affected_organ,
        'organ_display': analysis.get('organ_display'),
        'bone_part': analysis.get('bone_part'),
        'condition_name': condition_name,
        'specialist_recommended': specialist_recommended,
        'file_path': file_path or firebase_url,
        'firebase_url': firebase_url,
        'parameters': parameters,
        'multilingual_summary': multilingual_summary,
        'analysis': analysis,
        'primary_finding': analysis.get('primary_finding'),
        'simple_explanation': analysis.get('simple_explanation'),
        'comprehensive_explanation': analysis.get('comprehensive_explanation'),
        'ocr_status': analysis.get('ocr_status', 'success'),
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
