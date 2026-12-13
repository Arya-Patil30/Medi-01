/**
 * Shared multilingual Web Speech synthesis and recognition helpers.
 * Handles Chrome/Edge async voice loading, regional fallbacks (EN/HI/MR),
 * and sentence chunking to avoid Chromium's ~15s long-utterance cutoff.
 */

import { apiUrl } from './api';

let activeSpeechSession = 0;
let resumeHeartbeatId = null;
let activeAudioEl = null;
let activeAudioUrl = null;
let activeTtsAbort = null;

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

function chunkSpeechText(text, maxLen = 360) {
  if (!text) return [];
  if (text.length <= maxLen) return [text];

  const rawParts = text
    .split(/(?<=[.!?।])\s+/)
    .map((p) => p.trim())
    .filter(Boolean);

  const chunks = [];
  let buffer = '';
  for (const part of rawParts) {
    if ((buffer + ' ' + part).trim().length <= maxLen) {
      buffer = (buffer + ' ' + part).trim();
    } else {
      if (buffer) chunks.push(buffer);
      if (part.length <= maxLen) {
        buffer = part;
      } else {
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
        buffer = current;
      }
    }
  }
  if (buffer) chunks.push(buffer);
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
  if (activeTtsAbort) {
    try { activeTtsAbort.abort(); } catch {}
    activeTtsAbort = null;
  }
  if (activeAudioEl) {
    try {
      activeAudioEl.pause();
      activeAudioEl.src = '';
    } catch {}
    activeAudioEl = null;
  }
  if (activeAudioUrl) {
    try { URL.revokeObjectURL(activeAudioUrl); } catch {}
    activeAudioUrl = null;
  }
  if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
    try {
      window.speechSynthesis.cancel();
    } catch {}
  }
}

function _speakViaBrowserSynthesis(cleanText, language, sessionId, handlers = {}) {
  const { onEnd, onError } = handlers;
  if (typeof window === 'undefined' || !('speechSynthesis' in window)) {
    onError?.('unsupported');
    return;
  }
  const synth = window.speechSynthesis;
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
    return;
  }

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
  const speakIndex = (idx) => {
    if (activeSpeechSession !== sessionId) return;
    if (idx >= chunks.length) {
      clearHeartbeat();
      onEnd?.();
      return;
    }

    const chunkStartMs = Date.now();
    const utterance = new SpeechSynthesisUtterance(chunks[idx]);
    utterance.lang = chosenVoice?.lang || fallbackLang;
    if (chosenVoice) utterance.voice = chosenVoice;
    utterance.rate = 0.94;

    utterance.onstart = () => {
      if (activeSpeechSession !== sessionId) return;
      started = true;
    };

    utterance.onend = () => {
      if (activeSpeechSession !== sessionId) return;
      if (!started && Date.now() - chunkStartMs < 150 && cleanText.length > 25) {
        clearHeartbeat();
        onError?.('no_voices');
        return;
      }
      speakIndex(idx + 1);
    };

    utterance.onerror = (event) => {
      if (activeSpeechSession !== sessionId) return;
      const errCode = event?.error || 'synthesis-failed';
      if (chosenVoice && errCode !== 'canceled' && errCode !== 'interrupted') {
        const retryUtterance = new SpeechSynthesisUtterance(chunks[idx]);
        retryUtterance.lang = language === 'mr' ? 'hi-IN' : language === 'hi' ? 'hi-IN' : 'en-US';
        retryUtterance.rate = 0.94;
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

  setTimeout(() => {
    if (activeSpeechSession === sessionId) {
      speakIndex(0);
    }
  }, 65);
}

export function speakMultilingualText(text, language = 'en', handlers = {}) {
  const { onStart, onEnd, onError } = handlers;
  if (typeof window === 'undefined') {
    onError?.('unsupported');
    return false;
  }

  const cleanText = sanitizeSpeechText(text);
  if (!cleanText) {
    onEnd?.();
    return false;
  }

  stopSpeechPlayback();
  const sessionId = activeSpeechSession;
  onStart?.();

  // Prefer crisp human neural MP3 from backend TTS; fall back to browser synthesis if unavailable
  const controller = new AbortController();
  activeTtsAbort = controller;
  const timeoutId = setTimeout(() => controller.abort(), 12000);

  fetch(apiUrl('/api/assistant/tts'), {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text: cleanText, language }),
    signal: controller.signal
  })
    .then(async (res) => {
      clearTimeout(timeoutId);
      if (activeSpeechSession !== sessionId) return;
      if (!res.ok) throw new Error(`TTS HTTP ${res.status}`);
      const mp3Blob = await res.blob();
      if (activeSpeechSession !== sessionId || mp3Blob.size < 100) return;

      const url = URL.createObjectURL(mp3Blob);
      activeAudioUrl = url;
      const audio = new Audio(url);
      activeAudioEl = audio;

      audio.onended = () => {
        if (activeSpeechSession !== sessionId) return;
        stopSpeechPlayback();
        onEnd?.();
      };
      audio.onerror = () => {
        if (activeSpeechSession !== sessionId) return;
        _speakViaBrowserSynthesis(cleanText, language, sessionId, handlers);
      };

      await audio.play();
    })
    .catch((err) => {
      clearTimeout(timeoutId);
      if (activeSpeechSession !== sessionId) return;
      if (err?.name === 'NotAllowedError') {
        stopSpeechPlayback();
        onError?.('not-allowed');
        return;
      }
      _speakViaBrowserSynthesis(cleanText, language, sessionId, handlers);
    });

  return true;
}

function downsampleTo16k(float32Samples, inputSampleRate) {
  if (inputSampleRate === 16000) return float32Samples;
  const ratio = inputSampleRate / 16000;
  const outLen = Math.max(1, Math.round(float32Samples.length / ratio));
  const out = new Float32Array(outLen);
  for (let i = 0; i < outLen; i += 1) {
    const pos = i * ratio;
    const idx = Math.floor(pos);
    const frac = pos - idx;
    const s0 = float32Samples[idx] || 0;
    const s1 = float32Samples[Math.min(idx + 1, float32Samples.length - 1)] || s0;
    out[i] = s0 + (s1 - s0) * frac;
  }
  return out;
}

function encodePcmWavBlob(samples16k, sampleRate = 16000) {
  const numBytes = samples16k.length * 2;
  const buffer = new ArrayBuffer(44 + numBytes);
  const view = new DataView(buffer);

  const writeStr = (offset, str) => {
    for (let i = 0; i < str.length; i += 1) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };

  writeStr(0, 'RIFF');
  view.setUint32(4, 36 + numBytes, true);
  writeStr(8, 'WAVE');
  writeStr(12, 'fmt ');
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true);  // PCM format
  view.setUint16(22, 1, true);  // Mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, 'data');
  view.setUint32(40, numBytes, true);

  let offset = 44;
  for (let i = 0; i < samples16k.length; i += 1) {
    const clamped = Math.max(-1, Math.min(1, samples16k[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }
  return new Blob([buffer], { type: 'audio/wav' });
}

function normalizeSamples(samples, maxGain = 15) {
  let peak = 0;
  for (let i = 0; i < samples.length; i += 1) {
    const abs = Math.abs(samples[i]);
    if (abs > peak) peak = abs;
  }
  if (peak < 0.0003 || peak >= 0.7) {
    return { samples, peak };
  }
  const gain = Math.min(maxGain, 0.75 / peak);
  const boosted = new Float32Array(samples.length);
  for (let i = 0; i < samples.length; i += 1) {
    boosted[i] = Math.max(-1, Math.min(1, samples[i] * gain));
  }
  return { samples: boosted, peak };
}

/**
 * Capture raw microphone audio via Web Audio API and encode a 16kHz Mono PCM WAV Blob
 * for backend transcription when browser Web Speech API is unavailable/blocked.
 */
export async function startWavRecorder(onLevel, onAutoStop) {
  if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
    const err = new Error('getUserMedia unsupported');
    err.name = 'NotSupportedError';
    throw err;
  }

  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const AudioCtx = window.AudioContext || window.webkitAudioContext;
  const audioCtx = new AudioCtx();
  if (audioCtx.state === 'suspended') {
    await audioCtx.resume();
  }

  const source = audioCtx.createMediaStreamSource(stream);
  const processor = audioCtx.createScriptProcessor(4096, 1, 1);
  const zeroGain = audioCtx.createGain();
  zeroGain.gain.value = 0.0001; // Sub-audible non-zero gain keeps Chromium audio graph active

  const chunks = [];
  let totalSamples = 0;
  let maxPeakObserved = 0;
  const startedAt = Date.now();
  let ambientFloor = 0.008;
  let heardSpeech = false;
  let lastSpeechAt = 0;
  let autoTriggered = false;
  let stopped = false;

  processor.onaudioprocess = (event) => {
    if (stopped) return;
    const input = event.inputBuffer.getChannelData(0);
    let framePeak = 0;
    for (let i = 0; i < input.length; i += 1) {
      const v = Math.abs(input[i]);
      if (v > framePeak) framePeak = v;
    }
    if (framePeak > maxPeakObserved) maxPeakObserved = framePeak;
    onLevel?.(Math.min(100, Math.round(framePeak * 280)));
    chunks.push(new Float32Array(input));
    totalSamples += input.length;

    const now = Date.now();
    // Skip first 500ms mic startup transient; calibrate noise floor between 500-950ms
    if (now - startedAt >= 500 && now - startedAt < 950) {
      ambientFloor = Math.min(0.035, Math.max(ambientFloor, framePeak * 0.85));
    } else if (now - startedAt >= 950 && onAutoStop && !autoTriggered) {
      const speechThreshold = Math.min(0.07, Math.max(0.022, ambientFloor * 2.0));
      if (framePeak > speechThreshold) {
        heardSpeech = true;
        lastSpeechAt = now;
      } else if (heardSpeech && (now - startedAt >= 1400) && (now - lastSpeechAt >= 1150)) {
        autoTriggered = true;
        onAutoStop();
      }
    }
  };

  source.connect(processor);
  processor.connect(zeroGain);
  zeroGain.connect(audioCtx.destination);
  const cleanup = () => {
    try { processor.disconnect(); } catch {}
    try { source.disconnect(); } catch {}
    try { zeroGain.disconnect(); } catch {}
    try { stream.getTracks().forEach((t) => t.stop()); } catch {}
    try { audioCtx.close(); } catch {}
  };

  return {
    _nodes: [source, processor, zeroGain], // Prevent Chromium GC from dropping ScriptProcessor mid-capture
    cancel: () => {
      if (stopped) return;
      stopped = true;
      cleanup();
    },
    stop: () => {
      if (stopped) return null;
      stopped = true;
      const sampleRate = audioCtx.sampleRate || 16000;
      cleanup();

      const merged = new Float32Array(totalSamples);
      let cursor = 0;
      for (const chunk of chunks) {
        merged.set(chunk, cursor);
        cursor += chunk.length;
      }
      if (merged.length < 400) return { blob: null, peak: 0 };
      const downsampled = downsampleTo16k(merged, sampleRate);
      // Trim dead leading/trailing silence (keep 250ms padding) for faster STT upload & higher accuracy
      let startIdx = 0;
      let endIdx = downsampled.length - 1;
      while (startIdx < downsampled.length && Math.abs(downsampled[startIdx]) < 0.012) startIdx += 1;
      while (endIdx > startIdx && Math.abs(downsampled[endIdx]) < 0.012) endIdx -= 1;
      const trimmed = startIdx < endIdx
        ? downsampled.slice(Math.max(0, startIdx - 4000), Math.min(downsampled.length, endIdx + 4000))
        : downsampled;
      const { samples: boosted, peak } = normalizeSamples(trimmed);
      return {
        blob: encodePcmWavBlob(boosted, 16000),
        peak: Math.max(peak, maxPeakObserved)
      };
    }
  };
}
