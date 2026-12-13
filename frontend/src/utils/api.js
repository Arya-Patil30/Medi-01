const DEFAULT_PROD_API_BASE = 'https://medikiosk-1-fas9.onrender.com';
const VERCEL_PROXY_SAFE_BODY_BYTES = 3.8 * 1024 * 1024;

let activeWarmupPromise = null;
let lastWarmupAt = 0;

function isLocalHostname(hostname) {
  return /^(localhost|127\.0\.0\.1|0\.0\.0\.0|\[::1\])$/i.test(hostname || '');
}

/**
 * Normalizes an API base URL by stripping trailing slashes and any accidental
 * trailing `/api` segment so paths starting with `/api/...` never duplicate `/api`.
 */
export function normalizeApiBase(rawBase) {
  if (!rawBase || typeof rawBase !== 'string') return '';
  let cleaned = rawBase
    .trim()
    .replace(/\/+$/, '')
    .replace(/\/api$/i, '');

  if (typeof window !== 'undefined' && import.meta.env.PROD) {
    const pageProtocol = window.location?.protocol;
    const pageHost = window.location?.hostname;
    try {
      const parsed = new URL(cleaned);
      // Never allow an accidental localhost/loopback URL in production builds
      if (isLocalHostname(parsed.hostname) && !isLocalHostname(pageHost)) {
        return DEFAULT_PROD_API_BASE;
      }
      // Prevent mixed-content blocks on HTTPS mobile & desktop browsers
      if (pageProtocol === 'https:' && parsed.protocol === 'http:') {
        parsed.protocol = 'https:';
        cleaned = parsed.toString().replace(/\/+$/, '');
      }
    } catch {
      if (/^http:\/\/(localhost|127\.0\.0\.1)/i.test(cleaned) && !isLocalHostname(pageHost)) {
        return DEFAULT_PROD_API_BASE;
      }
    }
  }

  return cleaned;
}

const configuredBase = import.meta.env.VITE_API_BASE_URL;

export const API_BASE_URL = normalizeApiBase(
  configuredBase && configuredBase.trim()
    ? configuredBase
    : import.meta.env.PROD
      ? DEFAULT_PROD_API_BASE
      : ''
);

/**
 * Builds a complete request URL using VITE_API_BASE_URL in production
 * while preserving relative `/api/...` URLs for Vite's local dev proxy.
 */
export function apiUrl(path) {
  if (!path) return API_BASE_URL || '/';
  if (/^https?:\/\//i.test(path)) return path;
  let cleanPath = path.startsWith('/') ? path : `/${path}`;
  cleanPath = cleanPath.replace(/^\/api\/api(\/|$)/i, '/api$1');
  return API_BASE_URL ? `${API_BASE_URL}${cleanPath}` : cleanPath;
}

/**
 * Builds a same-origin `/api/...` URL routed through Vite dev proxy or Vercel rewrites.
 */
export function sameOriginApiUrl(path) {
  if (!path) return '/api';
  if (/^https?:\/\//i.test(path)) {
    try {
      const parsed = new URL(path);
      return `${parsed.pathname}${parsed.search}`;
    } catch {
      return path;
    }
  }
  let cleanPath = path.startsWith('/') ? path : `/${path}`;
  cleanPath = cleanPath.replace(/^\/api\/api(\/|$)/i, '/api$1');
  return cleanPath;
}

function estimateBodyBytes(body) {
  if (!body) return 0;
  if (typeof body === 'string') return body.length;
  if (body instanceof Blob) return body.size;
  if (body instanceof ArrayBuffer) return body.byteLength;
  if (typeof FormData !== 'undefined' && body instanceof FormData) {
    let total = 0;
    for (const [, value] of body.entries()) {
      if (value instanceof Blob) total += value.size;
      else if (typeof value === 'string') total += value.length;
    }
    return total;
  }
  return 0;
}

function canUseSameOriginFallback(path, body) {
  if (typeof window === 'undefined' || !import.meta.env.PROD) return false;
  if (/^https?:\/\//i.test(path || '')) return false;
  if (isLocalHostname(window.location?.hostname)) return false;
  if (!API_BASE_URL) return false;
  try {
    const apiOrigin = new URL(API_BASE_URL).origin;
    if (apiOrigin === window.location.origin) return false;
  } catch {
    return false;
  }
  return estimateBodyBytes(body) <= VERCEL_PROXY_SAFE_BODY_BYTES;
}

export function isNetworkFetchError(err) {
  if (!err) return false;
  if (err.name === 'AbortError') return false;
  const msg = String(err.message || err).toLowerCase();
  return (
    err instanceof TypeError ||
    msg.includes('failed to fetch') ||
    msg.includes('load failed') ||
    msg.includes('networkerror') ||
    msg.includes('network request failed') ||
    msg.includes('the internet connection appears to be offline')
  );
}

/**
 * Formats network, timeout, and CORS/offline failures into clear, actionable error messages.
 */
export function formatNetworkError(err, actionLabel = 'report analysis') {
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return 'No internet connection detected. Please reconnect to Wi-Fi or mobile data and try again.';
  }
  if (err?.name === 'AbortError' || err?.isTimeout) {
    return `The ${actionLabel} request timed out. If the server was waking up or your file is large, please wait a moment and try again.`;
  }
  if (isNetworkFetchError(err)) {
    return `Unable to reach the analysis server during ${actionLabel}. The backend may be waking up from sleep or blocked by your current network. Please retry in a few seconds.`;
  }
  return err?.message || `Unexpected error during ${actionLabel}.`;
}

/**
 * Extracts a meaningful server error message from a non-2xx HTTP response.
 */
export async function extractApiError(res, fallbackMessage = 'Request failed') {
  const status = res?.status;
  let rawText = '';
  try {
    rawText = await res.text();
  } catch {
    rawText = '';
  }

  let parsed = null;
  if (rawText) {
    try {
      parsed = JSON.parse(rawText);
    } catch {
      parsed = null;
    }
  }

  const serverDetail = parsed?.message || parsed?.error || parsed?.detail;
  if (serverDetail) {
    return status ? `${serverDetail} (HTTP ${status})` : serverDetail;
  }

  if (status === 413) {
    return 'File is too large (max 16 MB). Please upload a smaller PDF or compressed image. (HTTP 413)';
  }
  if (status === 401 || status === 403) {
    return `Authentication or permission error (HTTP ${status}). Please sign in again or continue as guest.`;
  }
  if (status === 502 || status === 503 || status === 504) {
    return `Analysis server is temporarily starting up or busy (HTTP ${status}). Please retry in a few seconds.`;
  }
  return status ? `${fallbackMessage} (HTTP ${status})` : fallbackMessage;
}

async function fetchWithTimeout(url, fetchOptions, timeoutMs) {
  const controller = new AbortController();
  let timedOut = false;
  const externalSignal = fetchOptions?.signal;

  const onExternalAbort = () => controller.abort();
  if (externalSignal) {
    if (externalSignal.aborted) controller.abort();
    else externalSignal.addEventListener('abort', onExternalAbort, { once: true });
  }

  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  try {
    return await fetch(url, { ...fetchOptions, signal: controller.signal });
  } catch (err) {
    if (timedOut) {
      const timeoutErr = new Error('Request timed out');
      timeoutErr.name = 'AbortError';
      timeoutErr.isTimeout = true;
      throw timeoutErr;
    }
    throw err;
  } finally {
    clearTimeout(timer);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', onExternalAbort);
    }
  }
}

/**
 * Lightweight deduplicated health check to wake sleeping backend instances before uploads.
 */
export async function warmUpBackend(timeoutMs = 25000) {
  const now = Date.now();
  if (now - lastWarmupAt < 30000 && !activeWarmupPromise) {
    return true;
  }
  if (activeWarmupPromise) {
    return activeWarmupPromise;
  }

  activeWarmupPromise = (async () => {
    const candidates = [apiUrl('/api/health')];
    if (canUseSameOriginFallback('/api/health', null)) {
      candidates.push(sameOriginApiUrl('/api/health'));
    }
    for (const target of candidates) {
      try {
        const res = await fetchWithTimeout(target, { method: 'GET', cache: 'no-store' }, timeoutMs);
        if (res.ok) {
          lastWarmupAt = Date.now();
          return true;
        }
      } catch {
        // Try next candidate
      }
    }
    return false;
  })().finally(() => {
    activeWarmupPromise = null;
  });

  return activeWarmupPromise;
}

/**
 * Resilient fetch wrapper for mobile and desktop browsers:
 * - Enforces request timeouts so mobile sockets don't hang forever
 * - Falls back to Vercel's same-origin `/api/*` rewrite when cross-origin fails on mobile networks
 * - Wakes sleeping Render backend and retries transient network/502-504 errors once
 */
export async function apiFetch(path, options = {}) {
  const {
    timeoutMs = 65000,
    retryOnNetworkError = true,
    allowSameOriginFallback = true,
    onStatus,
    actionLabel = 'server request',
    ...fetchOptions
  } = options;

  const primaryUrl = apiUrl(path);
  const proxyEligible = allowSameOriginFallback && canUseSameOriginFallback(path, fetchOptions.body);
  const proxyUrl = proxyEligible ? sameOriginApiUrl(path) : null;

  let lastError = null;

  try {
    const res = await fetchWithTimeout(primaryUrl, fetchOptions, timeoutMs);
    if (res.status !== 502 && res.status !== 503 && res.status !== 504) {
      lastWarmupAt = Date.now();
      return res;
    }
    lastError = new Error(`Server temporarily unavailable (HTTP ${res.status})`);
    lastError.response = res;
  } catch (err) {
    lastError = err;
    if (err?.name === 'AbortError' && !err?.isTimeout) {
      throw err;
    }
    if (typeof navigator !== 'undefined' && navigator.onLine === false) {
      throw new Error(formatNetworkError(err, actionLabel));
    }
  }

  // Fallback 1: Same-origin Vercel /api proxy (avoids mobile cross-origin/CORS/ISP quirks)
  if (proxyUrl && proxyUrl !== primaryUrl && (isNetworkFetchError(lastError) || lastError?.response)) {
    try {
      onStatus?.('Retrying via secure same-origin route...');
      const proxyRes = await fetchWithTimeout(proxyUrl, fetchOptions, timeoutMs);
      if (proxyRes.status !== 502 && proxyRes.status !== 503 && proxyRes.status !== 504) {
        lastWarmupAt = Date.now();
        return proxyRes;
      }
      lastError = new Error(`Server temporarily unavailable (HTTP ${proxyRes.status})`);
      lastError.response = proxyRes;
    } catch (proxyErr) {
      lastError = proxyErr;
    }
  }

  // Fallback 2: Wake sleeping Render instance and retry primary once
  if (retryOnNetworkError && (isNetworkFetchError(lastError) || lastError?.isTimeout || lastError?.response)) {
    onStatus?.('Waking up medical analysis server, retrying...');
    await warmUpBackend(35000);
    try {
      const retryRes = await fetchWithTimeout(primaryUrl, fetchOptions, timeoutMs);
      lastWarmupAt = Date.now();
      return retryRes;
    } catch (retryErr) {
      lastError = retryErr;
    }
  }

  if (lastError?.response) {
    return lastError.response;
  }
  throw new Error(formatNetworkError(lastError, actionLabel));
}
