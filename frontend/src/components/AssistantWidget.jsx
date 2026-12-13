import React, { useState, useRef, useEffect } from 'react';
import {
  X, Send, Bot, User, Mic, MicOff, Volume2, VolumeX,
  ArrowRight, Clock, AlertTriangle, Leaf, Stethoscope, Square
} from 'lucide-react';
import { Link } from 'react-router-dom';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { apiUrl } from '../utils/api';
import {
  getRecognitionLangCandidates,
  preloadSpeechVoices,
  speakMultilingualText,
  startWavRecorder,
  stopSpeechPlayback
} from '../utils/voiceSpeech';

function buildWelcomeText(language) {
  if (language === 'hi') {
    return (
      "नमस्ते! मैं आपका मेडीकियोस्क वॉइस स्वास्थ्य मित्र हूँ।\n" +
      "• सामान्य लक्षणों (खांसी, बुखार, एसिडिटी, सिरदर्द) के घरेलू उपाय, कितने दिन करें और कब डॉक्टर को दिखाएं पूछें।\n" +
      "• डॉक्टर अपॉइंटमेंट, लैब रिपोर्ट, 3D शरीर या सरकारी योजनाओं की जानकारी लें।\n" +
      "बोलकर पूछने के लिए नीचे 🎙️ माइक बटन दबाएं!"
    );
  }
  if (language === 'mr') {
    return (
      "नमस्कार! मी आपला मेडीकिओस्क व्हॉइस आरोग्य सहाय्यक आहे.\n" +
      "• सामान्य आजारांवर (खोकला, ताप, अ‍ॅसिडिटी, डोकेदुखी) घरगुती उपाय, किती दिवस करावे आणि डॉक्टरांकडे कधी जावे ते विचारा.\n" +
      "• डॉक्टर अपॉइंटमेंट, रक्त अहवाल, 3D शरीर आणि शासकीय योजनांविषयी माहिती मिळवा.\n" +
      "बोलून विचारण्यासाठी खालील 🎙️ माइक बटण दाबा!"
    );
  }
  return (
    "Hello! I am your Medikiosk Voice Healthcare Assistant.\n" +
    "• Ask for home remedies for common symptoms (cough, fever, acidity, headache), how many days to follow them, and signs to visit a doctor.\n" +
    "• Get help booking doctors, understanding lab reports, 3D anatomy, or govt schemes.\n" +
    "Tap the 🎙️ microphone below to talk with voice!"
  );
}

function FormattedMessageText({ text }) {
  const parts = String(text || '').split(/(\*\*[^*]+\*\*)/g);
  return (
    <p className="whitespace-pre-line text-[13px]">
      {parts.map((part, idx) =>
        part.startsWith('**') && part.endsWith('**') ? (
          <strong key={idx} className="font-semibold">
            {part.slice(2, -2)}
          </strong>
        ) : (
          <React.Fragment key={idx}>{part}</React.Fragment>
        )
      )}
    </p>
  );
}

export default function AssistantWidget() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([]);
  const [inputText, setInputText] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [isRecordingWav, setIsRecordingWav] = useState(false);
  const [isTranscribing, setIsTranscribing] = useState(false);
  const [recordingSeconds, setRecordingSeconds] = useState(0);
  const [micLevel, setMicLevel] = useState(0);
  const [offerDirectRecord, setOfferDirectRecord] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState(null);
  const [autoSpeak, setAutoSpeak] = useState(true);
  const [voiceError, setVoiceError] = useState('');
  const [liveTranscript, setLiveTranscript] = useState('');

  const messagesEndRef = useRef(null);
  const recognitionRef = useRef(null);
  const wavRecorderRef = useRef(null);
  const wavIntervalRef = useRef(null);
  const speechBlockedRef = useRef(
    (typeof navigator !== 'undefined' && /\b(Electron|wv)\b/i.test(navigator.userAgent)) ||
    (typeof localStorage !== 'undefined' && localStorage.getItem('medikiosk_prefer_wav') === '1')
  );
  const transcriptBufferRef = useRef('');
  const silenceTimerRef = useRef(null);
  const noInputTimerRef = useRef(null);
  const userStoppedRef = useRef(false);
  const { language, t, tr } = useLanguage();
  const { user } = useAuth();

  // Sync initial welcome greeting when language changes before chat starts
  useEffect(() => {
    const welcomeText = buildWelcomeText(language);
    setMessages((prev) => {
      if (prev.length === 0 || (prev.length === 1 && prev[0].id === 1)) {
        return [
          {
            id: 1,
            sender: 'bot',
            text: welcomeText,
            spokenText: welcomeText,
            time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
          }
        ];
      }
      return prev;
    });
  }, [language]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isOpen, liveTranscript]);

  // Preload OS speech synthesis voices & clean up on unmount
  useEffect(() => {
    const unsubscribeVoices = preloadSpeechVoices();
    return () => {
      unsubscribeVoices();
      clearTimeout(silenceTimerRef.current);
      clearTimeout(noInputTimerRef.current);
      clearInterval(wavIntervalRef.current);
      try { wavRecorderRef.current?.cancel(); } catch {}
      try {
        recognitionRef.current?.stop();
      } catch {}
      stopSpeechPlayback();
    };
  }, []);

  const stopSpeaking = () => {
    stopSpeechPlayback();
    setIsSpeaking(false);
    setSpeakingMsgId(null);
  };

  const speakText = (text, msgId = null) => {
    if (!text) return;
    if (typeof window === 'undefined') return;

    speakMultilingualText(text, language, {
      onStart: () => {
        setIsSpeaking(true);
        setSpeakingMsgId(msgId);
      },
      onEnd: () => {
        setIsSpeaking(false);
        setSpeakingMsgId(null);
      },
      onError: (errCode) => {
        setIsSpeaking(false);
        setSpeakingMsgId(null);
        if (errCode === 'not-allowed') {
          setVoiceError(tr(
            "Audio playback blocked by browser. Tap 'Listen' directly to play audio.",
            "ब्राउज़र ने ऑडियो रोका है। सुनने के लिए 'सुनें' बटन दबाएं।",
            "ब्राउझरने आवाज थांबवली आहे. ऐकण्यासाठी 'ऐका' बटण दाबा."
          ));
        } else if (errCode === 'no_voices') {
          setVoiceError(tr(
            "No system speech voices detected in this browser window. Open in Google Chrome / Edge desktop for voice playback.",
            "इस ब्राउज़र में सिस्टम वॉइस उपलब्ध नहीं है। वॉइस सुनने के लिए डेस्कटॉप Chrome / Edge में खोलें।",
            "या ब्राउझरमध्ये सिस्टम आवाज उपलब्ध नाहीत. आवाज ऐकण्यासाठी Chrome किंवा Edge डेस्कटॉप वापरा."
          ));
        } else if (errCode !== 'canceled' && errCode !== 'interrupted') {
          setVoiceError(tr(
            "Browser speech voice unavailable for this language. Please check OS/browser sound settings.",
            "इस भाषा के लिए ब्राउज़र वॉइस उपलब्ध नहीं है। कृपया ब्राउज़र/सिस्टम साउंड जांचें।",
            "या भाषेसाठी ब्राउझरमधील आवाज सेवा उपलब्ध नाही. कृपया सिस्टम ध्वनी तपासा."
          ));
        }
      }
    });
  };

  const mapSpeechError = (errCode) => {
    switch (errCode) {
      case 'not-allowed':
      case 'service-not-allowed':
        return tr(
          "Microphone access blocked. Allow mic permission in your browser's address bar and retry.",
          "माइक्रोफ़ोन अनुमति बंद है। ब्राउज़र के एड्रेस बार में माइक की अनुमति दें और फिर प्रयास करें।",
          "मायक्रोफोन परवानगी बंद आहे. ब्राउझरच्या अ‍ॅड्रेस बारमधून माइकला परवानगी द्या."
        );
      case 'audio-capture':
        return tr(
          "No microphone detected. Connect/enable a microphone in system settings.",
          "कोई माइक्रोफ़ोन नहीं मिला। कृपया अपना माइक कनेक्ट व चालू करें।",
          "कोणताही मायक्रोफोन आढळला नाही. कृपया माइक जोडलेला आणि सुरू असल्याची खात्री करा."
        );
      case 'network':
        return tr(
          "Voice recognition requires Google Chrome / Edge online speech access. You can type or tap a quick symptom below.",
          "वॉइस इनपुट के लिए Chrome / Edge ऑनलाइन स्पीच सेवा आवश्यक है। आप नीचे लक्षण टाइप या चुन सकते हैं।",
          "आवाज ओळखण्यासाठी Chrome / Edge मधील ऑनलाइन स्पीच सेवा आवश्यक आहे. तुम्ही खाली टाइप करूनही विचारू शकता."
        );
      case 'no-speech':
        return tr(
          "No voice heard. Tap the mic button and speak clearly near your microphone.",
          "आवाज सुनाई नहीं दी। माइक दबाएं और स्पष्ट बोलें।",
          "आवाज ऐकू आला नाही. माइक दाबून स्पष्टपणे बोला."
        );
      default:
        return tr(
          "Could not start voice input in this browser window. Please use Chrome/Edge or type below.",
          "इस ब्राउज़र में वॉइस इनपुट शुरू नहीं हो सका। कृपया Chrome/Edge उपयोग करें या टाइप करें।",
          "या ब्राउझरमध्ये आवाज इनपुट सुरू होऊ शकले नाही. कृपया Chrome/Edge वापरा किंवा खाली टाइप करा."
        );
    }
  };

  const clearVoiceTimers = () => {
    clearTimeout(silenceTimerRef.current);
    clearTimeout(noInputTimerRef.current);
    clearInterval(wavIntervalRef.current);
  };

  const stopAndSubmitWavRecording = async () => {
    clearInterval(wavIntervalRef.current);
    const recorder = wavRecorderRef.current;
    wavRecorderRef.current = null;
    setIsRecordingWav(false);
    setRecordingSeconds(0);
    setMicLevel(0);
    if (!recorder) return;

    const result = recorder.stop();
    const wavBlob = result?.blob || null;
    const peak = result?.peak || 0;
    if (!wavBlob) {
      setVoiceError(mapSpeechError('no-speech'));
      return;
    }
    if (peak < 0.0003) {
      setVoiceError(tr(
        "Microphone captured 0% audio. Check that your mic is unmuted and selected in Windows / browser settings.",
        "माइक्रोफ़ोन से कोई आवाज़ (0%) नहीं आई। कृपया Windows / ब्राउज़र में माइक अनम्यूट और सही सेटिंग जांचें।",
        "मायक्रोफोनमधून कोणताही आवाज (0%) आला नाही. कृपया Windows / ब्राउझरमध्ये माइक सुरू असल्याची खात्री करा."
      ));
      return;
    }

    setIsTranscribing(true);
    setVoiceError('');
    setOfferDirectRecord(false);
    try {
      const formData = new FormData();
      formData.append('audio', wavBlob, 'voice.wav');
      formData.append('language', language);
      const res = await fetch(apiUrl('/api/assistant/transcribe'), {
        method: 'POST',
        body: formData
      });
      const rawText = await res.text();
      let data = {};
      try {
        data = rawText ? JSON.parse(rawText) : {};
      } catch {
        data = {};
      }
      if (res.ok && data.transcript) {
        setInputText(data.transcript);
        handleSendRef.current?.(data.transcript, { fromVoice: true });
      } else {
        setVoiceError(res.status === 422 ? mapSpeechError('no-speech') : (data.error || mapSpeechError('no-speech')));
      }
    } catch {
      setVoiceError(tr(
        "Could not transcribe audio recording. Please check server connection or type below.",
        "आवाज ट्रांसक्राइब नहीं हो सकी। कृपया कनेक्शन जांचें या नीचे टाइप करें।",
        "आवाज रूपांतरित होऊ शकली नाही. कृपया कनेक्शन तपासा किंवा खाली टाइप करा."
      ));
    } finally {
      setIsTranscribing(false);
    }
  };

  const stopAndSubmitRef = useRef(null);
  stopAndSubmitRef.current = stopAndSubmitWavRecording;

  const startWavFallbackRecording = async () => {
    stopSpeaking();
    clearVoiceTimers();
    setVoiceError('');
    setOfferDirectRecord(false);
    setMicLevel(0);
    setLiveTranscript('');

    try {
      const recorder = await startWavRecorder(
        (lvl) => setMicLevel(lvl),
        () => stopAndSubmitRef.current?.()
      );
      wavRecorderRef.current = recorder;
      setIsRecordingWav(true);
      setRecordingSeconds(0);

      let elapsed = 0;
      wavIntervalRef.current = setInterval(() => {
        elapsed += 1;
        setRecordingSeconds(elapsed);
        if (elapsed >= 10) {
          stopAndSubmitRef.current?.();
        }
      }, 1000);
    } catch (permErr) {
      const name = permErr?.name || '';
      if (name === 'NotAllowedError' || name === 'PermissionDeniedError' || name === 'SecurityError') {
        setVoiceError(mapSpeechError('not-allowed'));
      } else if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
        setVoiceError(mapSpeechError('audio-capture'));
      } else {
        setVoiceError(tr(
          "Voice recording unsupported in this window. Please type or use Chrome/Edge desktop.",
          "इस विंडो में माइक रिकॉर्डिंग उपलब्ध नहीं है। कृपया टाइप करें या Chrome/Edge खोलें।",
          "या विंडोमध्ये माइक रेकॉर्डिंग उपलब्ध नाही. कृपया टाइप करा किंवा Chrome/Edge वापरा."
        ));
      }
    }
  };

  const startRecognitionAttempt = (langCandidates, index = 0) => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition || index >= langCandidates.length) {
      clearVoiceTimers();
      setIsListening(false);
      setLiveTranscript('');
      speechBlockedRef.current = true;
      try { localStorage.setItem('medikiosk_prefer_wav', '1'); } catch {}
      startWavFallbackRecording();
      return;
    }

    const recognition = new SpeechRecognition();
    recognitionRef.current = recognition;
    recognition.lang = langCandidates[index];
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    let finalTranscript = '';
    let retryingFallbackLang = false;
    transcriptBufferRef.current = '';

    recognition.onstart = () => {
      setIsListening(true);
      clearTimeout(noInputTimerRef.current);
      noInputTimerRef.current = setTimeout(() => {
        if (!transcriptBufferRef.current) {
          setVoiceError(tr(
            "Still waiting for voice... Check mic access or tap Stop to try direct recording.",
            "आवाज नहीं मिल रही... अपना माइक जांचें या नीचे लक्षण चुनें।",
            "आवाज येत नाहीये... माइक तपासा किंवा खालील पर्याय निवडा."
          ));
        }
      }, 6500);
    };

    recognition.onresult = (event) => {
      clearTimeout(noInputTimerRef.current);
      setVoiceError('');
      let interim = '';
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const piece = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalTranscript += ` ${piece}`;
        } else {
          interim += ` ${piece}`;
        }
      }
      const combined = [finalTranscript.trim(), interim.trim()].filter(Boolean).join(' ');
      transcriptBufferRef.current = combined;
      setLiveTranscript(combined);
      setInputText(combined);
    };

    recognition.onerror = (event) => {
      const errCode = event?.error || 'aborted';
      if (errCode === 'language-not-supported' && index + 1 < langCandidates.length) {
        retryingFallbackLang = true;
        startRecognitionAttempt(langCandidates, index + 1);
        return;
      }
      clearVoiceTimers();
      setIsListening(false);
      setLiveTranscript('');
      if (errCode === 'aborted' && (userStoppedRef.current || transcriptBufferRef.current)) {
        return;
      }
      // Automatically switch to 16kHz WAV mic recording when browser Web Speech service is blocked
      if (errCode === 'network' || errCode === 'service-not-allowed' || errCode === 'language-not-supported') {
        speechBlockedRef.current = true;
        try { localStorage.setItem('medikiosk_prefer_wav', '1'); } catch {}
        startWavFallbackRecording();
        return;
      }
      setOfferDirectRecord(errCode === 'no-speech');
      setVoiceError(mapSpeechError(errCode));
    };

    recognition.onend = () => {
      if (retryingFallbackLang) return;
      clearVoiceTimers();
      setIsListening(false);
      setLiveTranscript('');
      const captured = (transcriptBufferRef.current || finalTranscript).trim();
      transcriptBufferRef.current = '';
      if (captured) {
        setInputText(captured);
        handleSendRef.current?.(captured, { fromVoice: true });
      }
    };

    recognition.start();
  };

  // Speech Recognition synchronously on click; falls back seamlessly to WAV recording if blocked
  const handleToggleVoice = () => {
    if (isTranscribing) return;

    if (isRecordingWav) {
      stopAndSubmitWavRecording();
      return;
    }

    if (isListening) {
      userStoppedRef.current = true;
      clearVoiceTimers();
      try {
        recognitionRef.current?.stop();
      } catch {}
      setIsListening(false);
      setLiveTranscript('');
      return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition || speechBlockedRef.current) {
      startWavFallbackRecording();
      return;
    }

    userStoppedRef.current = false;
    stopSpeaking();
    clearVoiceTimers();
    setVoiceError('');
    setLiveTranscript('');

    try {
      const candidates = getRecognitionLangCandidates(language);
      startRecognitionAttempt(candidates, 0);
    } catch (err) {
      console.error(err);
      clearVoiceTimers();
      setIsListening(false);
      setLiveTranscript('');
      startWavFallbackRecording();
    }
  };

  // Allow PatientDashboard or any page to open & start voice synchronously inside click handler
  const toggleVoiceRef = useRef(handleToggleVoice);
  toggleVoiceRef.current = handleToggleVoice;
  const isVoiceBusyRef = useRef(false);
  isVoiceBusyRef.current = isListening || isRecordingWav || isTranscribing;
  useEffect(() => {
    const onOpenAssistant = (event) => {
      setIsOpen(true);
      if (event?.detail?.startVoice && !isVoiceBusyRef.current) {
        toggleVoiceRef.current?.();
      }
    };
    window.addEventListener('medikiosk:open-assistant', onOpenAssistant);
    return () => window.removeEventListener('medikiosk:open-assistant', onOpenAssistant);
  }, []);

  const handleSendRef = useRef(null);

  const handleSend = async (overrideText, options = {}) => {
    const textToSend = (overrideText || inputText || '').trim();
    if (!textToSend || isLoading) return;

    const userMessage = {
      id: Date.now(),
      sender: 'user',
      text: textToSend,
      time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputText('');
    setVoiceError('');
    setIsLoading(true);

    try {
      const res = await fetch(apiUrl('/api/assistant/chat'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: textToSend,
          language,
          user_name: user?.full_name?.split(' ')[0] || 'Friend'
        })
      });

      const rawText = await res.text();
      const data = rawText ? JSON.parse(rawText) : {};
      if (!res.ok || !data.response) {
        throw new Error(data.error || `Assistant HTTP ${res.status}`);
      }
      const botId = Date.now() + 1;
      const botMessage = {
        id: botId,
        sender: 'bot',
        text: data.response,
        spokenText: data.spoken_text || data.response,
        isEmergency: data.is_emergency,
        remedyCard: data.remedy_card || null,
        actionLink: data.action_link,
        actionText: data.action_text,
        time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
      };

      setMessages((prev) => [...prev, botMessage]);

      if (autoSpeak || options.fromVoice) {
        speakText(botMessage.spokenText, botId);
      }
    } catch (error) {
      const fallbackText = tr(
        "I am having trouble connecting to the healthcare engine. Please check your connection and try again.",
        "हेल्थकेयर इंजन से जुड़ने में समस्या हो रही है। कृपया अपना नेटवर्क जांचें और पुनः प्रयास करें।",
        "आरोग्य यंत्रणेशी संपर्क साधण्यात अडचण येत आहे. कृपया कनेक्शन तपासा आणि पुन्हा प्रयत्न करा."
      );
      setMessages((prev) => [
        ...prev,
        {
          id: Date.now() + 1,
          sender: 'bot',
          text: fallbackText,
          spokenText: fallbackText,
          time: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
        }
      ]);
    } finally {
      setIsLoading(false);
    }
  };
  handleSendRef.current = handleSend;

  const samplePrompts = [
    {
      label: tr('Home remedies for cough', 'खांसी के घरेलू उपाय', 'खोकल्यावर घरगुती उपाय'),
      badge: '🌿'
    },
    {
      label: tr('Remedies for fever', 'बुखार के घरेलू उपाय', 'तापावर घरगुती उपाय'),
      badge: '🌡️'
    },
    {
      label: tr('Acidity & gas relief', 'एसिडिटी और गैस के उपाय', 'अ‍ॅसिडिटीवर घरगुती उपाय'),
      badge: '🍵'
    },
    {
      label: tr('How to book an appointment?', 'अपॉइंटमेंट कैसे बुक करें?', 'अपॉइंटमेंट कशी बुक करावी?'),
      badge: '🩺'
    },
    {
      label: tr('Help me understand my lab report', 'ब्लड रिपोर्ट कैसे समझें', 'रक्त अहवाल समजून घ्या'),
      badge: '📋'
    },
    {
      label: tr('What is Ayushman Bharat PM-JAY?', 'आयुष्मान भारत योजना की जानकारी', 'आयुष्मान भारत योजना काय आहे?'),
      badge: '🏛️'
    }
  ];

  return (
    <div className="fixed bottom-6 right-6 z-50">
      {/* Floating Action Button */}
      {!isOpen && (
        <button
          onClick={() => setIsOpen(true)}
          className="flex items-center gap-2.5 bg-gradient-to-r from-sky-600 to-teal-600 hover:from-sky-700 hover:to-teal-700 text-white font-bold p-3.5 sm:px-5 sm:py-3.5 rounded-full shadow-2xl hover:shadow-sky-500/30 transform hover:-translate-y-1 transition-all duration-200 group"
          aria-label="Open Healthcare Voice Assistant"
        >
          <div className="relative">
            <Bot className="w-6 h-6 animate-pulse" />
            <span className="absolute -top-1 -right-1 w-2.5 h-2.5 bg-emerald-400 rounded-full border-2 border-white"></span>
          </div>
          <span className="hidden sm:inline font-semibold text-sm">
            {t('assistant_title')}
          </span>
        </button>
      )}

      {/* Chat Window Modal */}
      {isOpen && (
        <div className="w-[92vw] sm:w-[440px] h-[610px] max-h-[86vh] bg-white rounded-2xl shadow-2xl border border-slate-200 flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
          {/* Header */}
          <div className="bg-gradient-to-r from-sky-700 via-sky-600 to-teal-600 px-4 py-3 text-white flex items-center justify-between shadow-md">
            <div className="flex items-center gap-2.5 min-w-0">
              <div className="w-9 h-9 rounded-full bg-white/20 backdrop-blur-xs flex items-center justify-center shrink-0">
                <Bot className="w-5 h-5 text-white" />
              </div>
              <div className="min-w-0">
                <h3 className="font-bold text-sm tracking-wide truncate">
                  {t('assistant_title')}
                </h3>
                <span className="text-[11px] text-sky-100 flex items-center gap-1">
                  <span className="w-1.5 h-1.5 bg-emerald-400 rounded-full"></span>
                  <span>EN • हिन्दी • मराठी • 🎙️ Voice</span>
                </span>
              </div>
            </div>

            <div className="flex items-center gap-1.5 shrink-0">
              {isSpeaking && (
                <button
                  onClick={stopSpeaking}
                  className="flex items-center gap-1 bg-rose-500 hover:bg-rose-600 text-white text-[11px] font-bold px-2 py-1 rounded-lg transition-colors"
                  title={tr('Stop voice', 'आवाज़ रोकें', 'आवाज थांबवा')}
                >
                  <Square className="w-3 h-3 fill-current" />
                  <span>{tr('Stop', 'रोकें', 'थांबा')}</span>
                </button>
              )}

              <button
                onClick={() => {
                  const next = !autoSpeak;
                  setAutoSpeak(next);
                  if (!next) stopSpeaking();
                }}
                className={`flex items-center gap-1 px-2 py-1 rounded-lg text-[11px] font-semibold transition-colors ${
                  autoSpeak
                    ? 'bg-emerald-500/30 text-white border border-emerald-300/50'
                    : 'bg-white/10 text-white/75 hover:bg-white/20'
                }`}
                title={tr('Toggle automatic voice replies', 'ऑटो वॉइस जवाब चालू/बंद करें', 'स्वयंचलित आवाज उत्तर चालू/बंद करा')}
              >
                {autoSpeak ? <Volume2 className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
                <span className="hidden sm:inline">
                  {autoSpeak ? tr('Voice On', 'वॉइस चालू', 'आवाज सुरू') : tr('Muted', 'म्यूट', 'बंद')}
                </span>
              </button>

              <button
                onClick={() => {
                  stopSpeaking();
                  clearVoiceTimers();
                  try { recognitionRef.current?.stop(); } catch {}
                  try { wavRecorderRef.current?.cancel(); wavRecorderRef.current = null; } catch {}
                  setIsListening(false);
                  setIsRecordingWav(false);
                  setMicLevel(0);
                  setIsOpen(false);
                }}
                className="text-white/80 hover:text-white p-1 rounded-lg hover:bg-white/10 transition-colors"
                aria-label="Close assistant"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

          {/* Messages Area */}
          <div className="flex-1 overflow-y-auto p-4 space-y-3 bg-slate-50 text-xs">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`flex gap-2 ${msg.sender === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                {msg.sender === 'bot' && (
                  <div className="w-7 h-7 rounded-full bg-sky-100 text-sky-700 flex items-center justify-center shrink-0 mt-0.5 border border-sky-200">
                    <Bot className="w-4 h-4" />
                  </div>
                )}

                <div
                  className={`max-w-[85%] rounded-2xl p-3 leading-relaxed shadow-xs ${
                    msg.sender === 'user'
                      ? 'bg-sky-600 text-white rounded-br-none'
                      : msg.isEmergency
                      ? 'bg-red-50 text-red-900 border border-red-300 rounded-bl-none'
                      : 'bg-white text-slate-800 border border-slate-200 rounded-bl-none'
                  }`}
                >
                  {msg.remedyCard ? (
                    <div className="space-y-2.5 text-[12.5px]">
                      {/* Condition Title */}
                      <div className="flex items-center gap-1.5 font-bold text-emerald-800 text-[13.5px]">
                        <Leaf className="w-4 h-4 text-emerald-600 shrink-0" />
                        <span>{msg.remedyCard.title}</span>
                      </div>

                      {/* Remedies List */}
                      <div className="bg-emerald-50/70 border border-emerald-200 rounded-xl p-2.5">
                        <div className="font-bold text-emerald-800 text-[11px] uppercase tracking-wide mb-1">
                          {tr('Home Remedies', 'घरेलू उपाय', 'घरगुती उपाय')}
                        </div>
                        <ul className="space-y-1 text-slate-700 list-disc pl-4">
                          {msg.remedyCard.remedies.map((rem, i) => (
                            <li key={i}>{rem}</li>
                          ))}
                        </ul>
                      </div>

                      {/* Follow Duration Box */}
                      <div className="bg-amber-50 border border-amber-200 rounded-xl p-2.5 flex items-start gap-2">
                        <Clock className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                        <div>
                          <div className="font-bold text-amber-900 text-[11.5px]">
                            {tr(
                              `Follow for ${msg.remedyCard.duration_days}`,
                              `${msg.remedyCard.duration_days} तक करें`,
                              `${msg.remedyCard.duration_days} उपाय करा`
                            )}
                          </div>
                          <p className="text-amber-800 text-[12px] mt-0.5">
                            {msg.remedyCard.duration_guidance}
                          </p>
                        </div>
                      </div>

                      {/* Warning Signs -> Visit Doctor */}
                      <div className="bg-rose-50 border border-rose-200 rounded-xl p-2.5">
                        <div className="flex items-center gap-1.5 font-bold text-rose-800 text-[11.5px] mb-1">
                          <AlertTriangle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
                          <span>
                            {tr(
                              'If you notice these signs, visit a doctor:',
                              'ये लक्षण दिखें तो तुरंत डॉक्टर के पास जाएं:',
                              'ही लक्षणे दिसल्यास तात्काळ डॉक्टरांकडे जा:'
                            )}
                          </span>
                        </div>
                        <ul className="space-y-1 text-rose-900 list-disc pl-4 text-[12px]">
                          {msg.remedyCard.doctor_signs.map((sign, i) => (
                            <li key={i}>{sign}</li>
                          ))}
                        </ul>
                      </div>

                      {msg.remedyCard.safety_note && (
                        <p className="text-[11px] text-slate-500 italic">
                          ℹ️ {msg.remedyCard.safety_note}
                        </p>
                      )}
                    </div>
                  ) : (
                    <FormattedMessageText text={msg.text} />
                  )}

                  {/* Action / Doctor CTA Pill */}
                  {msg.actionLink && (
                    <div className="mt-2.5 pt-2 border-t border-slate-200/60">
                      <Link
                        to={msg.actionLink}
                        onClick={() => setIsOpen(false)}
                        className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                          msg.isEmergency
                            ? 'bg-red-600 hover:bg-red-700 text-white'
                            : msg.remedyCard
                            ? 'bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-200'
                            : 'bg-sky-50 hover:bg-sky-100 text-sky-700 border border-sky-200'
                        }`}
                      >
                        {msg.remedyCard && <Stethoscope className="w-3.5 h-3.5" />}
                        <span>{msg.actionText || tr('Proceed', 'आगे बढ़ें', 'पुढे जा')}</span>
                        <ArrowRight className="w-3.5 h-3.5" />
                      </Link>
                    </div>
                  )}

                  <div className="flex items-center justify-between mt-1.5 text-[10px] text-slate-400">
                    <span>{msg.time}</span>
                    {msg.sender === 'bot' && (
                      <button
                        onClick={() => {
                          if (isSpeaking && speakingMsgId === msg.id) {
                            stopSpeaking();
                          } else {
                            speakText(msg.spokenText || msg.text, msg.id);
                          }
                        }}
                        title={
                          isSpeaking && speakingMsgId === msg.id
                            ? tr('Stop audio', 'आवाज़ बंद करें', 'आवाज थांबवा')
                            : tr('Listen to response', 'जवाब सुनें', 'उत्तर ऐका')
                        }
                        className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded transition-colors ${
                          isSpeaking && speakingMsgId === msg.id
                            ? 'text-rose-600 bg-rose-50 font-semibold'
                            : 'hover:text-sky-600 text-slate-500'
                        }`}
                      >
                        {isSpeaking && speakingMsgId === msg.id ? (
                          <>
                            <Square className="w-2.5 h-2.5 fill-current" />
                            <span>{tr('Stop', 'रोकें', 'थांबा')}</span>
                          </>
                        ) : (
                          <>
                            <Volume2 className="w-3.5 h-3.5" />
                            <span>{tr('Listen', 'सुनें', 'ऐका')}</span>
                          </>
                        )}
                      </button>
                    )}
                  </div>
                </div>

                {msg.sender === 'user' && (
                  <div className="w-7 h-7 rounded-full bg-slate-300 text-slate-700 flex items-center justify-center shrink-0 mt-0.5">
                    <User className="w-4 h-4" />
                  </div>
                )}
              </div>
            ))}

            {isLoading && (
              <div className="flex items-center gap-2 text-slate-500 text-xs italic">
                <Bot className="w-4 h-4 animate-bounce text-sky-600" />
                <span>{tr('Checking remedies & health guidance...', 'घरेलू उपाय और स्वास्थ्य सलाह खोज रहे हैं...', 'घरगुती उपाय व आरोग्य मार्गदर्शन शोधत आहे...')}</span>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* Live Listening / WAV Recording / Voice Error Banner */}
          {(isListening || isRecordingWav || isTranscribing) && (
            <div className="px-3 py-1.5 bg-red-50 border-t border-red-200 flex items-center justify-between text-[11px] text-red-700">
              <div className="flex items-center gap-2 truncate">
                <span className="w-2 h-2 rounded-full bg-red-500 animate-ping shrink-0" />
                {isTranscribing ? (
                  <span className="font-semibold">
                    {tr('Converting voice to text...', 'आवाज को टेक्स्ट में बदल रहे हैं...', 'आवाज टेक्स्टमध्ये बदलत आहे...')}
                  </span>
                ) : isRecordingWav ? (
                  <div className="flex items-center gap-2 min-w-0">
                    <span className="font-semibold truncate">
                      {tr(
                        `Recording (${recordingSeconds}s • Mic ${micLevel}%)... Tap Send`,
                        `रिकॉर्डिंग (${recordingSeconds}s • माइक ${micLevel}%)... बोलकर भेजें`,
                        `रेकॉर्डिंग (${recordingSeconds}s • माइक ${micLevel}%)... बोलून पाठवा`
                      )}
                    </span>
                    <div className="w-12 h-2 bg-red-200 rounded-full overflow-hidden shrink-0">
                      <div
                        className="h-full bg-emerald-600 transition-all duration-100"
                        style={{ width: `${Math.max(4, micLevel)}%` }}
                      />
                    </div>
                  </div>
                ) : (
                  <>
                    <span className="font-semibold shrink-0">
                      {tr('Listening:', 'सुन रहा हूँ:', 'ऐकत आहे:')}
                    </span>
                    <span className="italic truncate">
                      {liveTranscript || tr('Speak now...', 'अब बोलें...', 'आता बोला...')}
                    </span>
                  </>
                )}
              </div>
              {!isTranscribing && (
                <button
                  type="button"
                  onClick={handleToggleVoice}
                  className="bg-red-600 text-white font-bold px-2 py-0.5 rounded ml-2 shrink-0 text-[10px]"
                >
                  {isRecordingWav
                    ? tr('Stop & Send', 'रोकें व भेजें', 'थांबवा व पाठवा')
                    : tr('Stop', 'रोकें', 'थांबवा')}
                </button>
              )}
            </div>
          )}

          {voiceError && (
            <div className="px-3 py-1.5 bg-amber-50 border-t border-amber-200 text-[11px] text-amber-800 flex items-center justify-between gap-2">
              <span className="leading-snug">{voiceError}</span>
              <div className="flex items-center gap-1.5 shrink-0">
                {offerDirectRecord && !isRecordingWav && !isTranscribing && (
                  <button
                    type="button"
                    onClick={startWavFallbackRecording}
                    className="bg-sky-600 hover:bg-sky-700 text-white font-bold px-2 py-0.5 rounded text-[10px]"
                  >
                    {tr('Record Mic', 'माइक रिकॉर्ड करें', 'माइक रेकॉर्ड करा')}
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setVoiceError('');
                    setOfferDirectRecord(false);
                  }}
                  className="ml-1 font-bold shrink-0"
                >
                  ✕
                </button>
              </div>
            </div>
          )}

          {/* Quick Prompts Carousel */}
          <div className="px-3 py-2 bg-slate-100 border-t border-slate-200 flex gap-1.5 overflow-x-auto no-scrollbar">
            {samplePrompts.map((p, idx) => (
              <button
                key={idx}
                onClick={() => handleSend(p.label)}
                className="shrink-0 inline-flex items-center gap-1 text-[11px] bg-white hover:bg-sky-50 text-slate-700 hover:text-sky-700 border border-slate-200 rounded-full px-2.5 py-1 font-medium transition-colors"
              >
                <span>{p.badge}</span>
                <span>{p.label}</span>
              </button>
            ))}
          </div>

          {/* Input Box */}
          <div className="p-3 bg-white border-t border-slate-200">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="flex items-center gap-2"
            >
              <button
                type="button"
                onClick={handleToggleVoice}
                disabled={isTranscribing}
                className={`p-2 rounded-xl transition-colors shrink-0 ${
                  (isListening || isRecordingWav)
                    ? 'bg-red-500 text-white animate-pulse shadow-sm'
                    : 'bg-sky-50 hover:bg-sky-100 text-sky-700 border border-sky-200'
                }`}
                title={tr('Speak your question (Voice Input)', 'बोलकर पूछें (वॉइस इनपुट)', 'बोलून विचारा (व्हॉइस इनपुट)')}
              >
                {(isListening || isRecordingWav) ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
              </button>

              <input
                type="text"
                value={inputText}
                onChange={(e) => setInputText(e.target.value)}
                placeholder={t('assistant_placeholder')}
                className="flex-1 bg-slate-100 border-none rounded-xl px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-sky-500 text-slate-800"
              />

              <button
                type="submit"
                disabled={!inputText.trim() || isLoading}
                className="p-2 bg-sky-600 hover:bg-sky-700 disabled:opacity-50 text-white rounded-xl shadow-xs transition-colors shrink-0"
              >
                <Send className="w-4 h-4" />
              </button>
            </form>
            <p className="text-[10px] text-center text-slate-400 mt-2">
              {t('assistant_disclaimer')}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
