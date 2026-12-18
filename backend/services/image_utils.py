"""
MediKiosk Shared Image Decoding & Upload Byte-Integrity Utilities

Handles strict vs trailing-truncated JPEG/PNG/WebP decoding safely across worker threads,
provides optional OpenCV decode fallback while still rejecting genuinely corrupt or empty
files, and verifies received byte sizes against client-reported sizes.
"""

import io
import os
import logging
import threading
from typing import Any, Dict, Optional, Tuple, Union
from PIL import Image, ImageFile

logger = logging.getLogger(__name__)

_PIL_TRUNCATED_LOCK = threading.Lock()

try:
    import numpy as np
    import cv2
    _OPENCV_AVAILABLE = True
except Exception:
    _OPENCV_AVAILABLE = False


def parse_optional_positive_int(raw_val: Any) -> Optional[int]:
    """Parses a non-negative integer form value safely, returning None if absent/invalid."""
    if raw_val is None:
        return None
    text = str(raw_val).strip()
    if not text:
        return None
    try:
        val = int(text)
        return val if val >= 0 else None
    except (ValueError, TypeError):
        return None


def log_upload_stage_event(
    level: int,
    stage: str,
    message: str,
    *,
    original_size: Optional[int] = None,
    expected_upload_size: Optional[int] = None,
    received_size: Optional[int] = None,
    mime_type: Optional[str] = None,
    file_ext: Optional[str] = None,
    extra: Optional[str] = None,
) -> None:
    """Logs non-PII upload diagnostics (file sizes, MIME, extension, processing stage)."""
    detail = (
        f"[ReportUpload] stage={stage} | "
        f"original_size={original_size if original_size is not None else 'unknown'} | "
        f"expected_upload_size={expected_upload_size if expected_upload_size is not None else 'unknown'} | "
        f"received_size={received_size if received_size is not None else 'unknown'} | "
        f"mime_type={mime_type or 'unknown'} | "
        f"ext={file_ext or 'unknown'} | {message}"
    )
    if extra:
        detail = f"{detail} | {extra}"
    logger.log(level, detail)


def verify_uploaded_file_bytes(
    file_path: str,
    *,
    original_size: Optional[int] = None,
    expected_upload_size: Optional[int] = None,
    mime_type: Optional[str] = None,
    file_ext: Optional[str] = None,
    stage: str = 'file_save',
) -> Tuple[bool, int, Optional[Dict[str, Any]]]:
    """
    Verifies the saved file exists, is non-empty, and matches the byte count uploaded
    by the frontend FormData (if supplied). Never ignores network/proxy truncation.
    """
    received_size = os.path.getsize(file_path) if (file_path and os.path.exists(file_path)) else 0
    target_expected = expected_upload_size if expected_upload_size is not None else original_size

    if received_size <= 0:
        log_upload_stage_event(
            logging.ERROR,
            stage,
            'Uploaded file saved with 0 bytes.',
            original_size=original_size,
            expected_upload_size=expected_upload_size,
            received_size=received_size,
            mime_type=mime_type,
            file_ext=file_ext,
        )
        return False, received_size, {
            'error': 'EMPTY_UPLOAD',
            'message': 'Uploaded file arrived empty (0 bytes). Please choose a valid report file and try again.',
        }

    if target_expected is not None and target_expected > 0 and received_size != target_expected:
        log_upload_stage_event(
            logging.ERROR,
            stage,
            f'Transfer size mismatch detected (expected={target_expected}, received={received_size}).',
            original_size=original_size,
            expected_upload_size=expected_upload_size,
            received_size=received_size,
            mime_type=mime_type,
            file_ext=file_ext,
        )
        return False, received_size, {
            'error': 'UPLOAD_TRUNCATED',
            'message': (
                f'Upload transfer was incomplete (expected {target_expected} bytes, received {received_size} bytes). '
                'Please check your connection and upload again.'
            ),
        }

    log_upload_stage_event(
        logging.INFO,
        stage,
        'Uploaded file byte size verified.',
        original_size=original_size,
        expected_upload_size=expected_upload_size,
        received_size=received_size,
        mime_type=mime_type,
        file_ext=file_ext,
    )
    return True, received_size, None


def _try_opencv_decode(source: Union[str, bytes]) -> Optional[Image.Image]:
    """Optional fallback decoder via OpenCV when Pillow cannot complete a valid image stream."""
    if not _OPENCV_AVAILABLE:
        return None
    try:
        if isinstance(source, bytes):
            arr = np.frombuffer(source, dtype=np.uint8)
            mat = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
        elif isinstance(source, str):
            mat = cv2.imread(source, cv2.IMREAD_UNCHANGED)
        else:
            return None

        if mat is None or getattr(mat, 'size', 0) == 0:
            return None
        if mat.ndim == 2:
            return Image.fromarray(mat, mode='L')
        if mat.ndim == 3 and mat.shape[2] == 3:
            rgb = cv2.cvtColor(mat, cv2.COLOR_BGR2RGB)
            return Image.fromarray(rgb, mode='RGB')
        if mat.ndim == 3 and mat.shape[2] == 4:
            rgba = cv2.cvtColor(mat, cv2.COLOR_BGRA2RGBA)
            return Image.fromarray(rgba, mode='RGBA')
    except Exception:
        return None
    return None


def _copy_loaded_pil(im: Image.Image) -> Image.Image:
    """Forces pixel materialization and EXIF preservation in a detached Image instance."""
    exif_bytes = im.info.get('exif')
    copied = im.copy()
    if exif_bytes and 'exif' not in copied.info:
        copied.info['exif'] = exif_bytes
    return copied


def open_image_safe(source: Union[str, bytes]) -> Tuple[Image.Image, Dict[str, Any]]:
    """
    Opens and fully loads an image from a file path or raw bytes.

    1. First attempts strict Pillow decoding.
    2. If Pillow raises a trailing-truncation OSError (e.g., JPEG missing EOI 0xFFD9 or
       trailing scan padding such as 'image file is truncated (63 bytes not processed)'),
       safely retries decoding under a lock with LOAD_TRUNCATED_IMAGES=True (or OpenCV fallback)
       and materializes pixels cleanly while STILL rejecting corrupt headers, 0-byte streams,
       or non-image files.
    """
    if isinstance(source, Image.Image):
        return _copy_loaded_pil(source), {'recovered_truncated': False, 'decoder': 'pil_passthrough', 'warning': None}

    if isinstance(source, bytes) and len(source) == 0:
        raise ValueError('Empty image byte buffer (0 bytes).')

    def _open_handle():
        return Image.open(io.BytesIO(source) if isinstance(source, bytes) else source)

    try:
        with _open_handle() as im:
            im.load()
            w, h = im.size
            if w <= 0 or h <= 0:
                raise ValueError('Decoded image has zero dimensions.')
            return _copy_loaded_pil(im), {
                'recovered_truncated': False,
                'decoder': 'pillow_strict',
                'warning': None,
            }
    except Exception as strict_exc:
        err_lower = str(strict_exc).lower()
        is_trunc_candidate = 'truncated' in err_lower or 'premature' in err_lower

        if is_trunc_candidate:
            with _PIL_TRUNCATED_LOCK:
                prev_flag = ImageFile.LOAD_TRUNCATED_IMAGES
                ImageFile.LOAD_TRUNCATED_IMAGES = True
                try:
                    with _open_handle() as rec_im:
                        rec_im.load()
                        w, h = rec_im.size
                        if w <= 0 or h <= 0:
                            raise ValueError('Recovered image has zero dimensions.')
                        # Force full raster decode cleanly while lock is active
                        exif_bytes = rec_im.info.get('exif')
                        materialized = rec_im.convert('RGB') if rec_im.mode not in ('RGB', 'L', 'RGBA') else rec_im.copy()
                        if exif_bytes:
                            materialized.info['exif'] = exif_bytes
                        return materialized, {
                            'recovered_truncated': True,
                            'decoder': 'pillow_truncated_recovery',
                            'warning': str(strict_exc)[:180],
                        }
                except Exception as rec_exc:
                    cv_img = _try_opencv_decode(source) if isinstance(source, (str, bytes)) else None
                    if cv_img is not None and min(cv_img.size) > 0:
                        return cv_img, {
                            'recovered_truncated': True,
                            'decoder': 'opencv_fallback',
                            'warning': str(strict_exc)[:180],
                        }
                    raise rec_exc
                finally:
                    ImageFile.LOAD_TRUNCATED_IMAGES = prev_flag

        raise
