/**
 * Shared multilingual Web Speech synthesis and recognition helpers.
 * Handles Chrome/Edge async voice loading, regional fallbacks (EN/HI/MR),
 * and sentence chunking to avoid Chromium's ~15s long-utterance cutoff.
 */

let activeSpeechSession = 0;
let resumeHeartbeatId = null;

export function getRecognitionLangCandidates(language) {
  if (language === 'mr') return ['mr-IN', 'hi-IN', 'en-IN'];
  if (language === 'hi') return ['hi-IN', 'en-IN'];
  return ['en-IN', 'en-US'];
}

export function sanitizeSpeechText(text) {
  return String(text || '')
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/gu, '')
    .replace(/[*#_`•]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

export function preloadSpeechVoices(callback) {
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) return () => {};
  const synth = window.speechSynthesis;
  const notify = () => {
    if (callback) callback(synth.getVoices() || []);
  };
  notify();
  if (typeof synth.addEventListener === 'function') {
    synth.addEventListener('voiceschanged', notify);
    return () => synth.removeEventListener('voiceschanged', notify);
  }
  return () => {};
}

function pickBestVoice(voices, language) {
  if (!voices || voices.length === 0) return null;
  const lower = (s) => (s || '').toLowerCase();

  if (language === 'mr') {
    return (
      voices.find((v) => lower(v.lang) === 'mr-in') ||
      voices.find((v) => lower(v.lang).startsWith('mr')) ||
      voices.find((v) => lower(v.lang) === 'hi-in') ||
      voices.find((v) => lower(v.lang).startsWith('hi')) ||
      voices.find((v) => lower(v.lang) === 'en-in') ||
      null
    );
  }
  if (language === 'hi') {
    return (
      voices.find((v) => lower(v.lang) === 'hi-in') ||
      voices.find((v) => lower(v.lang).startsWith('hi')) ||
      voices.find((v) => lower(v.lang) === 'en-in') ||
      null
    );
  }
  return (
    voices.find((v) => lower(v.lang) === 'en-in') ||
    voices.find((v) => lower(v.lang) === 'en-us') ||
    voices.find((v) => lower(v.lang).startsWith('en')) ||
    voices[0] ||
    null
  );
}

function chunkSpeechText(text, maxLen = 160) {
  if (!text) return [];
  const rawParts = text
    .split(/(?<=[.!?।])\s+/)
    .map((p) => p.trim())
    .filter(Boolean);

  const chunks = [];
  for (const part of rawParts) {
    if (part.length <= maxLen) {
      chunks.push(part);
      continue;
    }
    const words = part.split(/\s+/);
    let current = '';
    for (const w of words) {
      if ((current + ' ' + w).trim().length > maxLen && current) {
        chunks.push(current.trim());
        current = w;
      } else {
        current = (current + ' ' + w).trim();
      }
    }
    if (current) chunks.push(current);
  }
  return chunks;
}

function clearHeartbeat() {
  if (resumeHeartbeatId !== null) {
    clearInterval(resumeHeartbeatId);
    resumeHeartbeatId = null;
  }
}

export function stopSpeechPlayback() {
  activeSpeechSession += 1;
  clearHeartbeat();
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {}
  }
}

export function speakMultilingualText(text, language = 'en', handlers = {}) {
  const { onStart, onEnd, onError } = handlers;
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    onError?.('unsupported');
    return false;
  }

  const cleanText = sanitizeSpeechText(text);
  if (!cleanText) {
    onEnd?.();
    return false;
  }

  const synth = window.speechSynthesis;
  activeSpeechSession += 1;
  const sessionId = activeSpeechSession;
  clearHeartbeat();

  try {
    synth.cancel();
    if (synth.paused) synth.resume();
  } catch {}

  const voices = synth.getVoices() || [];
  const chosenVoice = pickBestVoice(voices, language);
  const fallbackLang = language === 'mr' ? 'mr-IN' : language === 'hi' ? 'hi-IN' : 'en-US';
  const chunks = chunkSpeechText(cleanText);

  if (chunks.length === 0) {
    onEnd?.();
    return false;
  }

  // Chromium workaround: keep speech queue alive across >15s utterances
  resumeHeartbeatId = setInterval(() => {
    if (activeSpeechSession !== sessionId) {
      clearHeartbeat();
      return;
    }
    try {
      if (synth.paused) synth.resume();
    } catch {}
  }, 5000);

  let started = false;
  const speakStartMs = Date.now();
  const speakIndex = (idx) => {
    if (activeSpeechSession !== sessionId) return;
    if (idx >= chunks.length) {
      clearHeartbeat();
      onEnd?.();
      return;
    }

    const utterance = new SpeechSynthesisUtterance(chunks[idx]);
    utterance.lang = chosenVoice?.lang || fallbackLang;
    if (chosenVoice) utterance.voice = chosenVoice;
    utterance.rate = 0.96;

    utterance.onstart = () => {
      if (activeSpeechSession !== sessionId) return;
      if (!started) {
        started = true;
        onStart?.();
      }
    };

    utterance.onend = () => {
      if (activeSpeechSession !== sessionId) return;
      if (!started && Date.now() - speakStartMs < 150 && cleanText.length > 25) {
        clearHeartbeat();
        onError?.('no_voices');
        return;
      }
      speakIndex(idx + 1);
    };

    utterance.onerror = (event) => {
      if (activeSpeechSession !== sessionId) return;
      const errCode = event?.error || 'synthesis-failed';
      // Retry without custom voice constraint if a specific voice failed
      if (chosenVoice && errCode !== 'canceled' && errCode !== 'interrupted') {
        const retryUtterance = new SpeechSynthesisUtterance(chunks[idx]);
        retryUtterance.lang = language === 'mr' ? 'hi-IN' : language === 'hi' ? 'hi-IN' : 'en-US';
        retryUtterance.rate = 0.96;
        retryUtterance.onend = () => speakIndex(idx + 1);
        retryUtterance.onerror = (retryErr) => {
          clearHeartbeat();
          onError?.(retryErr?.error || errCode);
        };
        synth.speak(retryUtterance);
        return;
      }
      clearHeartbeat();
      if (errCode !== 'canceled' && errCode !== 'interrupted') {
        onError?.(errCode);
      } else {
        onEnd?.();
      }
    };

    synth.speak(utterance);
  };

  onStart?.();
  speakIndex(0);
  return true;
}
