import React, { useState, useEffect } from 'react';
import { useLocation, useParams, useNavigate, Link } from 'react-router-dom';
import {
  FileText, Activity, AlertTriangle, AlertCircle, CheckCircle2,
  Stethoscope, Volume2, VolumeX, Printer, ArrowRight, ArrowLeft,
  Calendar, Layers, ShieldAlert, Sparkles, ExternalLink, RefreshCw,
  Phone, MapPin, Eye, HeartPulse, User, Clock, Info, Droplet
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { apiFetch, extractApiError, formatNetworkError } from '../utils/api';
import { speakMultilingualText, stopSpeechPlayback } from '../utils/voiceSpeech';

export default function ReportAnalysis() {
  const location = useLocation();
  const { reportId } = useParams();
  const navigate = useNavigate();
  const { language, t, tr } = useLanguage();
  const { token } = useAuth();

  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [selectedBioCategory, setSelectedBioCategory] = useState('all');

  useEffect(() => {
    // 1. Try route state
    if (location.state && location.state.report) {
      setReport(location.state.report);
      setLoading(false);
      return;
    }

    // 2. Try reportId from backend if numeric
    if (reportId && reportId !== 'current' && reportId !== 'demo' && !isNaN(reportId)) {
      fetchReportById(reportId);
      return;
    }

    // 3. Try sessionStorage cached report
    const cached = sessionStorage.getItem('current_analyzed_report');
    if (cached) {
      try {
        const parsed = JSON.parse(cached);
        setReport(parsed);
        setLoading(false);
        return;
      } catch (e) {
        console.warn('Failed parsing cached report:', e);
      }
    }

    // 4. Default fallback: load pneumonia demo scenario
    loadDefaultDemo();
  }, [reportId]);

  const fetchReportById = async (id) => {
    setLoading(true);
    try {
      const headers = {};
      if (token) headers['Authorization'] = `Bearer ${token}`;
      const res = await apiFetch(`/api/reports/${id}`, {
        headers,
        timeoutMs: 30000,
        actionLabel: 'loading report analysis'
      });
      if (!res.ok) {
        throw new Error(await extractApiError(res, 'Report not found'));
      }
      const data = await res.json();
      setReport(data.report);
    } catch (err) {
      console.warn('Error fetching report, fallback to demo:', err);
      loadDefaultDemo();
    } finally {
      setLoading(false);
    }
  };

  const loadDefaultDemo = async () => {
    setLoading(true);
    try {
      const res = await apiFetch('/api/reports/analyze-scenario/xray_pneumonia', {
        method: 'POST',
        timeoutMs: 35000,
        actionLabel: 'loading sample report analysis'
      });
      if (!res.ok) {
        throw new Error(await extractApiError(res, 'Failed to load report analysis.'));
      }
      const data = await res.json();
      setReport(data.report);
    } catch (err) {
      setErrorMsg(formatNetworkError(err, 'loading report analysis'));
    } finally {
      setLoading(false);
    }
  };

  // Text-to-Speech audio reader
  const toggleTTS = () => {
    if (!('speechSynthesis' in window)) {
      alert('Speech synthesis not supported in this browser.');
      return;
    }

    if (isSpeaking) {
      stopSpeechPlayback();
      setIsSpeaking(false);
      return;
    }

    if (!report) return;

    let textToSpeak = '';
    const multSummary = report.multilingual_summary || report.analysis_json?.multilingual_summary;
    if (multSummary) {
      textToSpeak = multSummary[language] || multSummary.en;
    } else {
      textToSpeak = report.summary || 'Medical analysis report ready.';
    }

    speakMultilingualText(textToSpeak, language, {
      onStart: () => setIsSpeaking(true),
      onEnd: () => setIsSpeaking(false),
      onError: () => setIsSpeaking(false),
    });
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="bg-white rounded-3xl p-8 border border-slate-200 shadow-md text-center max-w-sm w-full space-y-4">
          <RefreshCw className="w-10 h-10 text-sky-600 animate-spin mx-auto" />
          <h3 className="font-bold text-slate-800">{tr('Generating Clinical Analysis...', 'क्लिनिकल विश्लेषण तैयार हो रहा है...', 'वैद्यकीय विश्लेषण तयार होत आहे...')}</h3>
          <p className="text-xs text-slate-500">{tr('Evaluating observations, organ impact, and severity grading.', 'निष्कर्ष, प्रभावित अंग और गंभीरता का आकलन किया जा रहा है।', 'निरीक्षणे, प्रभावित अवयव व तीव्रतेचे मूल्यांकन सुरू आहे.')}</p>
        </div>
      </div>
    );
  }

  if (!report) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <div className="bg-white rounded-3xl p-8 border border-slate-200 shadow-md text-center max-w-md w-full space-y-4">
          <AlertCircle className="w-12 h-12 text-amber-500 mx-auto" />
          <h2 className="text-lg font-bold text-slate-800">{tr('No Report Selected', 'कोई रिपोर्ट चयनित नहीं है', 'कोणताही अहवाल निवडलेला नाही')}</h2>
          <p className="text-xs text-slate-500">{errorMsg || tr('Please upload a medical report or choose from the demo scenarios.', 'कृपया मेडिकल रिपोर्ट अपलोड करें या डेमो केस चुनें।', 'कृपया वैद्यकीय अहवाल अपलोड करा किंवा नमुना निवडा.')}</p>
          <Link
            to="/upload"
            className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-sky-600 text-white font-bold text-xs"
          >
            <span>{tr('Go to Upload Report', 'रिपोर्ट अपलोड पर जाएं', 'अहवाल अपलोडकडे जा')}</span>
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </div>
    );
  }

  // Extract structured fields safely
  let analysisData = {};
  try {
    if (report && typeof report.analysis === 'string') {
      analysisData = JSON.parse(report.analysis);
    } else if (report && report.analysis && typeof report.analysis === 'object') {
      analysisData = report.analysis;
    } else if (report && report.analysis_json) {
      analysisData = typeof report.analysis_json === 'string' ? JSON.parse(report.analysis_json) : report.analysis_json;
    }
  } catch (err) {
    console.warn('Failed to parse analysis data:', err);
    analysisData = {};
  }
  if (!analysisData || typeof analysisData !== 'object') {
    analysisData = {};
  }
  const severity = report.severity || analysisData.severity || 'Moderate';
  const affectedOrgan = report.affected_organ || analysisData.affected_organ || analysisData.recommended_organ_3d || 'lungs';
  const conditionName = report.condition_name || analysisData.condition_name || report.title || 'Clinical Observation';
  const specialist = report.specialist_recommended || analysisData.specialist_recommended || 'General Physician';
  const specialistQual = analysisData.specialist_qualification || report.specialist_qualification || '';
  const specialistReason = analysisData.specialist_reason || report.specialist_reason || '';
  const urgency = report.urgency || analysisData.urgency || analysisData.recommendation || '';
  const modality = report.modality || report.report_type || analysisData.modality_display || 'Medical Report';
  const primaryFinding = report.primary_finding || analysisData.primary_finding || report.summary || '';
  const rawObs = analysisData.pathological_details || report.pathological_details || analysisData.key_observations || [];
  const observationsList = Array.isArray(rawObs) ? rawObs : [];

  const isCritical = severity.toLowerCase() === 'critical';
  const isSevere = severity.toLowerCase() === 'severe';
  const isModerate = severity.toLowerCase() === 'moderate';
  const isMild = severity.toLowerCase() === 'mild';

  // Severity styles
  const severityBadgeClass = isCritical
    ? 'bg-rose-100 text-rose-800 border-rose-300'
    : isSevere
    ? 'bg-orange-100 text-orange-800 border-orange-300'
    : isModerate
    ? 'bg-amber-100 text-amber-800 border-amber-300'
    : isMild
    ? 'bg-blue-100 text-blue-800 border-blue-300'
    : 'bg-emerald-100 text-emerald-800 border-emerald-300';

  const multSummary = report.multilingual_summary || analysisData.simple_explanation || analysisData.multilingual_summary || {};
  const currentSummary = multSummary[language] || multSummary.en || report.summary || primaryFinding || 'Analysis complete.';

  // Biomarkers (if blood test)
  const parameters = analysisData.parameters || report.parameters || [];
  const hasBiomarkers = Array.isArray(parameters) && parameters.length > 0;

  // Filter biomarkers
  const filteredParameters = hasBiomarkers ? parameters.filter(param => {
    if (selectedBioCategory === 'all') return true;
    return param.category === selectedBioCategory;
  }) : [];

  const uniqueCategories = ['all', ...new Set(parameters.map(p => p.category).filter(Boolean))];

  return (
    <div className="min-h-screen bg-slate-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-5xl mx-auto space-y-6">
        {/* Navigation & Actions Top Bar */}
        <div className="flex flex-wrap items-center justify-between gap-4">
          <Link
            to="/upload"
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-slate-700 text-xs font-bold hover:bg-slate-50 transition-all shadow-2xs"
          >
            <ArrowLeft className="w-4 h-4 text-slate-500" />
            <span>{tr('Upload Another Report', 'नई रिपोर्ट अपलोड करें', 'नवीन अहवाल अपलोड करा')}</span>
          </Link>

          <div className="flex items-center gap-2">
            <button
              onClick={toggleTTS}
              className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-xs font-bold transition-all border ${
                isSpeaking
                  ? 'bg-rose-50 text-rose-700 border-rose-200 animate-pulse'
                  : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
              } shadow-2xs`}
            >
              {isSpeaking ? <VolumeX className="w-4 h-4 text-rose-600" /> : <Volume2 className="w-4 h-4 text-sky-600" />}
              <span>{isSpeaking ? tr('Stop Audio', 'ऑडियो रोकें', 'आवाज थांबवा') : tr('Listen Explanation', 'ऑडियो में सुनें', 'आवाजात ऐका')}</span>
            </button>

            <button
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white border border-slate-200 text-slate-700 text-xs font-bold hover:bg-slate-50 transition-all shadow-2xs"
            >
              <Printer className="w-4 h-4 text-slate-500" />
              <span>{tr('Print Summary', 'सारांश प्रिंट करें', 'सारांश प्रिंट करा')}</span>
            </button>
          </div>
        </div>

        {/* Severity Banner */}
        <div
          className={`rounded-3xl p-6 border transition-all shadow-sm ${
            isCritical
              ? 'bg-rose-50/90 border-rose-200 text-rose-950'
              : isSevere
              ? 'bg-orange-50/90 border-orange-200 text-orange-950'
              : isModerate
              ? 'bg-amber-50/90 border-amber-200 text-amber-950'
              : isMild
              ? 'bg-blue-50/90 border-blue-200 text-blue-950'
              : 'bg-emerald-50/90 border-emerald-200 text-emerald-950'
          }`}
        >
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="flex items-start gap-3.5">
              <div
                className={`w-12 h-12 rounded-2xl flex items-center justify-center shrink-0 shadow-inner ${
                  isCritical
                    ? 'bg-rose-600 text-white animate-bounce'
                    : isSevere
                    ? 'bg-orange-600 text-white'
                    : isModerate
                    ? 'bg-amber-500 text-white'
                    : 'bg-sky-600 text-white'
                }`}
              >
                {isCritical || isSevere ? (
                  <ShieldAlert className="w-6 h-6" />
                ) : (
                  <Activity className="w-6 h-6" />
                )}
              </div>

              <div>
                <div className="flex flex-wrap items-center gap-2 mb-1">
                  <span className={`text-[11px] font-black uppercase tracking-wider px-2.5 py-0.5 rounded-full border ${severityBadgeClass}`}>
                    {tr('Severity:', 'गंभीरता:', 'तीव्रता:')} {severity}
                  </span>
                  <span className="text-xs font-bold text-slate-600">
                    {tr('Modality:', 'जांच प्रकार:', 'तपासणी प्रकार:')} {modality}
                  </span>
                </div>
                <h1 className="text-xl sm:text-2xl font-black tracking-tight">
                  {conditionName}
                </h1>
                <p className="text-xs sm:text-sm mt-0.5 opacity-90">
                  {isCritical
                    ? tr('🚨 Immediate Emergency Medical Attention Required! Do not delay.', '🚨 तुरंत आपातकालीन चिकित्सा की आवश्यकता है! देर न करें।', '🚨 तात्काळ आणीबाणी उपचारांची गरज आहे! उशीर करू नका.')
                    : isSevere
                    ? tr('⚠️ Significant clinical abnormality detected. Prompt specialist consultation recommended.', '⚠️ गंभीर समस्या पाई गई है। शीघ्र विशेषज्ञ डॉक्टर से सलाह लें।', '⚠️ गंभीर तफावत आढळली आहे. त्वरित तज्ज्ञ डॉक्टरांचा सल्ला घ्या.')
                    : isModerate
                    ? tr('ℹ️ Moderate pathological findings detected requiring clinical correlation and management.', 'ℹ️ मध्यम विचलन पाया गया है; डॉक्टर से परामर्श लें।', 'ℹ️ मध्यम तफावत आढळली असून डॉक्टरांच्या सल्ल्याची गरज आहे.')
                    : tr('Standard physiological evaluation completed.', 'सामान्य शारीरिक मूल्यांकन पूर्ण हुआ।', 'सामान्य वैद्यकीय तपासणी पूर्ण झाली.')}
                </p>
              </div>
            </div>

            {/* Emergency 108 Hotline Button if Critical */}
            {isCritical && (
              <div className="shrink-0 flex items-center gap-2">
                <a
                  href="tel:108"
                  className="px-5 py-3 rounded-2xl bg-rose-600 hover:bg-rose-700 text-white font-black text-sm flex items-center gap-2 shadow-lg shadow-rose-600/40 transition-transform hover:scale-105"
                >
                  <Phone className="w-4 h-4" />
                  <span>{tr('Call Ambulance (108)', 'एम्बुलेंस कॉल (108)', 'रुग्णवाहिका (१०८)')}</span>
                </a>
              </div>
            )}
          </div>
        </div>

        {/* 4-Core Connection Action Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Card 1: 3D Human Anatomy */}
          <Link
            to={`/anatomy?organ=${encodeURIComponent(affectedOrgan)}&condition=${encodeURIComponent(conditionName)}&severity=${encodeURIComponent(severity)}`}
            className="bg-white rounded-3xl p-5 border border-slate-200 hover:border-sky-400 hover:shadow-md transition-all group flex flex-col justify-between"
          >
            <div>
              <div className="w-10 h-10 rounded-2xl bg-sky-50 text-sky-600 flex items-center justify-center mb-3 group-hover:scale-110 transition-transform">
                <Activity className="w-5 h-5" />
              </div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-sky-600">
                {tr('Interactive 3D', 'इंटरएक्टिव 3D', 'इंटरअॅक्टिव्ह 3D')}
              </span>
              <h3 className="text-sm sm:text-base font-bold text-slate-900 group-hover:text-sky-700 transition-colors mt-0.5">
                {tr(`Inspect (${affectedOrgan.toUpperCase()}) in 3D`, `3D में जांचें (${affectedOrgan.toUpperCase()})`, `3D मध्ये पहा (${affectedOrgan.toUpperCase()})`)}
              </h3>
              <p className="text-xs text-slate-500 mt-1 line-clamp-2">
                {tr('Rotate 360°, inspect skeletal/muscular layers, and see pathology localization.', '360° घुमाकर हड्डी, मांसपेशियां और प्रभावित अंग देखें।', '३६०° फिरवून हाडे, स्नायू आणि प्रभावित भाग पहा.')}
              </p>
            </div>
            <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs font-bold text-sky-600">
              <span>{tr('Open 3D Anatomy', '3D शरीर रचना खोलें', '3D शरीर रचना उघडा')}</span>
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </div>
          </Link>

          {/* Card 2: Find Recommended Doctor */}
          <Link
            to={`/doctors?specialization=${encodeURIComponent(specialist)}&affected_organ=${encodeURIComponent(affectedOrgan)}&severity=${encodeURIComponent(severity)}`}
            className="bg-white rounded-3xl p-5 border border-slate-200 hover:border-teal-400 hover:shadow-md transition-all group flex flex-col justify-between"
          >
            <div>
              <div className="w-10 h-10 rounded-2xl bg-teal-50 text-teal-600 flex items-center justify-center mb-3 group-hover:scale-110 transition-transform">
                <Stethoscope className="w-5 h-5" />
              </div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-teal-600">
                {tr('Tasgaon / Budhgaon / Sangli', 'तासगांव / बुधगांव / सांगली', 'तासगाव / बुधगाव / सांगली')}
              </span>
              <h3 className="text-sm sm:text-base font-bold text-slate-900 group-hover:text-teal-700 transition-colors mt-0.5">
                {tr('Consult', 'सलाह लें:', 'सल्ला घ्या:')} {specialist}
              </h3>
              <p className="text-xs text-slate-500 mt-1 line-clamp-2">
                {tr('Browse verified specialists in Sangli District with Google Maps routes & instant booking.', 'सांगली जिले के सत्यापित विशेषज्ञ, गूगल मैप्स रास्ता व तुरंत बुकिंग।', 'सांगली जिल्ह्यातील प्रमाणित डॉक्टर, नकाशा व तात्काळ बुकिंग.')}
              </p>
            </div>
            <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs font-bold text-teal-600">
              <span>{tr('View Doctors', 'डॉक्टर देखें', 'डॉक्टर पहा')}</span>
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </div>
          </Link>

          {/* Card 3: Blood Stock & Donors */}
          <Link
            to={`/blood-finder?condition=${encodeURIComponent(conditionName)}`}
            className="bg-white rounded-3xl p-5 border border-slate-200 hover:border-rose-400 hover:shadow-md transition-all group flex flex-col justify-between"
          >
            <div>
              <div className="w-10 h-10 rounded-2xl bg-rose-50 text-rose-600 flex items-center justify-center mb-3 group-hover:scale-110 transition-transform">
                <Droplet className="w-5 h-5" />
              </div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-rose-600">
                {tr('Blood Stock & Donors', 'ब्लड स्टॉक व रक्तदाता', 'रक्तसाठा व रक्तदाते')}
              </span>
              <h3 className="text-sm sm:text-base font-bold text-slate-900 group-hover:text-rose-700 transition-colors mt-0.5">
                {tr('Blood Stock Finder', 'ब्लड स्टॉक फाइंडर', 'रक्तसाठा शोध')}
              </h3>
              <p className="text-xs text-slate-500 mt-1 line-clamp-2">
                {tr('Check live blood banks in Tasgaon, Budhgaon, Sangli and evaluate parent ABO compatibility.', 'तासगांव, बुधगांव, सांगली में लाइव ब्लड स्टॉक और माता-पिता रक्त मिलान जांचें।', 'तासगाव, बुधगाव, सांगलीतील थेट रक्तपेढ्या व पालक सुसंगतता तपासा.')}
              </p>
            </div>
            <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs font-bold text-rose-600">
              <span>{tr('Find Blood Units', 'ब्लड यूनिट खोजें', 'रक्त युनिट्स शोधा')}</span>
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </div>
          </Link>

          {/* Card 4: Disease Information */}
          <Link
            to={`/disease-info?condition=${encodeURIComponent(conditionName)}&organ=${encodeURIComponent(affectedOrgan)}`}
            className="bg-white rounded-3xl p-5 border border-slate-200 hover:border-purple-400 hover:shadow-md transition-all group flex flex-col justify-between"
          >
            <div>
              <div className="w-10 h-10 rounded-2xl bg-purple-50 text-purple-600 flex items-center justify-center mb-3 group-hover:scale-110 transition-transform">
                <FileText className="w-5 h-5" />
              </div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-purple-600">
                {tr('Medical Encyclopedia', 'चिकित्सा ज्ञानकोश', 'वैद्यकीय माहितीकोश')}
              </span>
              <h3 className="text-sm sm:text-base font-bold text-slate-900 group-hover:text-purple-700 transition-colors mt-0.5">
                {tr('Understand Condition', 'रोग को समझें', 'आजार समजून घ्या')}
              </h3>
              <p className="text-xs text-slate-500 mt-1 line-clamp-2">
                {tr('Learn symptoms, causes, lifestyle factors, and questions to ask your clinician.', 'लक्षण, कारण, जीवनशैली व डॉक्टर से पूछने वाले प्रश्न जानें।', 'लक्षणे, कारणे, जीवनशैली व डॉक्टरांना विचारण्याचे प्रश्न पहा.')}
              </p>
            </div>
            <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs font-bold text-purple-600">
              <span>{tr('Read Guide', 'गाइड पढ़ें', 'माहिती वाचा')}</span>
              <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
            </div>
          </Link>
        </div>

        {/* Detailed Findings & Multilingual Explanation */}
        <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-lg sm:text-xl font-bold text-slate-900 flex items-center gap-2">
                <Sparkles className="w-5 h-5 text-sky-600" />
                <span>{tr('Patient-Friendly Findings & Explanation', 'सरल भाषा में रिपोर्ट निष्कर्ष व व्याख्या', 'सोप्या भाषेत अहवाल निष्कर्ष व स्पष्टीकरण')}</span>
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {tr('Written in clear, simple language without unnecessary medical jargon.', 'जटिल चिकित्सा शब्दों के बिना साफ़ व सरल शब्दों में विवरण।', 'कठीण वैद्यकीय शब्दांशिवाय साध्या सोप्या भाषेत माहिती.')}
              </p>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">
                {tr('Language:', 'भाषा:', 'भाषा:')}
              </span>
              <span className="text-xs font-black px-2.5 py-1 rounded-lg bg-sky-50 text-sky-700 uppercase">
                {language === 'mr' ? 'मराठी' : language === 'hi' ? 'हिन्दी' : 'English'}
              </span>
            </div>
          </div>

          <div className="p-5 rounded-2xl bg-slate-50 border border-slate-200 text-sm sm:text-base text-slate-800 leading-relaxed">
            {currentSummary}
          </div>

          {/* Multilingual Pills if available */}
          {multSummary.hi && language !== 'hi' && (
            <div className="p-4 rounded-xl bg-slate-50/60 border border-slate-100 text-xs text-slate-600 space-y-1">
              <span className="font-bold text-slate-700">हिन्दी अनुवाद: </span>
              <span>{multSummary.hi}</span>
            </div>
          )}
          {multSummary.mr && language !== 'mr' && (
            <div className="p-4 rounded-xl bg-slate-50/60 border border-slate-100 text-xs text-slate-600 space-y-1">
              <span className="font-bold text-slate-700">मराठी सारांश: </span>
              <span>{multSummary.mr}</span>
            </div>
          )}
        </div>

        {/* Clinical Observations / Imaging Key Findings */}
        {(primaryFinding || observationsList.length > 0 || urgency) && (
          <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm space-y-4">
            <h3 className="text-base sm:text-lg font-bold text-slate-900 flex items-center gap-2">
              <Layers className="w-5 h-5 text-teal-600" />
              <span>{tr('Diagnostic Observations & Clinical Impression', 'जांच निष्कर्ष व क्लिनिकल सारांश', 'तपासणी निरीक्षणे व वैद्यकीय निष्कर्ष')}</span>
            </h3>

            {primaryFinding && (
              <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 text-slate-800 text-xs sm:text-sm">
                <span className="font-bold text-slate-900 block mb-1">{tr('Primary Finding:', 'मुख्य निष्कर्ष:', 'मुख्य निष्कर्ष:')}</span>
                <span>{primaryFinding}</span>
              </div>
            )}

            {observationsList.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                {observationsList.map((obs, idx) => {
                  if (typeof obs === 'object' && obs !== null) {
                    const statusColor =
                      obs.status === 'Abnormal' || obs.status === 'Critical'
                        ? 'bg-rose-100 text-rose-800'
                        : obs.status === 'Mild'
                        ? 'bg-amber-100 text-amber-800'
                        : 'bg-emerald-100 text-emerald-800';

                    return (
                      <div key={idx} className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 flex flex-col justify-between gap-1.5">
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-slate-900 text-xs sm:text-sm">{obs.region || 'Anatomical Structure'}</span>
                          {obs.status && (
                            <span className={`text-[10px] font-extrabold uppercase px-2 py-0.5 rounded-full ${statusColor}`}>
                              {obs.status}
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-600 leading-relaxed">{obs.finding || JSON.stringify(obs)}</p>
                      </div>
                    );
                  }

                  return (
                    <div key={idx} className="p-3.5 rounded-2xl bg-slate-50 border border-slate-200 flex items-start gap-2.5">
                      <CheckCircle2 className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                      <span className="text-xs sm:text-sm text-slate-700">{obs}</span>
                    </div>
                  );
                })}
              </div>
            )}

            {specialistReason && (
              <div className="p-4 rounded-2xl bg-teal-50 border border-teal-200 text-xs sm:text-sm text-teal-950 flex items-start gap-2.5">
                <Stethoscope className="w-4 h-4 text-teal-700 shrink-0 mt-0.5" />
                <div>
                  <span className="font-bold">{tr('Specialist Evaluation Rationale', 'विशेषज्ञ सलाह का कारण', 'तज्ज्ञ डॉक्टरांच्या सल्ल्याचे कारण')} ({specialistQual}): </span>
                  <span>{specialistReason}</span>
                </div>
              </div>
            )}

            {urgency && (
              <div className="p-4 rounded-2xl bg-sky-50 border border-sky-200 text-xs sm:text-sm text-sky-900 flex items-start gap-2.5">
                <Info className="w-4 h-4 text-sky-700 shrink-0 mt-0.5" />
                <div>
                  <span className="font-bold">{tr('Next Recommended Clinical Protocol:', 'अगला अनुशंसित कदम:', 'पुढील शिफारस केलेली पावले:')} </span>
                  <span>{urgency}</span>
                </div>
              </div>
            )}
          </div>
        )}

        {/* Biomarkers Table (If Blood Test / Pathology) */}
        {hasBiomarkers && (
          <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm space-y-6">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-100 pb-4">
              <div>
                <h3 className="text-base sm:text-lg font-bold text-slate-900 flex items-center gap-2">
                  <Activity className="w-5 h-5 text-sky-600" />
                  <span>{tr('Biomarker Analysis & Reference Ranges', 'बायोमार्कर विश्लेषण व सामान्य सीमा', 'बायोमार्कर विश्लेषण व सामान्य मर्यादा')} ({parameters.length})</span>
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  {tr('Extracted with optical character recognition and calibrated against standard Indian ICMR reference ranges.', 'भारतीय ICMR मानक सीमाओं के अनुसार जांच मूल्य मूल्यांकन।', 'भारतीय ICMR मानक मर्यादेनुसार तपासणी मूल्यांकन.')}
                </p>
              </div>

              {/* Category Filter Pills */}
              <div className="flex flex-wrap items-center gap-1.5">
                {uniqueCategories.map(cat => (
                  <button
                    key={cat}
                    onClick={() => setSelectedBioCategory(cat)}
                    className={`px-3 py-1 rounded-xl text-xs font-bold transition-all ${
                      selectedBioCategory === cat
                        ? 'bg-sky-600 text-white shadow-xs'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {cat.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs sm:text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500 font-bold uppercase text-[11px]">
                    <th className="py-3 px-3">{tr('Biomarker', 'बायोमार्कर', 'तपासणी घटक')}</th>
                    <th className="py-3 px-3">{tr('Measured Value', 'प्राप्त मान', 'तपासणी मूल्य')}</th>
                    <th className="py-3 px-3">{tr('Reference Range', 'सामान्य सीमा', 'सामान्य मर्यादा')}</th>
                    <th className="py-3 px-3">{tr('Clinical Status', 'चिकित्सा स्थिति', 'स्थिती')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-medium">
                  {filteredParameters.map((param, i) => {
                    const statusLower = String(param.status || '').toLowerCase();
                    const isHigh = statusLower === 'high' || statusLower === 'critical high';
                    const isLow = statusLower === 'low' || statusLower === 'critical low';
                    const isAbnormal = statusLower === 'abnormal';
                    const isNormal = statusLower === 'normal';
                    const isVerification = Boolean(param.needs_verification) || statusLower.includes('verification');
                    const displayVal = param.value !== null && param.value !== undefined && param.value !== ''
                      ? param.value
                      : (param.raw_value || 'Unreadable');

                    return (
                      <tr key={i} className="hover:bg-slate-50/70 transition-colors">
                        <td className="py-3 px-3">
                          <span className="font-bold text-slate-900 block">{param.name}</span>
                          {param.category && (
                            <span className="text-[10px] text-slate-400 capitalize">{param.category}</span>
                          )}
                          {param.verification_reason && (
                            <span className="block text-[11px] text-amber-700 font-normal mt-0.5">{param.verification_reason}</span>
                          )}
                        </td>
                        <td className="py-3 px-3 font-mono font-bold text-slate-800">
                          {displayVal} {param.unit}
                        </td>
                        <td className="py-3 px-3 text-slate-500 text-xs">
                          {param.reference_range ? `${param.reference_range}${param.unit ? ` ${param.unit}` : ''}` : tr('Not Provided', 'उपलब्ध नहीं', 'दिलेले नाही')}
                        </td>
                        <td className="py-3 px-3">
                          <span
                            className={`inline-block px-2.5 py-0.5 rounded-full text-xs font-bold ${
                              isVerification
                                ? 'bg-slate-200 text-slate-800'
                                : isHigh || isAbnormal
                                ? 'bg-rose-100 text-rose-800'
                                : isLow
                                ? 'bg-amber-100 text-amber-800'
                                : 'bg-emerald-100 text-emerald-800'
                            }`}
                          >
                            {param.status}
                          </span>
                          {param.report_label && (
                            <span className="block text-[10px] text-slate-500 mt-0.5">
                              {tr('Printed:', 'रिपोर्ट पर दर्ज:', 'मूळ लेबल:')} {param.report_label}
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Footer Medical Disclaimer */}
        <div className="p-4 rounded-2xl bg-slate-100 border border-slate-200 text-center text-xs text-slate-500">
          {tr(
            'This report analysis is generated using machine vision and clinical natural language algorithms. It is designed for healthcare navigation, education, and patient empowerment. Never alter or discontinue prescribed medication without consulting your certified medical practitioner.',
            'यह रिपोर्ट विश्लेषण शिक्षा और स्वास्थ्य मार्गदर्शन के लिए तैयार किया गया है। प्रमाणित डॉक्टर से सलाह लिए बिना कोई भी निर्धारित दवा बंद न करें।',
            'हे अहवाल विश्लेषण केवळ आरोग्य मार्गदर्शन व माहितीसाठी आहे. डॉक्टरांच्या सल्ल्याशिवाय कोणतीही औषधे बदलू किंवा बंद करू नका.'
          )}
        </div>
      </div>
    </div>
  );
}
