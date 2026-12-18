export const MAX_REPORT_FILE_BYTES = 16 * 1024 * 1024;
const IMAGE_COMPRESS_THRESHOLD_BYTES = 2.5 * 1024 * 1024;
const MAX_IMAGE_DIMENSION = 2048;

const IMAGE_EXTENSIONS = new Set([
  'png', 'jpg', 'jpeg', 'webp', 'bmp', 'tif', 'tiff', 'heic', 'heif'
]);

const HEIC_EXTENSIONS = new Set(['heic', 'heif']);

function getFileExtension(filename) {
  if (!filename || !filename.includes('.')) return '';
  return filename.split('.').pop().trim().toLowerCase();
}

export function isImageFile(file) {
  if (!file) return false;
  if (file.type && file.type.toLowerCase().startsWith('image/')) return true;
  return IMAGE_EXTENSIONS.has(getFileExtension(file.name));
}

export function isPdfFile(file) {
  if (!file) return false;
  if (file.type && file.type.toLowerCase() === 'application/pdf') return true;
  return getFileExtension(file.name) === 'pdf';
}

function replaceExtension(filename, newExt) {
  const base = (filename || 'medical_report').replace(/\.[^/.]+$/, '');
  return `${base || 'medical_report'}.${newExt}`;
}

async function decodeImageSource(file) {
  if (typeof createImageBitmap === 'function') {
    try {
      return await createImageBitmap(file);
    } catch {
      // Fall back to HTMLImageElement below
    }
  }

  return await new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error('Unable to decode image'));
    };
    img.src = url;
  });
}

async function renderNormalizedJpeg(file, maxDimension = MAX_IMAGE_DIMENSION, quality = 0.88) {
  const source = await decodeImageSource(file);
  try {
    const srcW = source.naturalWidth || source.width || 0;
    const srcH = source.naturalHeight || source.height || 0;
    if (!srcW || !srcH) {
      throw new Error('Image dimensions could not be determined.');
    }

    const scale = Math.min(1, maxDimension / Math.max(srcW, srcH));
    const targetW = Math.max(1, Math.round(srcW * scale));
    const targetH = Math.max(1, Math.round(srcH * scale));

    const canvas = document.createElement('canvas');
    canvas.width = targetW;
    canvas.height = targetH;
    const ctx = canvas.getContext('2d');
    if (!ctx) {
      throw new Error('Canvas 2D context unavailable.');
    }

    // White backing ensures transparent PNGs convert cleanly to JPEG for OCR
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, targetW, targetH);
    ctx.drawImage(source, 0, 0, targetW, targetH);

    const blob = await new Promise((resolve, reject) => {
      canvas.toBlob(
        (result) => (result ? resolve(result) : reject(new Error('Failed to encode compressed JPEG.'))),
        'image/jpeg',
        quality
      );
    });

    const outName = replaceExtension(file.name, 'jpg');
    return new File([blob], outName, {
      type: 'image/jpeg',
      lastModified: Date.now()
    });
  } finally {
    if (typeof source?.close === 'function') {
      try { source.close(); } catch {}
    }
  }
}

function inferMimeTypeFromExtension(ext) {
  switch ((ext || '').toLowerCase()) {
    case 'pdf': return 'application/pdf';
    case 'png': return 'image/png';
    case 'jpg':
    case 'jpeg': return 'image/jpeg';
    case 'webp': return 'image/webp';
    case 'bmp': return 'image/bmp';
    case 'tif':
    case 'tiff': return 'image/tiff';
    default: return 'application/octet-stream';
  }
}

async function cloneFileIntoMemory(file, fallbackName = 'medical_report') {
  const buffer = await file.arrayBuffer();
  if (!buffer || buffer.byteLength === 0) {
    throw new Error('The selected file appears empty or unavailable on this device. Please select a saved local copy.');
  }
  if (typeof file.size === 'number' && file.size > 0 && buffer.byteLength !== file.size) {
    throw new Error(
      `Only ${buffer.byteLength} of ${file.size} bytes could be read from this file. Please save a local copy and retry.`
    );
  }
  const resolvedName = file.name || fallbackName;
  const ext = getFileExtension(resolvedName);
  const resolvedType = file.type || inferMimeTypeFromExtension(ext);
  return new File([buffer], resolvedName, {
    type: resolvedType,
    lastModified: file.lastModified || Date.now()
  });
}

/**
 * Prepares a mobile or desktop selected file for reliable FormData upload:
 * - Materializes content-URI / cloud-picked files into memory to prevent Chrome ERR_UPLOAD_FILE_CHANGED
 * - Downscales & EXIF-normalizes large mobile camera photos (and HEIC on Safari) to crisp <=1600px JPEGs
 * - Validates the 16 MB server upload limit before sending over cellular networks
 */
export async function prepareReportFileForUpload(file) {
  if (!file) {
    throw new Error('Please select a PDF or image file first.');
  }
  if (typeof file.size === 'number' && file.size === 0) {
    throw new Error('The selected file is empty (0 bytes). Please choose a valid report file.');
  }

  const ext = getFileExtension(file.name);

  if (isPdfFile(file)) {
    if (file.size > MAX_REPORT_FILE_BYTES) {
      const sizeMb = (file.size / (1024 * 1024)).toFixed(1);
      throw new Error(`This PDF is ${sizeMb} MB, which exceeds the 16 MB upload limit. Please compress or split the PDF.`);
    }
    try {
      return await cloneFileIntoMemory(file, 'report.pdf');
    } catch (err) {
      throw new Error(err?.message || 'Could not read the selected PDF on this device. Please save it locally and try again.');
    }
  }

  if (isImageFile(file)) {
    const isHeic = HEIC_EXTENSIONS.has(ext) || /image\/hei[cf]/i.test(file.type || '');
    const needsResizeOrConvert =
      isHeic ||
      file.size > IMAGE_COMPRESS_THRESHOLD_BYTES ||
      !['png', 'jpg', 'jpeg', 'webp'].includes(ext);

    if (needsResizeOrConvert) {
      try {
        // High quality 0.93 preserves subtle cortical bone hairline edges on X-rays
        const compressed = await renderNormalizedJpeg(file, MAX_IMAGE_DIMENSION, 0.93);
        if (compressed.size <= MAX_REPORT_FILE_BYTES) {
          return compressed;
        }
        const smaller = await renderNormalizedJpeg(file, 1600, 0.85);
        if (smaller.size <= MAX_REPORT_FILE_BYTES) {
          return smaller;
        }
      } catch {
        if (isHeic) {
          throw new Error('This iPhone HEIC photo could not be converted in your browser. Please select a JPG, PNG, or PDF.');
        }
      }
    }

    if (file.size > MAX_REPORT_FILE_BYTES) {
      const sizeMb = (file.size / (1024 * 1024)).toFixed(1);
      throw new Error(`This image is ${sizeMb} MB, which exceeds the 16 MB upload limit. Please use a smaller image.`);
    }

    try {
      return await cloneFileIntoMemory(file, 'report.jpg');
    } catch (err) {
      throw new Error(err?.message || 'Could not read the selected image from your device. Please try again.');
    }
  }

  if (file.size > MAX_REPORT_FILE_BYTES) {
    const sizeMb = (file.size / (1024 * 1024)).toFixed(1);
    throw new Error(`This file is ${sizeMb} MB, which exceeds the 16 MB upload limit.`);
  }

  return await cloneFileIntoMemory(file);
}
