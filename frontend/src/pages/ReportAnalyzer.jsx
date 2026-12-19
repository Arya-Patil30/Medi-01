import React, { useState, useEffect } from 'react';
import { useLocation, useParams, Link, useNavigate } from 'react-router-dom';
import {
  Upload, FileText, CheckCircle2, AlertTriangle, AlertCircle,
  FileCheck, ShieldAlert, Sparkles, RefreshCw, Info, ArrowUpRight,
  ArrowDownRight, Eye, Volume2, VolumeX, Printer, Download, Sliders,
  Stethoscope, HeartPulse, Clipboard, ChevronRight, Activity, X,
  MapPin, Star, Calendar, Clock, Phone, Award, Navigation, Plus
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { translateTerm, localizeReport, localizeDoctor, localizeName } from '../utils/localizeContent';
import { apiUrl, apiFetch, warmUpBackend, extractApiError, formatNetworkError } from '../utils/api';
import { prepareReportFileForUpload } from '../utils/reportUpload';
import { speakMultilingualText, stopSpeechPlayback } from '../utils/voiceSpeech';
import { uploadFileToStorage, db } from '../firebase';
import { collection, addDoc, serverTimestamp } from 'firebase/firestore';
import MedicalRecord3DVisualizer, { getRecommendedProcedure } from '../components/MedicalRecord3DVisualizer';
import Anatomy3DCanvas from '../components/Anatomy3DCanvas';

const EMPTY_MANUAL_FORM = {
  hemoglobin: '',
  glucose_fasting: '',
  glucose_pp: '',
  cholesterol: '',
  triglycerides: '',
  ldl: '',
  hdl: '',
  creatinine: '',
  blood_urea: '',
  sgpt: '',
  sgot: '',
  calcium: '',
  alkaline_phosphatase: '',
  vitamin_d: '',
  tsh: '',
  platelets: '',
  wbc: ''
};

export default function ReportAnalyzer() {
  const [activeTab, setActiveTab] = useState('upload'); // 'upload', 'manual', 'paste'
  const [selectedFile, setSelectedFile] = useState(null);
  const [reportTitle, setReportTitle] = useState('');
  const [uploadModality, setUploadModality] = useState('');
  const [uploadBonePart, setUploadBonePart] = useState('');
  const [pasteModality, setPasteModality] = useState('');
  const [pasteBonePart, setPasteBonePart] = useState('');
  const [pastedText, setPastedText] = useState('');
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [uploadStatusText, setUploadStatusText] = useState('');
  const [firebaseUploadInfo, setFirebaseUploadInfo] = useState(null);
  const [firestoreDocInfo, setFirestoreDocInfo] = useState(null);
  const [firebaseNotice, setFirebaseNotice] = useState('');
  const [analysisResult, setAnalysisResult] = useState(null);
  const [show3DVisualizer, setShow3DVisualizer] = useState(true);
  const [visualizerType, setVisualizerType] = useState('organs'); // 'organs' or 'procedure'
  const [highlightedOrgan, setHighlightedOrgan] = useState('general');
  const [selectedCategory, setSelectedCategory] = useState('all');
  const [selectedStatusFilter, setSelectedStatusFilter] = useState('all');
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  // Structured manual entry fields for realistic, natural patient reporting
  const [manualForm, setManualForm] = useState(EMPTY_MANUAL_FORM);
  const [customParams, setCustomParams] = useState([]);

  const [imagePreviewUrl, setImagePreviewUrl] = useState(null);
  const [showQuickEntryWithFile, setShowQuickEntryWithFile] = useState(false);

  // Severity-based doctor suggestion & inline booking state
  const [suggestedDoctors, setSuggestedDoctors] = useState([]);
  const [severityTriage, setSeverityTriage] = useState(null);
  const [emergencyNotice, setEmergencyNotice] = useState(null);
  const [doctorLocationFilter, setDoctorLocationFilter] = useState('');
  const [loadingDoctors, setLoadingDoctors] = useState(false);
  const [bookingDoctor, setBookingDoctor] = useState(null);
  const [bookingDate, setBookingDate] = useState(() => {
    const tomorrow = new Date();
    tomorrow.setDate(tomorrow.getDate() + 1);
    return tomorrow.toISOString().split('T')[0];
  });
  const [selectedSlot, setSelectedSlot] = useState('');
  const [bookingSymptoms, setBookingSymptoms] = useState('');
  const [bookingSuccess, setBookingSuccess] = useState(null);
  const [bookingError, setBookingError] = useState('');
  const [isSubmittingBooking, setIsSubmittingBooking] = useState(false);

  const { language, setLanguage, t, tr } = useLanguage();
  const { token, isAuthenticated } = useAuth();
  const navigate = useNavigate();

  // Strip '#' symbols and raw markdown tags for clean plain text display
  const stripMarkdownMarkers = (txt) => {
    if (typeof txt !== 'string') return txt || '';
    return txt.replace(/#/g, '').replace(/\*\*(.*?)\*\*/g, '$1').trim();
  };

  const handleFileChange = (e) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      setSelectedFile(file);
      setErrorMsg('');
      // Clear previous report state completely so prior uploads never contaminate new analyses
      setAnalysisResult(null);
      setSuggestedDoctors([]);
      setSeverityTriage(null);
      setEmergencyNotice(null);
      setHighlightedOrgan('general');
      setUploadModality('');
      setUploadBonePart('');
      try { sessionStorage.removeItem('current_analyzed_report'); } catch {}
      setManualForm(EMPTY_MANUAL_FORM);
      setCustomParams([]);
      setReportTitle((file.name || 'Medical Report').replace(/\.[^/.]+$/, ''));
      if (file.type && file.type.startsWith('image/')) {
        const previewUrl = URL.createObjectURL(file);
        setImagePreviewUrl((prev) => {
          if (prev) {
            try { URL.revokeObjectURL(prev); } catch {}
          }
          return previewUrl;
        });
        setShowQuickEntryWithFile(false);
      } else {
        setImagePreviewUrl((prev) => {
          if (prev) {
            try { URL.revokeObjectURL(prev); } catch {}
          }
          return null;
        });
        setShowQuickEntryWithFile(false);
      }
    }
  };

  // Pre-warm backend on page mount so mobile/sleeping servers respond quickly on submit
  useEffect(() => {
    warmUpBackend();
  }, []);

  // Revoke any active object URL on unmount to prevent mobile browser memory leaks
  useEffect(() => {
    return () => {
      if (imagePreviewUrl) {
        try { URL.revokeObjectURL(imagePreviewUrl); } catch {}
      }
    };
  }, [imagePreviewUrl]);

  // Helper to trigger 3D anatomy view on the primary VERIFIED affected organ only
  const syncAnatomyWithResult = (reportData) => {
    if (!reportData) return;
    const isUnverified =
      reportData?.validation?.status === 'failed_blocked' ||
      String(reportData?.anatomical_region || '').toLowerCase() === 'uncertain' ||
      String(reportData?.severity || '').toLowerCase().includes('verification');
    const rawOrgan = reportData.affected_organ || reportData.recommended_organ_3d;
    const organ = isUnverified
      ? 'general'
      : (rawOrgan && rawOrgan !== 'general' ? rawOrgan : 'general');
    setHighlightedOrgan(organ);
    setShow3DVisualizer(true);
    setVisualizerType('organs');
    const hasProblem = Boolean(
      (reportData.severity && !['normal', 'verification needed'].includes(reportData.severity.toLowerCase())) ||
      (Array.isArray(reportData.parameters) && reportData.parameters.some(p => p.status !== 'Normal'))
    );
    setTimeout(() => {
      const targetId = hasProblem ? 'anatomy-3d-section' : 'analysis-results-section';
      document.getElementById(targetId)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 180);
  };

  const location = useLocation();
  const { reportId } = useParams();

  // Load report from navigation state, route parameter, or session storage if available
  useEffect(() => {
    if (location.state && location.state.report) {
      setAnalysisResult(location.state.report);
      syncAnatomyWithResult(location.state.report);
      return;
    }
    if (reportId && !isNaN(reportId)) {
      apiFetch(`/api/reports/${reportId}`, {
        headers: token ? { Authorization: `Bearer ${token}` } : {},
        timeoutMs: 30000,
        actionLabel: 'loading report details'
      })
        .then(async (res) => {
          if (!res.ok) {
            throw new Error(await extractApiError(res, 'Could not load report details'));
          }
          return res.json();
        })
        .then(data => {
          if (data.report) {
            setAnalysisResult(data.report);
            syncAnatomyWithResult(data.report);
          }
        })
        .catch((err) => {
          console.error('Fetch report by id error:', err);
          setErrorMsg(formatNetworkError(err, 'loading report details'));
        });
      return;
    }
    const cached = sessionStorage.getItem('current_analyzed_report');
    if (cached) {
      try {
        const parsed = JSON.parse(cached);
        if (parsed) {
          setAnalysisResult(parsed);
          syncAnatomyWithResult(parsed);
        }
      } catch (e) {}
    }
  }, [location.state, reportId]);

  // Fetch or sync severity-matched doctors whenever analysisResult or regional filter changes
  useEffect(() => {
    if (!analysisResult) {
      setSuggestedDoctors([]);
      setSeverityTriage(null);
      setEmergencyNotice(null);
      return;
    }

    if (!doctorLocationFilter && Array.isArray(analysisResult.suggested_doctors) && analysisResult.suggested_doctors.length > 0) {
      setSuggestedDoctors(analysisResult.suggested_doctors);
      setSeverityTriage(analysisResult.severity_triage || null);
      setEmergencyNotice(analysisResult.emergency_notice || null);
      return;
    }

    const params = new URLSearchParams();
    if (analysisResult.severity) params.set('severity', analysisResult.severity);
    if (analysisResult.affected_organ) params.set('affected_organ', analysisResult.affected_organ);
    if (analysisResult.specialist_recommended) params.set('specialization', analysisResult.specialist_recommended);
    if (analysisResult.condition_name) params.set('condition', analysisResult.condition_name);
    if (doctorLocationFilter) params.set('location', doctorLocationFilter);
    params.set('limit', '4');

    setLoadingDoctors(true);
    apiFetch(`/api/doctors/recommend?${params.toString()}`, {
      timeoutMs: 25000,
      actionLabel: 'loading doctor recommendations'
    })
      .then(async (res) => {
        if (!res.ok) {
          throw new Error(await extractApiError(res, 'Could not load doctor recommendations'));
        }
        return res.json();
      })
      .then(data => {
        setSuggestedDoctors(data.doctors || []);
        setSeverityTriage(data.severity_triage || analysisResult.severity_triage || null);
        setEmergencyNotice(data.emergency_notice || analysisResult.emergency_notice || null);
      })
      .catch(err => console.error('Doctor recommendation fetch error:', err))
      .finally(() => setLoadingDoctors(false));
  }, [analysisResult, doctorLocationFilter]);

  const handleOpenQuickBook = (doctor) => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    setBookingDoctor(doctor);
    setSelectedSlot(doctor.available_time_slots?.[0] || '10:00 AM');
    const sevText = analysisResult?.severity ? `[Severity: ${analysisResult.severity}] ` : '';
    const condText = analysisResult?.condition_name || 'Medical report review';
    setBookingSymptoms(`${sevText}${condText}`);
    setBookingSuccess(null);
    setBookingError('');
  };

  const handleConfirmQuickBook = async (e) => {
    e.preventDefault();
    if (!bookingDoctor || !bookingDate || !selectedSlot) return;

    setIsSubmittingBooking(true);
    setBookingError('');
    try {
      const res = await apiFetch('/api/appointments', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          doctor_id: bookingDoctor.id,
          appointment_date: bookingDate,
          time_slot: selectedSlot,
          symptoms_description: bookingSymptoms
        }),
        timeoutMs: 30000,
        actionLabel: 'booking appointment'
      });
      if (!res.ok) {
        throw new Error(await extractApiError(res, 'Failed to book appointment'));
      }
      const data = await res.json();
      setBookingSuccess(data.appointment);
    } catch (err) {
      setBookingError(formatNetworkError(err, 'booking appointment'));
    } finally {
      setIsSubmittingBooking(false);
    }
  };

  const handleClearAnalysis = () => {
    setAnalysisResult(null);
    setSuggestedDoctors([]);
    setSeverityTriage(null);
    setEmergencyNotice(null);
    setDoctorLocationFilter('');
    sessionStorage.removeItem('current_analyzed_report');
    setSelectedFile(null);
    setImagePreviewUrl(null);
    setUploadModality('');
    setUploadBonePart('');
    setPasteModality('');
    setPasteBonePart('');
    setPastedText('');
    setManualForm(EMPTY_MANUAL_FORM);
    setCustomParams([]);
    setErrorMsg('');
  };

  const handleDownloadReport = () => {
    if (!analysisResult) return;
    const comp = analysisResult?.comprehensive_explanation?.[language] || analysisResult?.comprehensive_explanation?.en;
    const fInfo = analysisResult?.file_info;
    const lines = [
      'MEDIKIOSK DIAGNOSTIC REPORT SUMMARY (EDUCATIONAL AI ASSISTANCE)',
      '====================================================================',
      `Analysis ID: ${analysisResult.request_analysis_id || analysisResult.id || 'N/A'}`,
      `Uploaded File: ${fInfo?.filename || analysisResult.title || 'Uploaded Document'}`,
      `File Format: ${fInfo?.format || 'N/A'} | Pages Processed: ${fInfo?.pages_processed || 1}`,
      `Detected Category: ${analysisResult.modality_display || analysisResult.modality || 'N/A'}`,
      `Detected Anatomical Region: ${analysisResult.organ_display || analysisResult.anatomical_region || analysisResult.affected_organ || 'N/A'}`,
      `Overall Status / Severity: ${analysisResult.severity || 'N/A'}`,
      `Condition Hypothesis (AI): ${analysisResult.condition_name || 'N/A'}`,
      '',
      '--- EXTRACTED ORIGINAL REPORT DATA ---',
    ];
    const meta = analysisResult?.extracted_report_data?.metadata;
    const labName = meta?.laboratory_or_hospital || meta?.lab_name;
    const examDate = meta?.examination_date || meta?.exam_date;
    if (labName) lines.push(`Laboratory / Center: ${labName}`);
    if (examDate) lines.push(`Examination Date: ${examDate}`);
    if (meta?.patient_name) lines.push(`Patient Reference: ${meta.patient_name}`);
    const points = (
      analysisResult?.extracted_report_data?.important_points
      || analysisResult?.extracted_report_data?.impressions_in_report
      || []
    );
    points.forEach(imp => {
      lines.push(`Report Point / Impression: ${imp}`);
    });
    if (Array.isArray(analysisResult.parameters) && analysisResult.parameters.length > 0) {
      const abnCnt = analysisResult.parameters.filter(p => ['High', 'Low', 'Abnormal', 'Positive', 'Reactive', 'Critical High', 'Critical Low'].includes(p.status)).length;
      const verifCnt = analysisResult.parameters.filter(p => (p.needs_verification || String(p.status || '').toLowerCase().includes('verification')) && !['High', 'Low', 'Abnormal', 'Positive', 'Reactive', 'Critical High', 'Critical Low', 'Normal'].includes(p.status)).length;
      const normCnt = analysisResult.parameters.filter(p => p.status === 'Normal' && !p.needs_verification).length;
      lines.push(`Parameter Counts -> Total: ${analysisResult.parameters.length} | Normal: ${normCnt} | Abnormal/Flagged: ${abnCnt} | Verification Needed: ${verifCnt}`);
      analysisResult.parameters.forEach(p => {
        const displayVal = p.value !== null && p.value !== undefined && p.value !== ''
          ? p.value
          : (p.raw_value || 'Unreadable');
        const labelNote = p.report_label ? ` | Report Label: ${p.report_label}` : '';
        const verifNote = p.needs_verification ? ' | MANUAL VERIFICATION REQUIRED' : '';
        const whyTxt = p.guidance?.en || p.meaning?.en || '';
        lines.push(`- ${p.name}: ${displayVal} ${p.unit || ''} (Ref: ${p.reference_range || 'Not Provided'}) [${p.status}${labelNote}${verifNote}]${whyTxt ? ` -> ${whyTxt}` : ''}`);
      });
    } else {
      lines.push('- No structured numerical lab biomarkers extracted.');
    }
    lines.push('', '--- AI-GENERATED EDUCATIONAL EXPLANATION (NOT A MEDICAL DIAGNOSIS) ---');
    lines.push(`Primary Summary: ${analysisResult.primary_finding || 'N/A'}`);
    if (comp?.what_happened) lines.push(`Explanation: ${comp.what_happened}`);
    lines.push(`Recommended Specialist: ${analysisResult.specialist_recommended || 'General Physician'}`);
    if (analysisResult?.uncertainty_and_safety?.model_limitation) {
      lines.push('', `Safety & Model Limitation Notice: ${analysisResult.uncertainty_and_safety.model_limitation}`);
    }
    lines.push('', `Disclaimer: ${analysisResult.disclaimer || 'Educational overview only. Consult a qualified clinician.'}`);

    const blob = new Blob([lines.join('\n')], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    const safeStem = (fInfo?.filename || analysisResult.title || 'medikiosk_report').replace(/[^a-z0-9_-]+/gi, '_').slice(0, 48);
    a.download = `${safeStem}_summary.txt`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  // File Upload & OCR Analysis
  const handleUploadAndAnalyze = async (e) => {
    e.preventDefault();
    if (!selectedFile) {
      setErrorMsg('Please select a PDF or image file first.');
      return;
    }

    const startTime = performance.now();
    setIsAnalyzing(true);
    setErrorMsg('');
    setAnalysisResult(null);
    setSuggestedDoctors([]);
    setSeverityTriage(null);
    setEmergencyNotice(null);
    try { sessionStorage.removeItem('current_analyzed_report'); } catch {}
    setUploadStatusText('Preparing & optimizing document for mobile/desktop analysis...');
    setFirebaseUploadInfo(null);
    setFirestoreDocInfo(null);
    setFirebaseNotice('');

    try {
      // Materialize mobile content-URI files and downscale large phone camera photos cleanly
      const preparedFile = await prepareReportFileForUpload(selectedFile);

      setUploadStatusText('Extracting biomarkers & analyzing reference ranges with fast OCR...');

      const formData = new FormData();
      formData.append('file', preparedFile, preparedFile.name);
      formData.append('original_file_size', String(selectedFile.size || preparedFile.size));
      formData.append('upload_file_size', String(preparedFile.size));
      if (selectedFile.type || preparedFile.type) {
        formData.append('original_mime_type', selectedFile.type || preparedFile.type);
      }
      formData.append('title', reportTitle || preparedFile.name);
      formData.append('report_type', uploadModality || 'Medical Report');
      if (uploadModality) {
        formData.append('modality', uploadModality);
      }
      if (uploadBonePart) {
        formData.append('bone_part', uploadBonePart);
      }

      // Only pass manual blood biomarkers if user did not specify an imaging scan (X-ray/MRI/CT/USG/ECG)
      const isImagingSelection = ['xray', 'mri', 'ct_scan', 'ultrasound', 'ecg'].includes(uploadModality);
      const activeValues = Object.fromEntries(
        Object.entries(manualForm).filter(([_, v]) => v !== '' && v !== null)
      );
      if (!isImagingSelection && Object.keys(activeValues).length > 0) {
        formData.append('manual_data', JSON.stringify(activeValues));
      }

      const headers = {};
      if (token) {
        headers['Authorization'] = `Bearer ${token}`;
      }

      const res = await apiFetch('/api/reports/upload', {
        method: 'POST',
        headers,
        body: formData,
        timeoutMs: 90000,
        actionLabel: 'report upload & analysis',
        onStatus: (msg) => setUploadStatusText(msg)
      });

      if (!res.ok) {
        throw new Error(await extractApiError(res, 'Analysis failed. Please check the document format.'));
      }

      const data = await res.json();
      const elapsedSec = ((performance.now() - startTime) / 1000).toFixed(1);
      if (data.report) {
        data.report.upload_elapsed_sec = elapsedSec;
      }
      setAnalysisResult(data.report);
      try { sessionStorage.setItem('current_analyzed_report', JSON.stringify(data.report)); } catch (e) {}
      syncAnatomyWithResult(data.report);

      // Run Firebase Cloud backup after analysis completes so mobile upload bandwidth is not split
      (async () => {
        try {
          const fbData = await uploadFileToStorage(preparedFile);
          setFirebaseUploadInfo(fbData);
        } catch (fbErr) {
          console.warn('Firebase Storage background notice:', fbErr?.message || fbErr);
          try {
            if (preparedFile.size < 800 * 1024) {
              const reader = new FileReader();
              reader.onload = async () => {
                try {
                  const docRef = await addDoc(collection(db, 'patient_reports_data'), {
                    title: reportTitle || preparedFile.name,
                    fileName: preparedFile.name,
                    fileSize: preparedFile.size,
                    fileType: preparedFile.type,
                    imageData: reader.result,
                    createdAt: serverTimestamp()
                  });
                  setFirestoreDocInfo({
                    id: docRef.id,
                    collection: 'patient_reports_data',
                    fileName: preparedFile.name
                  });
                } catch (_) {}
              };
              reader.readAsDataURL(preparedFile);
            }
          } catch (_) {}
        }
      })();
    } catch (err) {
      console.error('Report upload analysis error:', err);
      setErrorMsg(formatNetworkError(err, 'report upload & analysis'));
    } finally {
      setIsAnalyzing(false);
      setUploadStatusText('');
    }
  };

  // Submit Pasted Report Text
  const handlePastedTextSubmit = async (e) => {
    e.preventDefault();
    if (!pastedText.trim()) {
      setErrorMsg('Please paste text from your lab report.');
      return;
    }

    setIsAnalyzing(true);
    setErrorMsg('');
    setUploadStatusText('Analyzing report text and evaluating clinical intervals...');

    try {
      const headers = { 'Content-Type': 'application/json' };
      if (token) headers['Authorization'] = `Bearer ${token}`;

      const res = await apiFetch('/api/reports/analyze', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          title: reportTitle || 'Clinical Report Text Analysis',
          text: pastedText,
          ...(pasteModality ? { modality: pasteModality } : {}),
          ...(pasteBonePart ? { bone_part: pasteBonePart } : {})
        }),
        timeoutMs: 45000,
        actionLabel: 'report text analysis',
        onStatus: (msg) => setUploadStatusText(msg)
      });

      if (!res.ok) {
        throw new Error(await extractApiError(res, 'Text analysis failed.'));
      }

      const data = await res.json();
      setAnalysisResult(data.report);
      try { sessionStorage.setItem('current_analyzed_report', JSON.stringify(data.report)); } catch (e) {}
      syncAnatomyWithResult(data.report);
    } catch (err) {
      console.error('Pasted text analysis error:', err);
      setErrorMsg(formatNetworkError(err, 'report text analysis'));
    } finally {
      setIsAnalyzing(false);
      setUploadStatusText('');
    }
  };

  // Submit Manual Form Entry with 100% precision
  const handleManualSubmit = async (e) => {
    e.preventDefault();
    const activeValues = Object.fromEntries(
      Object.entries(manualForm).filter(([_, v]) => v !== '' && v !== null)
    );
    const validCustom = customParams.filter(
      (cp) => cp.name && cp.name.trim() && cp.value !== '' && cp.value !== null && !isNaN(Number(cp.value))
    );

    if (Object.keys(activeValues).length === 0 && validCustom.length === 0) {
      setErrorMsg(tr(
        'Please enter at least one biomarker value or add a custom lab test.',
        'कृपया कम से कम एक बायोमार्कर मान या नया टेस्ट दर्ज करें।',
        'कृपया किमान एक तपासणी मूल्य किंवा नवीन घटक नोंदवा.'
      ));
      return;
    }

    const payloadManualData = {
      ...activeValues,
      ...(validCustom.length > 0 ? { custom_parameters: validCustom } : {})
    };

    setIsAnalyzing(true);
    setErrorMsg('');
    setUploadStatusText('Evaluating entered biomarkers with clinical reference intervals...');

    try {
      const headers = { 'Content-Type': 'application/json' };
      if (token) headers['Authorization'] = `Bearer ${token}`;

      const res = await apiFetch('/api/reports/analyze', {
        method: 'POST',
        headers,
        body: JSON.stringify({
          title: reportTitle || 'Direct Biomarker Panel Evaluation',
          manual_data: payloadManualData
        }),
        timeoutMs: 45000,
        actionLabel: 'biomarker analysis',
        onStatus: (msg) => setUploadStatusText(msg)
      });

      if (!res.ok) {
        throw new Error(await extractApiError(res, 'Biomarker analysis failed.'));
      }

      const data = await res.json();
      setAnalysisResult(data.report);
      try { sessionStorage.setItem('current_analyzed_report', JSON.stringify(data.report)); } catch (e) {}
      syncAnatomyWithResult(data.report);
    } catch (err) {
      console.error('Manual biomarker analysis error:', err);
      setErrorMsg(formatNetworkError(err, 'biomarker analysis'));
    } finally {
      setIsAnalyzing(false);
      setUploadStatusText('');
    }
  };

  // Text to speech explainer
  const toggleTTS = () => {
    if (!('speechSynthesis' in window)) return;

    if (isSpeaking) {
      stopSpeechPlayback();
      setIsSpeaking(false);
      return;
    }

    const comp = analysisResult?.comprehensive_explanation?.[language] || analysisResult?.comprehensive_explanation?.en;
    let summaryText = '';
    if (comp) {
      summaryText = `${analysisResult.condition_name}. ${comp.organ_analogy || ''}. ${comp.what_happened || ''}`;
    } else if (analysisResult?.simple_explanation) {
      summaryText = typeof analysisResult.simple_explanation === 'object'
        ? (analysisResult.simple_explanation[language] || analysisResult.simple_explanation.en)
        : analysisResult.simple_explanation;
    } else {
      summaryText = analysisResult?.multilingual_summary?.[language] || analysisResult?.multilingual_summary?.en || '';
    }

    if (!summaryText.trim()) return;

    speakMultilingualText(summaryText, language, {
      onStart: () => setIsSpeaking(true),
      onEnd: () => setIsSpeaking(false),
      onError: () => setIsSpeaking(false),
    });
  };

  // Compute overall Health Index Score (0 - 100) accounting for severity on imaging/clinical scans
  const calculateHealthScore = () => {
    if (!analysisResult) return 85;
    const sev = (analysisResult.severity || '').toLowerCase();
    const params = analysisResult.parameters || [];
    if (params.length === 0) {
      if (sev.includes('critical')) return 32;
      if (sev.includes('severe')) return 46;
      if (sev.includes('moderate')) return 64;
      if (sev.includes('mild')) return 76;
      if (sev.includes('verification')) return 75;
      return 92;
    }
    const total = params.length;
    const abnormal = params.filter(p => p.status !== 'Normal').length;
    let score = Math.max(30, Math.round(100 - (abnormal / total) * 55));
    if (sev.includes('critical')) score = Math.min(score, 44);
    else if (sev.includes('severe')) score = Math.min(score, 58);
    else if (sev.includes('moderate')) score = Math.min(score, 74);
    return score;
  };

  const healthScore = calculateHealthScore();

  // Filter parameters by selected category & status
  const isParamAbnormal = (p) => ['High', 'Low', 'Abnormal', 'Positive', 'Reactive', 'Critical High', 'Critical Low'].includes(p?.status);
  const isParamVerification = (p) => !isParamAbnormal(p) && (Boolean(p?.needs_verification) || String(p?.status || '').toLowerCase().includes('verification'));
  const isParamNormal = (p) => p?.status === 'Normal' && !p?.needs_verification;

  const filteredParameters = analysisResult?.parameters ? analysisResult.parameters.filter(param => {
    const catOk = selectedCategory === 'all' || param.category === selectedCategory;
    if (!catOk) return false;
    if (selectedStatusFilter === 'abnormal') return isParamAbnormal(param);
    if (selectedStatusFilter === 'normal') return isParamNormal(param);
    if (selectedStatusFilter === 'verification') return isParamVerification(param);
    return true;
  }) : [];

  // Focus specific organ in 3D visualizer
  const handleInspectOrganIn3D = (organCode, param = null) => {
    const targetOrgan = organCode || 'general';
    setHighlightedOrgan(targetOrgan);
    setShow3DVisualizer(true);
    const element = document.getElementById('anatomy-3d-section');
    if (element) {
      element.scrollIntoView({ behavior: 'smooth' });
    }
  };

  // Localized report wrapper for real-time EN / HI / MR UI updates
  const localizedReport = analysisResult ? localizeReport(analysisResult, language) : null;

  // Build active pathology object for 3D canvas (strictly from verified regions)
  const isResultUnverified = Boolean(
    analysisResult?.validation?.status === 'failed_blocked' ||
    String(analysisResult?.anatomical_region || '').toLowerCase() === 'uncertain' ||
    String(analysisResult?.severity || '').toLowerCase().includes('verification')
  );
  const primaryOrgan = (highlightedOrgan && highlightedOrgan !== 'general')
    ? highlightedOrgan
    : (isResultUnverified ? 'general' : (analysisResult?.affected_organ || 'general'));
  const organAbnormalParams = analysisResult?.parameters?.filter(
    p => p.associated_organ === primaryOrgan && p.status !== 'Normal'
  ) || [];
  const matchesPrimaryReportOrgan = Boolean(
    analysisResult?.affected_organ && analysisResult.affected_organ === primaryOrgan
  );
  const rawDetails = localizedReport?.pathological_details || analysisResult?.pathological_details || [];
  const organDetails = matchesPrimaryReportOrgan
    ? rawDetails
    : rawDetails.filter(d => d.organ && d.organ === primaryOrgan);
  const reportSeverity = analysisResult?.severity || 'Normal';
  const reportHasIssue = !['normal', 'verification needed'].includes(reportSeverity.toLowerCase());
  const organHasIssue = organAbnormalParams.length > 0 || (matchesPrimaryReportOrgan && reportHasIssue) || organDetails.some(d => !d.status || !['normal', 'verification needed'].includes(d.status.toLowerCase()));

  const organSpecificCondition = (() => {
    if (organAbnormalParams.length > 0 && !matchesPrimaryReportOrgan) {
      return organAbnormalParams.slice(0, 2).map(p => `${p.status} ${p.name}`).join(' • ');
    }
    if (!organHasIssue) {
      return matchesPrimaryReportOrgan
        ? (localizedReport?.condition_name || tr('Normal Baseline', 'सामान्य स्थिति', 'सामान्य स्थिती'))
        : tr('No Abnormalities Detected in This Organ', 'इस अंग में कोई असामान्यता नहीं मिली', 'या अवयवामध्ये कोणतीही समस्या आढळली नाही');
    }
    return localizedReport?.condition_name || (organAbnormalParams.length > 0 ? `${organAbnormalParams[0].name}` : tr('Clinical Finding', 'जांच निष्कर्ष', 'तपासणी निष्कर्ष'));
  })();

  const organSeverity = (() => {
    if (matchesPrimaryReportOrgan) return reportSeverity;
    if (organAbnormalParams.length > 0) return organAbnormalParams.length >= 2 ? 'Moderate' : 'Mild';
    if (organDetails.length > 0) return reportSeverity;
    return 'Normal';
  })();

  const organNamesMap = {
    bones: { en: 'Skeletal Bones & Joints', hi: 'कंकाल व हड्डियां', mr: 'हाडे व सांगाडा', icon: '🦴' },
    kidneys: { en: 'Renal Kidneys', hi: 'गुर्दे (किडनी)', mr: 'मूत्रपिंड (किडनी)', icon: '🟣' },
    liver: { en: 'Hepatic Liver', hi: 'यकृत (लिवर)', mr: 'यकृत (लिव्हर)', icon: '🟤' },
    pancreas: { en: 'Pancreas (Endocrine)', hi: 'अग्न्याशय (पैंक्रियाज)', mr: 'स्वादुपिंड (इन्सुलिन)', icon: '🩸' },
    heart: { en: 'Cardiovascular Heart', hi: 'हृदय व रक्तवाहिनियां', mr: 'हृदय व रक्तवाहिन्या', icon: '❤️' },
    lungs: { en: 'Respiratory Lungs', hi: 'श्वसन तंत्र (फेफड़े)', mr: 'फुफ्फुसे', icon: '🫁' },
    brain: { en: 'Neurological Brain', hi: 'मस्तिष्क व नर्वस सिस्टम', mr: 'मेंदू व मज्जासंस्था', icon: '🧠' },
    stomach: { en: 'Gastric Stomach', hi: 'आमाशय (पेट)', mr: 'जठर (पोट)', icon: '🟢' },
    intestines: { en: 'Intestines & Colon', hi: 'आंतें', mr: 'आतडे', icon: '🪱' },
    general: { en: 'Full Body / Clinical Review', hi: 'सामान्य शारीरिक जांच', mr: 'संपूर्ण शरीर / वैद्यकीय तपासणी', icon: '🩺' }
  };

  const activeOrganInfo = organNamesMap[primaryOrgan] || { en: primaryOrgan, hi: primaryOrgan, mr: primaryOrgan, icon: '🫀' };

  const activePathologyData = {
    condition_name: organSpecificCondition,
    affected_organ: primaryOrgan,
    organ_display: matchesPrimaryReportOrgan ? (localizedReport?.organ_display || analysisResult?.organ_display) : activeOrganInfo.en,
    bone_part: !isResultUnverified && (matchesPrimaryReportOrgan || primaryOrgan === 'bones') ? analysisResult?.bone_part : null,
    canvas_bone_part: !isResultUnverified && (matchesPrimaryReportOrgan || primaryOrgan === 'bones') ? analysisResult?.canvas_bone_part : null,
    anatomical_region: analysisResult?.anatomical_region,
    validation: analysisResult?.validation,
    severity: organSeverity,
    simple_explanation: analysisResult?.simple_explanation || analysisResult?.multilingual_summary,
    specialist_recommended: localizedReport?.specialist_recommended || analysisResult?.specialist_recommended || 'General Physician',
    primary_finding: organHasIssue
      ? (localizedReport?.primary_finding || analysisResult?.primary_finding)
      : tr('All evaluated markers in this organ are within healthy reference limits.', 'इस अंग के सभी मापदंड सामान्य सीमा में हैं।', 'या अवयवाचे सर्व घटक सामान्य मर्यादेत आहेत.'),
    parameters: organAbnormalParams,
    pathological_details: organDetails
  };

  // Find all distinct organs with abnormalities in the current report
  const distinctAffectedOrgans = Array.from(
    new Set(analysisResult?.parameters?.filter(p => p.status !== 'Normal').map(p => p.associated_organ) || [])
  );

  return (
    <div className="min-h-screen bg-slate-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto space-y-6">
        
        {/* Header Banner */}
        <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-50 text-teal-800 text-xs font-bold mb-2">
              <FileCheck className="w-3.5 h-3.5 text-teal-600" />
              <span>{tr('Smart Medical OCR & 3D Anatomical Twin', 'स्मार्ट मेडिकल OCR और 3D शरीर मॉडल', 'स्मार्ट वैद्यकीय OCR आणि 3D शरीर मॉडेल')}</span>
            </div>
            <h1 className="text-2xl sm:text-3xl font-black text-slate-900 tracking-tight">
              {t('report_title')}
            </h1>
            <p className="text-xs sm:text-sm text-slate-600 mt-1 max-w-2xl">
              {t('report_subtitle')}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <div className="flex items-center bg-sky-50 border border-sky-200 p-1 rounded-xl text-xs font-bold">
              {[
                { code: 'en', label: 'English' },
                { code: 'hi', label: 'हिन्दी' },
                { code: 'mr', label: 'मराठी' }
              ].map(l => (
                <button
                  key={l.code}
                  type="button"
                  onClick={() => setLanguage(l.code)}
                  className={`px-2.5 py-1 rounded-lg transition-all ${
                    language === l.code ? 'bg-sky-600 text-white shadow-xs' : 'text-slate-700 hover:text-sky-700'
                  }`}
                >
                  {l.label}
                </button>
              ))}
            </div>
            {analysisResult && (
              <>
                <button
                  type="button"
                  onClick={handleDownloadReport}
                  className="flex items-center gap-1.5 px-3.5 py-2 bg-teal-600 hover:bg-teal-700 text-white rounded-xl text-xs font-bold transition-all shadow-xs"
                >
                  <Download className="w-4 h-4" />
                  <span>{tr('Download Report', 'रिपोर्ट डाउनलोड करें', 'अहवाल डाउनलोड करा')}</span>
                </button>
                <button
                  type="button"
                  onClick={handleClearAnalysis}
                  className="flex items-center gap-1.5 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-xl text-xs font-bold transition-all"
                >
                  <RefreshCw className="w-4 h-4 text-slate-600" />
                  <span>{tr('Upload New Report', 'नई रिपोर्ट अपलोड करें', 'नवीन अहवाल अपलोड करा')}</span>
                </button>
              </>
            )}
            <button
              type="button"
              onClick={() => window.print()}
              className="flex items-center gap-1.5 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-xl text-xs font-bold transition-all"
            >
              <Printer className="w-4 h-4 text-slate-600" />
              <span>{tr('Print Summary', 'प्रिंट करें', 'प्रिंट करा')}</span>
            </button>
          </div>
        </div>

        {/* NATURAL INPUT SYSTEM: Tab Navigation (File Upload | Manual Biomarkers | Paste Report Text) */}
        <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm space-y-5">
          <div className="flex items-center justify-between flex-wrap gap-3 border-b border-slate-100 pb-4">
            <div>
              <h2 className="text-base font-black text-slate-900 flex items-center gap-2">
                <Activity className="w-5 h-5 text-teal-600" />
                <span>{tr('Analyze Your Diagnostic Health Report', 'अपनी मेडिकल जांच रिपोर्ट का विश्लेषण करें', 'तुमच्या वैद्यकीय अहवालाचे विश्लेषण करा')}</span>
              </h2>
              <p className="text-xs text-slate-500 mt-0.5">
                {tr('Upload your pathology lab report, paste extracted text, or enter specific test values directly.', 'अपनी लैब रिपोर्ट या एक्स-रे अपलोड करें, टेक्स्ट पेस्ट करें या सीधे मान दर्ज करें।', 'तुमचा लॅब अहवाल किंवा एक्स-रे अपलोड करा, मजकूर पेस्ट करा किंवा थेट मूल्ये भरा.')}
              </p>
            </div>

            <div className="flex flex-wrap items-center gap-1 bg-slate-100 p-1 rounded-2xl w-full sm:w-auto">
              <button
                type="button"
                onClick={() => setActiveTab('upload')}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 ${
                  activeTab === 'upload' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Upload className="w-3.5 h-3.5" />
                <span>{tr('Upload File', 'फ़ाइल अपलोड', 'फाईल अपलोड')}</span>
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('manual')}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 ${
                  activeTab === 'manual' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Sliders className="w-3.5 h-3.5" />
                <span>{tr('Manual Entry', 'मान दर्ज करें', 'स्वतः नोंद')}</span>
              </button>
              <button
                type="button"
                onClick={() => setActiveTab('paste')}
                className={`px-3.5 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 ${
                  activeTab === 'paste' ? 'bg-white text-slate-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                <Clipboard className="w-3.5 h-3.5" />
                <span>{tr('Paste Text', 'टेक्स्ट पेस्ट', 'मजकूर पेस्ट')}</span>
              </button>
            </div>
          </div>

          {/* TAB 1: File Upload Form */}
          {activeTab === 'upload' && (
            <form onSubmit={handleUploadAndAnalyze} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1">
                    {tr('Report Title / Patient Identifier (Optional)', 'रिपोर्ट का नाम / विवरण (वैकल्पिक)', 'अहवालाचे नाव / तपशील (ऐच्छिक)')}
                  </label>
                  <input
                    type="text"
                    value={reportTitle}
                    onChange={(e) => setReportTitle(e.target.value)}
                    placeholder={tr('e.g. Annual Health Checkup / Hand X-Ray', 'उदा. रक्त जांच / हाथ का एक्स-रे', 'उदा. रक्त तपासणी / हाताचा एक्स-रे')}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-800"
                  />
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1">
                    {tr('Select Medical Document (PDF or Clear Image)', 'मेडिकल दस्तावेज़ चुनें (PDF या साफ़ फोटो)', 'वैद्यकीय अहवाल निवडा (PDF किंवा स्पष्ट फोटो)')}
                  </label>
                  <input
                    type="file"
                    accept="application/pdf,.pdf,image/*"
                    onChange={handleFileChange}
                    className="w-full text-xs text-slate-600 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:text-xs file:font-bold file:bg-teal-50 file:text-teal-700 hover:file:bg-teal-100 cursor-pointer"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1">
                    {tr('Report / Scan Type (Optional)', 'रिपोर्ट / स्कैन का प्रकार (वैकल्पिक)', 'अहवाल / स्कॅन प्रकार (ऐच्छिक)')}
                  </label>
                  <select
                    value={uploadModality}
                    onChange={(e) => setUploadModality(e.target.value)}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-800"
                  >
                    <option value="">{tr('Auto-Detect (Smart AI)', 'स्वचालित पहचान (Smart AI)', 'स्वयंचलित ओळख (Smart AI)')}</option>
                    <option value="xray">{tr('X-Ray / Bone Fracture Scan', 'एक्स-रे / हड्डी फ्रैक्चर स्कैन', 'एक्स-रे / हाडांचे फ्रॅक्चर स्कॅन')}</option>
                    <option value="blood_test">{tr('Blood Test / Lab Biomarker Report', 'ब्लड टेस्ट / लैब रिपोर्ट', 'रक्त तपासणी / लॅब अहवाल')}</option>
                    <option value="urine_test">{tr('Urine Routine / Pathology Report', 'यूरिन जांच / पैथोलॉजी रिपोर्ट', 'लघवी तपासणी / पॅथॉलॉजी अहवाल')}</option>
                    <option value="mri">{tr('MRI Scan', 'एमआरआई (MRI) स्कैन', 'एमआरआय (MRI) स्कॅन')}</option>
                    <option value="ct_scan">{tr('CT Scan', 'सीटी (CT) स्कैन', 'सीटी (CT) स्कॅन')}</option>
                    <option value="ultrasound">{tr('Ultrasound (USG)', 'अल्ट्रासाउंड (सोनोग्राफी)', 'सोनोग्राफी (Ultrasound)')}</option>
                    <option value="ecg">{tr('ECG / Heart Tracing', 'ईसीजी (ECG / हृदय जांच)', 'ईसीजी (ECG / हृदय तपासणी)')}</option>
                  </select>
                </div>

                {(!uploadModality || uploadModality === 'xray' || uploadModality === 'mri') && (
                  <div>
                    <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1">
                      {tr('Body Part / Bone Region (For X-Ray / Fracture Scans)', 'शरीर का हिस्सा / हड्डी चुनें (एक्स-रे / फ्रैक्चर के लिए)', 'शरीराचा भाग / हाड निवडा (एक्स-रे / फ्रॅक्चरसाठी)')}
                    </label>
                    <select
                      value={uploadBonePart}
                      onChange={(e) => setUploadBonePart(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 text-xs sm:text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-800"
                    >
                      <option value="">{tr('Auto-Detect from Scan Text / Image', 'स्कैन इमेज से स्वचालित पहचान', 'स्कॅन फोटोवरून स्वयंचलित ओळख')}</option>
                      <option value="thumb">{tr('Thumb (1st Metacarpal / Phalanx)', 'अंगूठा (1st Metacarpal)', 'अंगठा (Thumb)')}</option>
                      <option value="hand">{tr('Hand / Palm / Metacarpals', 'हाथ / हथेली (Metacarpals)', 'हात / तळहात (Hand)')}</option>
                      <option value="fingers">{tr('Fingers (Phalanges)', 'उंगलियां (Phalanges)', 'बोटे (Fingers)')}</option>
                      <option value="wrist">{tr('Wrist (Carpals / Distal Radius)', 'कलाई (Wrist / Carpals)', 'मनगट (Wrist)')}</option>
                      <option value="forearm">{tr('Forearm (Radius & Ulna)', 'अग्रबाहु (Radius & Ulna)', 'अग्रबाहू (Forearm)')}</option>
                      <option value="elbow">{tr('Elbow Joint', 'कोहनी (Elbow)', 'कोपर (Elbow)')}</option>
                      <option value="shoulder">{tr('Shoulder / Clavicle', 'कंधा / कॉलरबोन', 'खांदा / कॉलरबोन')}</option>
                      <option value="arm">{tr('Upper Arm (Humerus)', 'ऊपरी बांह (Humerus)', 'दंड (Humerus)')}</option>
                      <option value="femur">{tr('Femur / Thigh Bone', 'जांघ की हड्डी (Femur)', 'मांडीचे हाड (फीमर)')}</option>
                      <option value="pelvis">{tr('Pelvis / Hip Joint', 'श्रोणि / कूल्हे (Pelvis / Hip)', 'ओटीपोट / खुबा (Pelvis)')}</option>
                      <option value="knee">{tr('Knee Joint (Patella)', 'घुटने का जोड़ (Knee)', 'गुडघ्याचा सांधा (Knee)')}</option>
                      <option value="lower_leg">{tr('Lower Leg / Shin (Tibia & Fibula)', 'निचला पैर (Tibia & Fibula)', 'नडगी / पाय (टिबिया व फिबुला)')}</option>
                      <option value="ankle">{tr('Ankle Joint (Malleoli / Talus)', 'टखना (Ankle)', 'घोटा (Ankle)')}</option>
                      <option value="foot">{tr('Foot / Metatarsals / Toes', 'पैर / पंजा (Foot)', 'पाऊल / बोटे (Foot)')}</option>
                      <option value="spine">{tr('Spine / Vertebrae', 'रीढ़ की हड्डी (Spine)', 'पाठीचा कणा (Spine)')}</option>
                      <option value="chest">{tr('Chest / Thorax / Lungs', 'छाती / फेफड़े (Chest)', 'छाती / फुफ्फुसे (Chest)')}</option>
                      <option value="ribs">{tr('Ribs / Sternum', 'पसलियां (Ribs)', 'बरगड्या (Ribs)')}</option>
                      <option value="skull">{tr('Skull / Jaw', 'खोपड़ी / जबड़ा', 'कवटी / जबडा')}</option>
                    </select>
                  </div>
                )}
              </div>

              {selectedFile && (
                <div className="p-3 bg-teal-50/70 border border-teal-200 rounded-xl flex items-center justify-between gap-2 text-xs text-teal-900 font-medium">
                  <div className="flex items-center gap-2 min-w-0">
                    <FileText className="w-4 h-4 text-teal-600 shrink-0" />
                    <span className="truncate">{selectedFile.name} ({(selectedFile.size / 1024).toFixed(1)} KB)</span>
                  </div>
                  <button type="button" onClick={() => { setSelectedFile(null); setImagePreviewUrl(null); }} className="text-teal-700 hover:text-rose-600 shrink-0">
                    <X className="w-4 h-4" />
                  </button>
                </div>
              )}

              {/* Live Image Preview & Optional Quick Field Verification */}
              {imagePreviewUrl && (
                <div className="p-4 bg-slate-50 border border-slate-200 rounded-2xl space-y-3">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <span className="text-xs font-bold text-slate-800 flex items-center gap-1.5">
                      <Eye className="w-4 h-4 text-teal-600" />
                      <span>{tr('Uploaded Report Image Preview', 'अपलोड की गई रिपोर्ट का पूर्वावलोकन', 'अपलोड केलेल्या अहवालाची झलक')}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setShowQuickEntryWithFile(!showQuickEntryWithFile)}
                      className="text-xs font-bold text-teal-700 hover:text-teal-800 underline"
                    >
                      {showQuickEntryWithFile
                        ? tr('Hide Quick Field Entry', 'त्वरित मान प्रविष्टि छिपाएं', 'त्वरित नोंद बंद करा')
                        : tr('Look at Photo & Confirm Numbers (Optional)', 'फोटो देखकर मान दर्ज करें (वैकल्पिक)', 'फोटो पाहून मूल्ये भरा (ऐच्छिक)')}
                    </button>
                  </div>

                  <div className="flex flex-col sm:flex-row gap-4 items-start">
                    <div className="w-full sm:w-1/3 max-h-48 rounded-xl overflow-hidden border border-slate-200 bg-white flex items-center justify-center p-1">
                      <img
                        src={imagePreviewUrl}
                        alt="Report Preview"
                        className="max-h-44 w-auto object-contain rounded-lg"
                      />
                    </div>

                    {!showQuickEntryWithFile && (
                      <div className="w-full sm:w-2/3 space-y-2">
                        <p className="text-[11px] font-bold text-slate-700">
                          {tr('Is this an X-Ray / Fracture photo? Tap the injured bone below (optional — auto-detected when possible):', 'क्या यह एक्स-रे / फ्रैक्चर फोटो है? नीचे चोट वाली हड्डी चुनें (वैकल्पिक):', 'हा एक्स-रे / फ्रॅक्चर फोटो आहे का? खालील दुखापत झालेले हाड निवडा (ऐच्छिक):')}
                        </p>
                        <div className="flex flex-wrap gap-1.5">
                          {[
                            { id: '', label: tr('Auto-Detect', 'ऑटो-डिटेक्ट', 'स्वयंचलित ओळख') },
                            { id: 'thumb', label: tr('Thumb', 'अंगूठा', 'अंगठा') },
                            { id: 'hand', label: tr('Hand / Fingers', 'हाथ / उंगलियां', 'हात / बोटे') },
                            { id: 'forearm', label: tr('Wrist / Forearm', 'कलाई / अग्रबाहु', 'मनगट / हात') },
                            { id: 'arm', label: tr('Upper Arm / Shoulder', 'कंधा / ऊपरी बांह', 'खांदा / दंड') },
                            { id: 'femur', label: tr('Femur / Thigh', 'जांघ की हड्डी', 'मांडीचे हाड') },
                            { id: 'knee', label: tr('Knee', 'घुटना', 'गुडघा') },
                            { id: 'lower_leg', label: tr('Lower Leg', 'निचला पैर', 'नडगी / पाय') },
                            { id: 'foot', label: tr('Foot / Ankle', 'पैर / टखना', 'पाऊल / घोटा') },
                            { id: 'spine', label: tr('Spine', 'रीढ़ की हड्डी', 'मणका') },
                            { id: 'ribs', label: tr('Ribs', 'पसलियां', 'बरगड्या') },
                            { id: 'skull', label: tr('Skull', 'खोपड़ी', 'कवटी') }
                          ].map(item => (
                            <button
                              key={item.id || 'auto'}
                              type="button"
                              onClick={() => {
                                setUploadBonePart(item.id);
                                if (item.id && !uploadModality) setUploadModality('xray');
                              }}
                              className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all border ${
                                uploadBonePart === item.id
                                  ? 'bg-teal-600 text-white border-teal-600 shadow-xs'
                                  : 'bg-white text-slate-700 border-slate-200 hover:border-teal-400'
                              }`}
                            >
                              {item.label}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {showQuickEntryWithFile && (
                      <div className="w-full sm:w-2/3 space-y-2">
                        <p className="text-[11px] text-slate-500 font-medium">
                          You can type or confirm the numbers visible in your photo below for immediate 100% precision:
                        </p>
                        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 text-xs">
                          <div>
                            <label className="block text-[10px] font-bold text-slate-600">{tr('Calcium (mg/dL)', 'कैल्शियम (mg/dL)', 'कॅल्शियम (mg/dL)')}</label>
                            <input
                              type="number"
                              step="0.1"
                              placeholder="e.g. 7.4"
                              value={manualForm.calcium}
                              onChange={(e) => setManualForm({ ...manualForm, calcium: e.target.value })}
                              className="w-full bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                            />
                          </div>
                          <div>
                            <label className="block text-[10px] font-bold text-slate-600">{tr('Alkaline Phos. (U/L)', 'अल्कलाइन फॉस्फेटेज (U/L)', 'अल्कलाइन फॉस्फेटेज (U/L)')}</label>
                            <input
                              type="number"
                              step="1"
                              placeholder="e.g. 185"
                              value={manualForm.alkaline_phosphatase}
                              onChange={(e) => setManualForm({ ...manualForm, alkaline_phosphatase: e.target.value })}
                              className="w-full bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                            />
                          </div>
                          <div>
                            <label className="block text-[10px] font-bold text-slate-600">{tr('Creatinine (mg/dL)', 'क्रिएटिनिन (mg/dL)', 'क्रिएटिनिन (mg/dL)')}</label>
                            <input
                              type="number"
                              step="0.1"
                              placeholder="e.g. 1.8"
                              value={manualForm.creatinine}
                              onChange={(e) => setManualForm({ ...manualForm, creatinine: e.target.value })}
                              className="w-full bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                            />
                          </div>
                          <div>
                            <label className="block text-[10px] font-bold text-slate-600">{tr('Fasting Sugar (mg/dL)', 'फास्टिंग शुगर (mg/dL)', 'उपाशीपोटी साखर (mg/dL)')}</label>
                            <input
                              type="number"
                              step="1"
                              placeholder="e.g. 145"
                              value={manualForm.glucose_fasting}
                              onChange={(e) => setManualForm({ ...manualForm, glucose_fasting: e.target.value })}
                              className="w-full bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                            />
                          </div>
                          <div>
                            <label className="block text-[10px] font-bold text-slate-600">{tr('Hemoglobin (g/dL)', 'हीमोग्लोबिन (g/dL)', 'हिमोग्लोबिन (g/dL)')}</label>
                            <input
                              type="number"
                              step="0.1"
                              placeholder="e.g. 10.5"
                              value={manualForm.hemoglobin}
                              onChange={(e) => setManualForm({ ...manualForm, hemoglobin: e.target.value })}
                              className="w-full bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                            />
                          </div>
                          <div>
                            <label className="block text-[10px] font-bold text-slate-600">{tr('SGPT / ALT (U/L)', 'एसजीपीटी / ALT (U/L)', 'एसजीपीटी / ALT (U/L)')}</label>
                            <input
                              type="number"
                              step="1"
                              placeholder="e.g. 65"
                              value={manualForm.sgpt}
                              onChange={(e) => setManualForm({ ...manualForm, sgpt: e.target.value })}
                              className="w-full bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                            />
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              )}

              {errorMsg && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 font-semibold flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
                  <span>{errorMsg}</span>
                </div>
              )}

              <div className="flex flex-col sm:flex-row items-center justify-between gap-3 pt-2">
                <span className="text-xs text-slate-500">
                  {tr(
                    'Supported formats: PDF, PNG, JPG, WebP. High clarity documents yield highest OCR accuracy.',
                    'समर्थित प्रारूप: PDF, PNG, JPG, WebP। साफ़ फोटो से अधिक सटीक पहचान मिलती है।',
                    'समर्थित फॉरमॅट: PDF, PNG, JPG, WebP. स्पष्ट फोटोमुळे अचूक विश्लेषण मिळते.'
                  )}
                </span>
                <button
                  type="submit"
                  disabled={isAnalyzing || !selectedFile}
                  className="w-full sm:w-auto px-6 py-2.5 bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white font-bold text-xs sm:text-sm rounded-xl shadow-md transition-all flex items-center justify-center gap-2"
                >
                  {isAnalyzing ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      <span>{uploadStatusText || tr('Analyzing medical document...', 'रिपोर्ट का विश्लेषण हो रहा है...', 'अहवालाचे विश्लेषण सुरू आहे...')}</span>
                    </>
                  ) : (
                    <>
                      <Upload className="w-4 h-4" />
                      <span>{tr('Analyze Uploaded Report', 'अपलोड रिपोर्ट का विश्लेषण करें', 'अपलोड अहवालाचे विश्लेषण करा')}</span>
                    </>
                  )}
                </button>
              </div>
            </form>
          )}

          {/* TAB 2: Manual Biomarker Entry */}
          {activeTab === 'manual' && (
            <form onSubmit={handleManualSubmit} className="space-y-4">
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3.5">
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Hemoglobin (g/dL)', 'हीमोग्लोबिन (g/dL)', 'हिमोग्लोबिन (g/dL)')}</label>
                  <input
                    type="number"
                    step="0.1"
                    placeholder="Ref: 12 - 16.5"
                    value={manualForm.hemoglobin}
                    onChange={(e) => setManualForm({ ...manualForm, hemoglobin: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Fasting Glucose (mg/dL)', 'फास्टिंग ग्लूकोज (mg/dL)', 'उपाशीपोटी साखर (mg/dL)')}</label>
                  <input
                    type="number"
                    placeholder="Ref: 70 - 100"
                    value={manualForm.glucose_fasting}
                    onChange={(e) => setManualForm({ ...manualForm, glucose_fasting: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('PP Glucose (mg/dL)', 'भोजन के बाद शुगर (mg/dL)', 'जेवणानंतरची साखर (mg/dL)')}</label>
                  <input
                    type="number"
                    placeholder="Ref: 80 - 140"
                    value={manualForm.glucose_pp}
                    onChange={(e) => setManualForm({ ...manualForm, glucose_pp: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Total Cholesterol (mg/dL)', 'कुल कोलेस्ट्रॉल (mg/dL)', 'एकूण कोलेस्टेरॉल (mg/dL)')}</label>
                  <input
                    type="number"
                    placeholder="Ref: 125 - 200"
                    value={manualForm.cholesterol}
                    onChange={(e) => setManualForm({ ...manualForm, cholesterol: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Serum Creatinine (mg/dL)', 'सीरम क्रिएटिनिन (mg/dL)', 'सीरम क्रिएटिनिन (mg/dL)')}</label>
                  <input
                    type="number"
                    step="0.01"
                    placeholder="Ref: 0.6 - 1.2"
                    value={manualForm.creatinine}
                    onChange={(e) => setManualForm({ ...manualForm, creatinine: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Blood Urea (mg/dL)', 'ब्लड यूरिया (mg/dL)', 'रक्तातील युरिया (mg/dL)')}</label>
                  <input
                    type="number"
                    placeholder="Ref: 15 - 40"
                    value={manualForm.blood_urea}
                    onChange={(e) => setManualForm({ ...manualForm, blood_urea: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('SGPT / ALT (U/L)', 'एसजीपीटी / ALT (U/L)', 'एसजीपीटी / ALT (U/L)')}</label>
                  <input
                    type="number"
                    placeholder="Ref: 7 - 50"
                    value={manualForm.sgpt}
                    onChange={(e) => setManualForm({ ...manualForm, sgpt: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('SGOT / AST (U/L)', 'एसजीओटी / AST (U/L)', 'एसजीओटी / AST (U/L)')}</label>
                  <input
                    type="number"
                    placeholder="Ref: 8 - 45"
                    value={manualForm.sgot}
                    onChange={(e) => setManualForm({ ...manualForm, sgot: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Serum Calcium (mg/dL) 🦴', 'सीरम कैल्शियम (mg/dL) 🦴', 'सीरम कॅल्शियम (mg/dL) 🦴')}</label>
                  <input
                    type="number"
                    step="0.1"
                    placeholder="Ref: 8.5 - 10.5"
                    value={manualForm.calcium}
                    onChange={(e) => setManualForm({ ...manualForm, calcium: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Alkaline Phos. (ALP) (U/L) 🦴', 'अल्कलाइन फॉस्फेटेज (ALP) (U/L) 🦴', 'अल्कलाइन फॉस्फेटेज (ALP) (U/L) 🦴')}</label>
                  <input
                    type="number"
                    placeholder="Ref: 44 - 147"
                    value={manualForm.alkaline_phosphatase}
                    onChange={(e) => setManualForm({ ...manualForm, alkaline_phosphatase: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">{tr('Vitamin D3 (ng/mL) 🦴', 'विटामिन D3 (ng/mL) 🦴', 'व्हिटॅमिन D3 (ng/mL) 🦴')}</label>
                  <input
                    type="number"
                    step="0.1"
                    placeholder="Ref: 30 - 100"
                    value={manualForm.vitamin_d}
                    onChange={(e) => setManualForm({ ...manualForm, vitamin_d: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 uppercase mb-1">TSH (uIU/mL)</label>
                  <input
                    type="number"
                    step="0.01"
                    placeholder="Ref: 0.45 - 4.5"
                    value={manualForm.tsh}
                    onChange={(e) => setManualForm({ ...manualForm, tsh: e.target.value })}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-1.5 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>
              </div>

              {/* Dynamic Custom Biomarkers Section for ANY New Test */}
              <div className="bg-slate-50 border border-slate-200 rounded-2xl p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h4 className="text-xs font-extrabold text-slate-800">
                      {tr('Add Any Other / Custom Lab Test', 'कोई भी अन्य / नया लैब टेस्ट जोड़ें', 'इतर कोणतीही नवीन लॅब चाचणी जोडा')}
                    </h4>
                    <p className="text-[11px] text-slate-500">
                      {tr(
                        'Enter unlisted biomarkers (e.g. Potassium, Ferritin, Amylase, D-Dimer, T3/T4) with your lab normal range.',
                        'अपनी रिपोर्ट के कोई भी अन्य टेस्ट (जैसे पोटैशियम, फेरिटिन, एमाइलेज, डी-डाइमर, T3/T4) और सामान्य सीमा दर्ज करें।',
                        'तुमच्या अहवालातील इतर कोणतीही चाचणी (उदा. पोटॅशियम, फेरिटिन, अमायलेस, डी-डायमर, T3/T4) व सामान्य मर्यादा नोंदवा.'
                      )}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() =>
                      setCustomParams((prev) => [
                        ...prev,
                        { name: '', value: '', unit: '', low_ref: '', high_ref: '' }
                      ])
                    }
                    className="px-3 py-1.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold flex items-center gap-1 shadow-xs"
                  >
                    <Plus className="w-3.5 h-3.5" />
                    <span>{tr('Add Custom Test', 'नया टेस्ट जोड़ें', 'नवीन चाचणी जोडा')}</span>
                  </button>
                </div>

                {customParams.length > 0 && (
                  <div className="space-y-2">
                    {customParams.map((cp, idx) => (
                      <div key={idx} className="grid grid-cols-2 sm:grid-cols-12 gap-2 items-center bg-white p-2.5 rounded-xl border border-slate-200">
                        <input
                          type="text"
                          placeholder={tr('Test Name (e.g. Potassium)', 'टेस्ट का नाम', 'चाचणीचे नाव')}
                          value={cp.name}
                          onChange={(e) => {
                            const next = [...customParams];
                            next[idx] = { ...next[idx], name: e.target.value };
                            setCustomParams(next);
                          }}
                          className="col-span-2 sm:col-span-4 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                        />
                        <input
                          type="number"
                          step="any"
                          placeholder={tr('Value', 'मान', 'मूल्य')}
                          value={cp.value}
                          onChange={(e) => {
                            const next = [...customParams];
                            next[idx] = { ...next[idx], value: e.target.value };
                            setCustomParams(next);
                          }}
                          className="sm:col-span-2 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                        />
                        <input
                          type="text"
                          placeholder={tr('Unit (mg/dL)', 'इकाई', 'एकक')}
                          value={cp.unit}
                          onChange={(e) => {
                            const next = [...customParams];
                            next[idx] = { ...next[idx], unit: e.target.value };
                            setCustomParams(next);
                          }}
                          className="sm:col-span-2 bg-slate-50 border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
                        />
                        <input
                          type="number"
                          step="any"
                          placeholder={tr('Min Ref', 'न्यूनतम', 'किमान')}
                          value={cp.low_ref}
                          onChange={(e) => {
                            const next = [...customParams];
                            next[idx] = { ...next[idx], low_ref: e.target.value };
                            setCustomParams(next);
                          }}
                          className="sm:col-span-1 bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-xs text-slate-800"
                        />
                        <input
                          type="number"
                          step="any"
                          placeholder={tr('Max Ref', 'अधिकतम', 'कमाल')}
                          value={cp.high_ref}
                          onChange={(e) => {
                            const next = [...customParams];
                            next[idx] = { ...next[idx], high_ref: e.target.value };
                            setCustomParams(next);
                          }}
                          className="sm:col-span-2 bg-slate-50 border border-slate-200 rounded-lg px-2 py-1.5 text-xs text-slate-800"
                        />
                        <button
                          type="button"
                          onClick={() => setCustomParams((prev) => prev.filter((_, i) => i !== idx))}
                          className="sm:col-span-1 p-1.5 text-rose-500 hover:bg-rose-50 rounded-lg flex justify-center"
                          title={tr('Remove', 'हटाएं', 'काढून टाका')}
                        >
                          <X className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {errorMsg && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 font-semibold flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
                  <span>{errorMsg}</span>
                </div>
              )}

              <div className="flex justify-end pt-2">
                <button
                  type="submit"
                  disabled={isAnalyzing}
                  className="px-6 py-2.5 bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white font-bold text-xs sm:text-sm rounded-xl shadow-md transition-all flex items-center gap-2"
                >
                  {isAnalyzing ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Sliders className="w-4 h-4" />}
                  <span>{tr('Evaluate Entered Biomarkers', 'दर्ज मानों का मूल्यांकन करें', 'नोंदवलेल्या घटकांचे विश्लेषण करा')}</span>
                </button>
              </div>
            </form>
          )}

          {/* TAB 3: Paste Text Directly */}
          {activeTab === 'paste' && (
            <form onSubmit={handlePastedTextSubmit} className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1">
                    {tr('Report / Scan Type (Optional)', 'रिपोर्ट / स्कैन का प्रकार (वैकल्पिक)', 'अहवाल / स्कॅन प्रकार (ऐच्छिक)')}
                  </label>
                  <select
                    value={pasteModality}
                    onChange={(e) => setPasteModality(e.target.value)}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  >
                    <option value="">{tr('Auto-Detect (Smart AI)', 'स्वचालित पहचान (Smart AI)', 'स्वयंचलित ओळख (Smart AI)')}</option>
                    <option value="blood_test">{tr('Blood Test / Lab Pathology', 'रक्त जांच / पैथोलॉजी', 'रक्त तपासणी / पॅथॉलॉजी')}</option>
                    <option value="xray">{tr('X-Ray / Fracture Report', 'एक्स-रे / फ्रैक्चर रिपोर्ट', 'एक्स-रे / फ्रॅक्चर अहवाल')}</option>
                    <option value="mri">{tr('MRI Scan', 'एमआरआई (MRI)', 'एमआरआय (MRI)')}</option>
                    <option value="ct_scan">{tr('CT Scan', 'सीटी (CT) स्कैन', 'सीटी (CT) स्कॅन')}</option>
                    <option value="ultrasound">{tr('Ultrasound (USG)', 'अल्ट्रासाउंड (सोनोग्राफी)', 'सोनोग्राफी (USG)')}</option>
                    <option value="ecg">{tr('ECG Report', 'ईसीजी (ECG)', 'ईसीजी (ECG)')}</option>
                  </select>
                </div>

                {pasteModality === 'xray' && (
                  <div>
                    <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1">
                      {tr('Body Part / Bone Region (Optional)', 'शरीर का हिस्सा चुनें (वैकल्पिक)', 'शरीराचा भाग निवडा (ऐच्छिक)')}
                    </label>
                    <select
                      value={pasteBonePart}
                      onChange={(e) => setPasteBonePart(e.target.value)}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                    >
                      <option value="">{tr('Auto-Detect from Text', 'टेक्स्ट से स्वचालित पहचान', 'मजकुरावरून स्वयंचलित ओळख')}</option>
                      <option value="thumb">{tr('Thumb', 'अंगूठा', 'अंगठा')}</option>
                      <option value="hand">{tr('Hand / Fingers', 'हाथ / उंगलियां', 'हात / बोटे')}</option>
                      <option value="forearm">{tr('Wrist / Forearm', 'कलाई / अग्रबाहु', 'मनगट / हात')}</option>
                      <option value="arm">{tr('Upper Arm / Shoulder', 'कंधा / बांह', 'खांदा / दंड')}</option>
                      <option value="femur">{tr('Femur / Thigh Bone', 'जांघ की हड्डी', 'मांडीचे हाड')}</option>
                      <option value="knee">{tr('Knee Joint', 'घुटने का जोड़', 'गुडघा')}</option>
                      <option value="lower_leg">{tr('Lower Leg / Shin', 'निचला पैर', 'नडगी / पाय')}</option>
                      <option value="foot">{tr('Foot / Ankle', 'पैर / टखना', 'पाऊल / घोटा')}</option>
                      <option value="spine">{tr('Spine / Vertebrae', 'रीढ़ की हड्डी', 'पाठीचा कणा')}</option>
                    </select>
                  </div>
                )}
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-700 uppercase tracking-wider mb-1">
                  {tr('Paste Lab Report Text / Pathology Summary', 'लैब रिपोर्ट या जांच सारांश टेक्स्ट पेस्ट करें', 'लॅब अहवाल किंवा तपासणी मजकूर येथे पेस्ट करा')}
                </label>
                <textarea
                  rows={6}
                  value={pastedText}
                  onChange={(e) => setPastedText(e.target.value)}
                  placeholder={tr(
                    'Paste text here, for example:\nHemoglobin: 11.2 g/dL\nFasting Blood Sugar: 165 mg/dL\nSerum Creatinine: 2.1 mg/dL\nSerum Calcium: 7.4 mg/dL\nSGPT / ALT: 75 U/L',
                    'यहाँ रिपोर्ट टेक्स्ट पेस्ट करें, उदाहरण:\nHemoglobin: 11.2 g/dL\nFasting Blood Sugar: 165 mg/dL\nSerum Creatinine: 2.1 mg/dL\nSerum Calcium: 7.4 mg/dL',
                    'येथे अहवाल मजकूर पेस्ट करा, उदाहरण:\nHemoglobin: 11.2 g/dL\nFasting Blood Sugar: 165 mg/dL\nSerum Creatinine: 2.1 mg/dL\nSerum Calcium: 7.4 mg/dL'
                  )}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl p-3 text-xs sm:text-sm focus:outline-none focus:ring-2 focus:ring-teal-500 text-slate-800 font-mono"
                />
              </div>

              {errorMsg && (
                <div className="p-3 bg-rose-50 border border-rose-200 rounded-xl text-xs text-rose-700 font-semibold flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 text-rose-600" />
                  <span>{errorMsg}</span>
                </div>
              )}

              <div className="flex justify-end pt-1">
                <button
                  type="submit"
                  disabled={isAnalyzing || !pastedText.trim()}
                  className="px-6 py-2.5 bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white font-bold text-xs sm:text-sm rounded-xl shadow-md transition-all flex items-center gap-2"
                >
                  {isAnalyzing ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Clipboard className="w-4 h-4" />}
                  <span>{tr('Parse & Analyze Pasted Text', 'पेस्ट किए टेक्स्ट का विश्लेषण करें', 'पेस्ट केलेल्या मजकुराचे विश्लेषण करा')}</span>
                </button>
              </div>
            </form>
          )}
        </div>

        {/* NATURAL EMPTY STATE (When no report is uploaded yet) */}
        {!analysisResult && !isAnalyzing && (
          <div className="bg-white rounded-3xl p-10 border border-slate-200 text-center space-y-4 shadow-xs">
            <div className="w-16 h-16 rounded-3xl bg-teal-50 border border-teal-100 flex items-center justify-center mx-auto text-teal-600">
              <FileCheck className="w-8 h-8" />
            </div>
            <div className="max-w-md mx-auto space-y-1.5">
              <h3 className="text-lg font-black text-slate-900">
                {tr('Ready for Clinical Analysis', 'मेडिकल रिपोर्ट विश्लेषण के लिए तैयार', 'वैद्यकीय अहवाल विश्लेषणासाठी तयार')}
              </h3>
              <p className="text-xs sm:text-sm text-slate-500 leading-relaxed">
                {tr(
                  'Upload your medical report above or enter your lab values. Our system will extract biomarkers, evaluate reference ranges, and instantly localize any health issues on the interactive 3D anatomical body.',
                  'ऊपर अपनी मेडिकल रिपोर्ट, एक्स-रे या लैब मान अपलोड करें। हमारा सिस्टम जांच का विश्लेषण कर 3D शरीर मॉडल में प्रभावित अंग और सही डॉक्टर का सुझाव दिखाएगा।',
                  'वर तुमचा वैद्यकीय अहवाल, एक्स-रे किंवा रक्त तपासणी मूल्ये अपलोड करा. आमची प्रणाली तपासणीचे विश्लेषण करून 3D शरीर मॉडेलवर प्रभावित भाग आणि तज्ज्ञ डॉक्टर सुचवेल.'
                )}
              </p>
            </div>
          </div>
        )}

        {/* ANALYSIS RESULTS & 3D ANATOMICAL PROBLEM LOCALIZATION */}
        {analysisResult && (
          <div id="analysis-results-section" className="space-y-6 animate-in fade-in duration-300">
            
            {/* Document Metadata & Safety Verification Strip */}
            <div className="bg-white border border-slate-200 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3 text-xs shadow-xs">
              <div className="flex flex-wrap items-center gap-2.5">
                {analysisResult.file_info?.filename && (
                  <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-slate-100 text-slate-800 font-bold">
                    <FileText className="w-3.5 h-3.5 text-teal-600" />
                    <span className="truncate max-w-[200px]">{analysisResult.file_info.filename}</span>
                  </span>
                )}
                {analysisResult.file_info?.format && (
                  <span className="px-2.5 py-1 rounded-lg bg-sky-50 text-sky-800 border border-sky-200 font-bold">
                    {analysisResult.file_info.format}
                    {analysisResult.file_info.page_count > 1 ? ` • ${analysisResult.file_info.pages_processed}/${analysisResult.file_info.page_count} pages` : ''}
                  </span>
                )}
                <span className="px-2.5 py-1 rounded-lg bg-teal-50 text-teal-800 border border-teal-200 font-bold">
                  {tr('Category:', 'श्रेणी:', 'प्रकार:')} {analysisResult.modality_display || analysisResult.modality}
                </span>
                {(analysisResult.anatomical_region && analysisResult.anatomical_region !== 'uncertain') ? (
                  <span className="px-2.5 py-1 rounded-lg bg-indigo-50 text-indigo-800 border border-indigo-200 font-bold">
                    {tr('Region:', 'अंग:', 'भाग:')} {analysisResult.organ_display || analysisResult.anatomical_region}
                  </span>
                ) : (analysisResult.organ_display && (
                  <span className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 border border-slate-200 font-bold">
                    {analysisResult.organ_display}
                  </span>
                ))}
                {analysisResult.vision_analysis?.status === 'ok' && (
                  <span className="px-2.5 py-1 rounded-lg bg-violet-50 text-violet-900 border border-violet-200 font-bold">
                    Gemini Vision: {Math.round((analysisResult.vision_analysis.confidence || 0) * 100)}% • {analysisResult.vision_analysis.image_quality}
                  </span>
                )}
                {analysisResult.image_interpretation && analysisResult.image_interpretation.status !== 'ok' && (
                  <span className="px-2.5 py-1 rounded-lg bg-rose-50 text-rose-800 border border-rose-200 font-bold">
                    {tr('Vision:', 'विज़न:', 'व्हिजन:')} {analysisResult.image_interpretation.status}
                  </span>
                )}
              </div>
              {analysisResult.upload_elapsed_sec && (
                <span className="text-[11px] bg-teal-50 text-teal-800 px-2.5 py-1 rounded-full font-bold">
                  ⚡ {analysisResult.upload_elapsed_sec}s
                </span>
              )}
            </div>

            {/* Uncertainty, Safety & Model Limitation Warning */}
            {(analysisResult.uncertainty_and_safety?.radiologist_review_required ||
              analysisResult.uncertainty_and_safety?.model_limitation ||
              analysisResult.validation?.status === 'failed_blocked' ||
              analysisResult.validation?.status === 'passed_with_warnings' ||
              (analysisResult.severity || '').toLowerCase().includes('verification')) && (
              <div className="bg-amber-50 border border-amber-300 rounded-2xl p-4 flex items-start gap-3 text-xs text-amber-950 shadow-xs">
                <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <p className="font-black uppercase tracking-wider text-amber-900">
                    {tr('Clinical Safety & Uncertainty Notice', 'चिकित्सा सुरक्षा एवं अनिश्चितता सूचना', 'वैद्यकीय सुरक्षा आणि मर्यादा सूचना')}
                  </p>
                  {analysisResult.uncertainty_and_safety?.model_limitation && (
                    <p className="font-medium leading-relaxed">{analysisResult.uncertainty_and_safety.model_limitation}</p>
                  )}
                  {Array.isArray(analysisResult.validation?.warnings) && analysisResult.validation.warnings.map((w, idx) => (
                    <p key={idx} className="font-semibold text-amber-900">&bull; {w}</p>
                  ))}
                  {Array.isArray(analysisResult.ai_interpretation?.uncertain_findings) && analysisResult.ai_interpretation.uncertain_findings.map((u, idx) => (
                    <p key={`u-${idx}`} className="text-amber-800">&bull; {u}</p>
                  ))}
                </div>
              </div>
            )}

            {/* Automatic Extraction Success Banner */}
            {analysisResult.parameters && analysisResult.parameters.length > 0 && (
              <div className="bg-emerald-50 border border-emerald-200 rounded-2xl p-4 flex items-center justify-between flex-wrap gap-2 text-xs text-emerald-900 font-semibold shadow-xs">
                <div className="flex items-center gap-2.5">
                  <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" />
                  <span>
                    {language === 'mr'
                      ? `रिपोर्टमधून ${analysisResult.parameters.length} महत्त्वाचे तपासणी घटक यशस्वीरीत्या वाचले गेले!`
                      : language === 'hi'
                      ? `रिपोर्ट से ${analysisResult.parameters.length} महत्वपूर्ण जांच घटक सफलतापूर्वक पढ़े गए!`
                      : `Successfully extracted ${analysisResult.parameters.length} clinical biomarkers directly from your uploaded report!`}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  {analysisResult.upload_elapsed_sec && (
                    <span className="text-[11px] bg-teal-100 text-teal-800 px-2.5 py-0.5 rounded-full font-bold flex items-center gap-1">
                      ⚡ {analysisResult.upload_elapsed_sec}s
                    </span>
                  )}
                  <span className="text-[11px] bg-emerald-100 text-emerald-800 px-2.5 py-0.5 rounded-full font-bold">
                    {localizedReport?.modality_display || tr('High-Speed Neural OCR', 'उच्च गति OCR विश्लेषण', 'जलद OCR विश्लेषण')}
                  </span>
                </div>
              </div>
            )}
            
            {/* Severity & Clinical Care Triage Banner */}
            {(() => {
              const sevLower = (analysisResult.severity || 'Normal').toLowerCase();
              const isCrit = sevLower.includes('critical');
              const isSev = sevLower.includes('severe');
              const isMod = sevLower.includes('moderate');
              const isMild = sevLower.includes('mild');
              const bannerStyles = isCrit
                ? 'bg-rose-50 border-rose-300 text-rose-950'
                : isSev
                ? 'bg-orange-50 border-orange-300 text-orange-950'
                : isMod
                ? 'bg-amber-50 border-amber-300 text-amber-950'
                : isMild
                ? 'bg-sky-50 border-sky-200 text-sky-950'
                : 'bg-emerald-50 border-emerald-200 text-emerald-950';
              const badgeStyles = isCrit
                ? 'bg-rose-600 text-white'
                : isSev
                ? 'bg-orange-600 text-white'
                : isMod
                ? 'bg-amber-500 text-white'
                : isMild
                ? 'bg-sky-600 text-white'
                : 'bg-emerald-600 text-white';
              const careLevel = localizedReport?.care_level || translateTerm(severityTriage?.care_level, language) || (isCrit ? tr('Immediate Emergency & ICU Care', 'तत्काल आपातकालीन एवं ICU देखभाल', 'तात्काळ आणीबाणी व ICU उपचार') : isSev ? tr('Urgent Senior Specialist Care', 'तत्काल वरिष्ठ विशेषज्ञ परामर्श', 'तातडीचा तज्ज्ञ डॉक्टर सल्ला') : isMod ? tr('Scheduled Specialist Evaluation', 'निर्धारित विशेषज्ञ जांच', 'नियोजित तज्ज्ञ तपासणी') : isMild ? tr('Primary Care & Lifestyle Management', 'प्राथमिक देखभाल व जीवनशैली सुधार', 'प्राथमिक उपचार व जीवनशैली बदल') : tr('Preventive Wellness & Routine Check-up', 'निवारक स्वास्थ्य व नियमित जांच', 'प्रतिबंधात्मक आरोग्य तपासणी'));
              const consultWindow = localizedReport?.consultation_window || translateTerm(severityTriage?.consultation_window, language) || localizedReport?.urgency;

              return (
                <div className={`rounded-3xl p-5 border shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4 ${bannerStyles}`}>
                  <div className="flex items-start gap-3.5">
                    <div className={`w-11 h-11 rounded-2xl flex items-center justify-center shrink-0 shadow-xs ${badgeStyles}`}>
                      {isCrit || isSev ? <ShieldAlert className="w-5 h-5" /> : <Stethoscope className="w-5 h-5" />}
                    </div>
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className={`text-[10px] font-black uppercase tracking-wider px-2.5 py-0.5 rounded-full ${badgeStyles}`}>
                          {tr('Disease Severity:', 'रोग की गंभीरता:', 'आजाराची तीव्रता:')} {translateTerm(analysisResult.severity || 'Normal', language)}
                        </span>
                        <span className="text-xs font-extrabold opacity-85">
                          {careLevel}
                        </span>
                      </div>
                      <p className="text-xs sm:text-sm font-bold">
                        {tr('Suggested Doctor:', 'सुझाए गए विशेषज्ञ:', 'शिफारस केलेले तज्ज्ञ डॉक्टर:')} {localizedReport?.specialist_recommended || translateTerm(analysisResult.specialist_recommended || 'General Physician', language)}
                      </p>
                      {consultWindow && (
                        <p className="text-xs opacity-85 font-medium">
                          {consultWindow}
                        </p>
                      )}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 shrink-0">
                    {isCrit && (
                      <a
                        href="tel:108"
                        className="px-4 py-2.5 rounded-2xl bg-rose-600 hover:bg-rose-700 text-white font-black text-xs flex items-center gap-1.5 shadow-md"
                      >
                        <Phone className="w-4 h-4" />
                        <span>{tr('Call 108 Emergency', '108 आपातकालीन कॉल', '१०८ आणीबाणी कॉल')}</span>
                      </a>
                    )}
                    <button
                      type="button"
                      onClick={() => document.getElementById('anatomy-3d-section')?.scrollIntoView({ behavior: 'smooth' })}
                      className="px-4 py-2.5 rounded-2xl bg-slate-900 hover:bg-slate-800 text-white font-bold text-xs flex items-center gap-1.5 shadow-xs transition-all"
                    >
                      <span>{activeOrganInfo.icon}</span>
                      <span>{tr(`Inspect ${activeOrganInfo.en.split(' ')[0]} Issues in 3D`, `3D में ${activeOrganInfo[language] || activeOrganInfo.en} देखें`, `3D मध्ये ${activeOrganInfo[language] || activeOrganInfo.en} पहा`)}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => document.getElementById('suggested-doctors-section')?.scrollIntoView({ behavior: 'smooth' })}
                      className="px-4 py-2.5 rounded-2xl bg-white/90 hover:bg-white text-slate-900 border border-slate-200 font-bold text-xs flex items-center gap-1.5 shadow-xs transition-all"
                    >
                      <Stethoscope className="w-3.5 h-3.5 text-teal-600" />
                      <span>{tr(`View Suggested Doctors (${suggestedDoctors.length || 'Match'})`, `सुझाए गए डॉक्टर देखें (${suggestedDoctors.length || 'Match'})`, `शिफारस डॉक्टर पहा (${suggestedDoctors.length || 'Match'})`)}</span>
                    </button>
                  </div>
                </div>
              );
            })()}

            {/* Executive Health Index & Plain Language Summary */}
            <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm">
              <div className="grid grid-cols-1 md:grid-cols-12 gap-6 items-center">
                
                {/* Circular Score Gauge */}
                <div className="md:col-span-4 flex flex-col items-center justify-center p-4 bg-slate-50 rounded-2xl border border-slate-100 text-center">
                  <div className="relative w-28 h-28 flex items-center justify-center">
                    <svg className="w-full h-full transform -rotate-90" viewBox="0 0 36 36">
                      <path
                        className="text-slate-200"
                        strokeWidth="3.2"
                        stroke="currentColor"
                        fill="none"
                        d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                      />
                      <path
                        className={healthScore >= 80 ? 'text-emerald-500' : healthScore >= 60 ? 'text-amber-500' : 'text-rose-500'}
                        strokeDasharray={`${healthScore}, 100`}
                        strokeWidth="3.2"
                        strokeLinecap="round"
                        stroke="currentColor"
                        fill="none"
                        d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                      />
                    </svg>
                    <div className="absolute flex flex-col items-center">
                      <span className="text-2xl font-black text-slate-900">{healthScore}</span>
                      <span className="text-[9px] font-bold uppercase text-slate-500">{tr('Health Index', 'स्वास्थ्य स्कोर', 'आरोग्य निर्देशांक')}</span>
                    </div>
                  </div>
                  <div className="mt-2">
                    <span className={`text-[11px] font-black uppercase px-2.5 py-0.5 rounded-full ${
                      healthScore >= 80 ? 'bg-emerald-100 text-emerald-800' : healthScore >= 60 ? 'bg-amber-100 text-amber-800' : 'bg-rose-100 text-rose-800'
                    }`}>
                      {healthScore >= 80
                        ? tr('Optimal Status', 'सामान्य स्थिति', 'उत्तम स्थिती')
                        : healthScore >= 60
                        ? tr('Moderate Variance', 'मध्यम विचलन', 'मध्यम बदल')
                        : tr('Action Recommended', 'चिकित्सा परामर्श आवश्यक', 'डॉक्टर सल्ला आवश्यक')}
                    </span>
                  </div>
                </div>

                {/* Multilingual Plain-Language Explanation */}
                <div className="md:col-span-8 space-y-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="inline-flex items-center gap-1.5 text-xs font-bold text-teal-800 bg-teal-50 px-2.5 py-1 rounded-full">
                        <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                        <span>{language === 'mr' ? 'आरोग्य अहवाल सारांश' : language === 'hi' ? 'स्वास्थ्य सारांश' : 'Executive Clinical Summary'}</span>
                      </div>
                      {(analysisResult.modality_display || analysisResult.modality) && (
                        <span className="text-[11px] font-bold uppercase tracking-wide px-2.5 py-1 rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                          {translateTerm(analysisResult.modality_display || analysisResult.modality, language)}
                        </span>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={toggleTTS}
                      className="flex items-center gap-1 text-xs font-bold text-teal-700 hover:text-teal-800 bg-teal-50 px-2.5 py-1 rounded-xl transition-all"
                    >
                      {isSpeaking ? <VolumeX className="w-3.5 h-3.5 text-rose-600" /> : <Volume2 className="w-3.5 h-3.5" />}
                      <span>{isSpeaking ? tr('Stop Audio', 'ऑडियो रोकें', 'आवाज थांबवा') : tr('Listen in Audio', 'ऑडियो में सुनें', 'आवाजात ऐका')}</span>
                    </button>
                  </div>

                  <h2 className="text-xl font-black text-slate-900">{localizedReport?.condition_name || translateTerm(analysisResult.title, language) || analysisResult.condition_name}</h2>

                  {/* Plain-Language Bodily Analogy & Mechanism */}
                  {analysisResult?.comprehensive_explanation?.[language]?.organ_analogy || analysisResult?.comprehensive_explanation?.en?.organ_analogy ? (
                    (() => {
                      const comp = analysisResult.comprehensive_explanation[language] || analysisResult.comprehensive_explanation.en;
                      return (
                        <div className="space-y-3">
                          <div className="p-4 rounded-2xl bg-amber-50/70 border border-amber-200/90 space-y-1.5">
                            <div className="flex items-center gap-2 text-xs font-black uppercase tracking-wider text-amber-900">
                              <span>💡</span>
                              <span>{language === 'mr' ? 'हा अवयव शरीरात कसा कार्य करतो (सोपे उदाहरण)' : language === 'hi' ? 'यह अंग सामान्य रूप से कैसे काम करता है (शारीरिक उदाहरण)' : 'How This Organ Normally Works (Bodily Analogy)'}</span>
                            </div>
                            <p className="text-xs sm:text-sm text-amber-950 leading-relaxed font-medium">
                              {comp.organ_analogy}
                            </p>
                          </div>

                          <div className="p-4 rounded-2xl bg-teal-50/70 border border-teal-200/90 space-y-1.5">
                            <div className="flex items-center gap-2 text-xs font-black uppercase tracking-wider text-teal-900">
                              <span>🔬</span>
                              <span>{language === 'mr' ? 'तुमच्या शरीरात नेमके काय घडले' : language === 'hi' ? 'आपके शरीर में क्या हुआ है' : 'Detailed Per-Test & Clinical Findings'}</span>
                            </div>
                            <p className="text-xs sm:text-sm text-teal-950 leading-relaxed font-medium whitespace-pre-line">
                              {comp.what_happened}
                            </p>
                          </div>
                        </div>
                      );
                    })()
                  ) : (
                    <div className="text-xs sm:text-sm text-slate-700 leading-relaxed font-medium bg-teal-50/50 p-4 rounded-2xl border border-teal-100 whitespace-pre-line">
                      {stripMarkdownMarkers(
                        typeof analysisResult.simple_explanation === 'object' && analysisResult.simple_explanation !== null
                          ? (analysisResult.simple_explanation[language] || analysisResult.simple_explanation.en)
                          : (analysisResult.multilingual_summary?.[language] || analysisResult.multilingual_summary?.en || analysisResult.simple_explanation || 'Biomarkers evaluated successfully.')
                      )}
                    </div>
                  )}

                  {(() => {
                    const allP = analysisResult.parameters || [];
                    const nNorm = analysisResult.extracted_report_data?.counts?.normal ?? allP.filter(p => isParamNormal(p)).length;
                    const nAbn = analysisResult.extracted_report_data?.counts?.abnormal ?? allP.filter(p => isParamAbnormal(p)).length;
                    const nVerif = analysisResult.extracted_report_data?.counts?.verification_needed ?? allP.filter(p => isParamVerification(p)).length;
                    return (
                      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 pt-1">
                        <span>{tr('Total Tests:', 'कुल जांच:', 'एकूण चाचण्या:')} <strong>{allP.length}</strong></span>
                        <span>&bull;</span>
                        <span className="text-emerald-700 font-bold">
                          {tr('Normal:', 'सामान्य:', 'सामान्य:')} {nNorm}
                        </span>
                        <span>&bull;</span>
                        <span className="text-rose-700 font-bold">
                          {tr('Abnormal / Flagged:', 'असामान्य (High/Low):', 'असामान्य (High/Low):')} {nAbn}
                        </span>
                        {nVerif > 0 && (
                          <>
                            <span>&bull;</span>
                            <span className="text-amber-700 font-bold">
                              {tr('Manual Verification:', 'सत्यापन आवश्यक:', 'पडताळणी आवश्यक:')} {nVerif}
                            </span>
                          </>
                        )}
                      </div>
                    );
                  })()}

                  {/* Extracted Report Metadata vs AI Label Separation */}
                  {((analysisResult.extracted_report_data?.metadata &&
                    Object.values(analysisResult.extracted_report_data.metadata).some(Boolean)) ||
                    analysisResult.extracted_report_data?.important_points?.length > 0 ||
                    analysisResult.extracted_report_data?.impressions_in_report?.length > 0) ? (
                    <div className="mt-2 p-3.5 rounded-2xl bg-slate-50 border border-slate-200 space-y-1.5 text-xs">
                      <p className="font-black uppercase tracking-wider text-slate-700 text-[10px]">
                        {tr('Extracted Original Report Information & Important Points', 'मूल रिपोर्ट से प्राप्त विवरण एवं महत्वपूर्ण बिंदु', 'मूळ अहवालातील माहिती व महत्त्वाचे मुद्दे')}
                      </p>
                      <div className="flex flex-wrap gap-x-4 gap-y-1 text-slate-700">
                        {(analysisResult.extracted_report_data?.metadata?.laboratory_or_hospital || analysisResult.extracted_report_data?.metadata?.lab_name) && (
                          <span><strong>Lab:</strong> {analysisResult.extracted_report_data.metadata.laboratory_or_hospital || analysisResult.extracted_report_data.metadata.lab_name}</span>
                        )}
                        {(analysisResult.extracted_report_data?.metadata?.examination_date || analysisResult.extracted_report_data?.metadata?.exam_date) && (
                          <span><strong>Date:</strong> {analysisResult.extracted_report_data.metadata.examination_date || analysisResult.extracted_report_data.metadata.exam_date}</span>
                        )}
                        {analysisResult.extracted_report_data?.metadata?.patient_name && (
                          <span><strong>Patient:</strong> {analysisResult.extracted_report_data.metadata.patient_name}</span>
                        )}
                      </div>
                      {(analysisResult.extracted_report_data?.important_points?.length
                        ? analysisResult.extracted_report_data.important_points
                        : (analysisResult.extracted_report_data?.impressions_in_report || [])
                      ).map((imp, idx) => (
                        <p key={idx} className="text-slate-800 font-medium leading-relaxed">
                          &bull; {imp}
                        </p>
                      ))}
                    </div>
                  ) : null}

                  <p className="text-[11px] font-semibold text-slate-500">
                    🤖 {analysisResult.ai_interpretation?.label || tr('AI-generated educational interpretation — requires qualified physician confirmation.', 'AI द्वारा शैक्षिक व्याख्या — डॉक्टर से पुष्टि आवश्यक।', 'AI शैक्षणिक विश्लेषण — डॉक्टरांकडून खात्री करणे आवश्यक.')}
                  </p>
                </div>
              </div>
            </div>

            {/* 3D ANATOMICAL PROBLEM LOCALIZATION & TWIN CANVAS */}
            <div id="anatomy-3d-section" className="bg-gradient-to-r from-slate-900 via-slate-950 to-slate-900 rounded-3xl p-6 text-white border border-slate-800 shadow-2xl space-y-4">
              
              {/* Problem Localization Header Bar */}
              <div className="bg-slate-900/90 border border-slate-700/80 rounded-2xl p-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    {organHasIssue ? (
                      <span className="px-2.5 py-0.5 rounded-full bg-rose-500/20 border border-rose-500/40 text-rose-400 text-[10px] font-black uppercase tracking-wider flex items-center gap-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-rose-400 animate-ping"></span>
                        {tr('Exact Body Part Localized', 'सटीक प्रभावित अंग चिह्नित', 'प्रभावित अवयव निश्चित केला')}
                      </span>
                    ) : (
                      <span className="px-2.5 py-0.5 rounded-full bg-emerald-500/20 border border-emerald-500/40 text-emerald-300 text-[10px] font-black uppercase tracking-wider flex items-center gap-1">
                        <span className="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>
                        {tr('Healthy Organ View', 'स्वस्थ अंग दृश्य', 'निरोगी अवयव स्थिती')}
                      </span>
                    )}
                    <span className="text-xs text-slate-400 font-bold">{tr('3D Medical Twin', '3D मेडिकल मॉडल', '3D वैद्यकीय मॉडेल')}</span>
                  </div>

                  <div className="flex items-center gap-2 pt-1">
                    <span className="text-2xl">{activeOrganInfo.icon}</span>
                    <h3 className="text-lg font-black text-white">
                      {primaryOrgan === 'bones' && activePathologyData.bone_part && (localizedReport?.organ_display || analysisResult.organ_display)
                        ? `${activeOrganInfo[language] || activeOrganInfo.en} — ${localizedReport?.organ_display || analysisResult.organ_display}`
                        : (activeOrganInfo[language] || activeOrganInfo.en)}
                    </h3>
                    <span className={`text-[10px] px-2 py-0.5 rounded-full font-black uppercase ${
                      organSeverity === 'Critical' ? 'bg-rose-600 text-white animate-pulse' :
                      organSeverity === 'Severe' ? 'bg-orange-600 text-white' :
                      organSeverity === 'Moderate' ? 'bg-amber-500 text-slate-950' :
                      organSeverity === 'Mild' ? 'bg-sky-600 text-white' : 'bg-emerald-600 text-white'
                    }`}>
                      {translateTerm(organSeverity, language)}
                    </span>
                  </div>

                  {/* Exactly WHAT issues happened in this organ */}
                  {organAbnormalParams.length > 0 ? (
                    <div className="pt-2 space-y-2">
                      <p className="text-[11px] uppercase tracking-wider text-rose-300 font-black">
                        {tr(`Issues Detected in ${activeOrganInfo.en}:`, `${activeOrganInfo.hi} में पाई गई समस्याएं:`, `${activeOrganInfo.mr} मधील आढळलेल्या समस्या:`)}
                      </p>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-w-3xl">
                        {organAbnormalParams.map((p, i) => (
                          <div key={i} className="bg-slate-950/80 border border-rose-500/40 rounded-xl px-3 py-2 flex items-center justify-between gap-2">
                            <div className="min-w-0">
                              <p className="text-xs font-bold text-white truncate">{p.name}</p>
                              <p className="text-[10px] text-slate-400">{tr('Safe Range:', 'सामान्य सीमा:', 'सामान्य मर्यादा:')} {p.reference_range}</p>
                            </div>
                            <div className="text-right shrink-0">
                              <span className="text-xs font-black text-amber-300">{p.value} {p.unit}</span>
                              <span className={`block text-[10px] font-black uppercase ${p.status === 'High' ? 'text-rose-400' : 'text-amber-400'}`}>
                                {translateTerm(p.status, language)}
                              </span>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ) : organDetails.length > 0 ? (
                    <div className="pt-2 space-y-1.5 max-w-2xl">
                      <p className="text-[11px] uppercase tracking-wider text-amber-300 font-black">
                        {tr(`Clinical Findings in ${activeOrganInfo.en}:`, `${activeOrganInfo.hi} के मुख्य निष्कर्ष:`, `${activeOrganInfo.mr} मधील मुख्य निष्कर्ष:`)}
                      </p>
                      {organDetails.map((d, i) => (
                        <p key={i} className="text-xs text-slate-200 leading-relaxed">
                          &bull; <strong className="text-amber-300">{d.region}:</strong> {d.finding}
                        </p>
                      ))}
                    </div>
                  ) : (
                    <p className="text-xs text-emerald-300 font-medium pt-1 max-w-2xl leading-relaxed">
                      <strong>{tr('Status:', 'स्थिति:', 'स्थिती:')} </strong>
                      {organSpecificCondition}
                    </p>
                  )}
                </div>

                {/* Multiple Affected Organs Switcher */}
                {distinctAffectedOrgans.length > 0 && (
                  <div className="shrink-0 space-y-1.5">
                    <p className="text-[10px] uppercase font-bold text-slate-400">
                      {distinctAffectedOrgans.length > 1
                        ? tr('Switch Affected Organ in 3D:', '3D में प्रभावित अंग बदलें:', '3D मध्ये प्रभावित अवयव बदला:')
                        : tr('Affected Organ Focused in 3D:', '3D में केंद्रित प्रभावित अंग:', '3D मध्ये केंद्रित प्रभावित अवयव:')}
                    </p>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {distinctAffectedOrgans.map(org => {
                        const info = organNamesMap[org] || { icon: '🫀', en: org };
                        return (
                          <button
                            key={org}
                            type="button"
                            onClick={() => handleInspectOrganIn3D(org)}
                            className={`px-2.5 py-1 rounded-xl text-xs font-bold transition-all flex items-center gap-1 ${
                              primaryOrgan === org ? 'bg-rose-500 text-white ring-2 ring-rose-300 shadow-md' : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                            }`}
                          >
                            <span>{info.icon}</span>
                            <span>{info[language] || info.en}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>

              {/* View Mode Tabs (Core Anatomy 3D vs Surgical Procedure) */}
              <div className="flex items-center justify-between flex-wrap gap-2 pt-2">
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={() => setVisualizerType('organs')}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                      visualizerType === 'organs' ? 'bg-teal-600 text-white' : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    {tr('Core Anatomy 3D', 'मुख्य 3D शरीर रचना', 'मुख्य 3D शरीर रचना')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setVisualizerType('procedure')}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                      visualizerType === 'procedure' ? 'bg-teal-600 text-white' : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    {tr('Surgical Procedure 3D', 'सर्जिकल प्रक्रिया 3D', 'शस्त्रक्रिया व प्रक्रिया 3D')}
                  </button>
                </div>

                <span className="text-[11px] text-slate-400 font-medium">
                  {tr(
                    'Use mouse/touch to rotate 360°, scroll to zoom, click organs or bones to inspect.',
                    '360° घुमाने के लिए ड्रैग करें, ज़ूम के लिए स्क्रॉल करें, जांच के लिए अंग या हड्डी पर क्लिक करें।',
                    '360° फिरवण्यासाठी ड्रॅग करा, झूम करण्यासाठी स्क्रोल करा, तपासण्यासाठी अवयव किंवा हाडावर क्लिक करा.'
                  )}
                </span>
              </div>

              {/* 3D Canvas Rendering */}
              {visualizerType === 'organs' ? (
                <Anatomy3DCanvas
                  selectedOrgan={highlightedOrgan}
                  onSelectOrgan={(organ) => setHighlightedOrgan(organ)}
                  onSelectBonePart={(bonePartId, boneDisplay) => {
                    setHighlightedOrgan('bones');
                    setAnalysisResult((prev) => {
                      if (!prev) return prev;
                      const isBoneReport = prev.modality === 'xray' || prev.affected_organ === 'bones';
                      return isBoneReport
                        ? {
                            ...prev,
                            bone_part: bonePartId,
                            organ_display: boneDisplay,
                            condition_name: `Bone Fracture (${boneDisplay})`
                          }
                        : {
                            ...prev,
                            bone_part: bonePartId,
                            organ_display: boneDisplay
                          };
                    });
                  }}
                  pathologyData={activePathologyData}
                  onFindDoctor={() => document.getElementById('suggested-doctors-section')?.scrollIntoView({ behavior: 'smooth' })}
                />
              ) : (
                <MedicalRecord3DVisualizer
                  patientRecord={analysisResult}
                  activeProcedure={getRecommendedProcedure(analysisResult)}
                />
              )}
            </div>

            {/* Biomarker Status + Category Filter Tabs */}
            {analysisResult.parameters && analysisResult.parameters.length > 0 && (
              <>
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-1.5 bg-white p-2.5 rounded-2xl border border-slate-200 shadow-xs">
                {[
                  { id: 'all', label: `${tr('All Results', 'सभी परिणाम', 'सर्व निकाल')} (${analysisResult.parameters.length})` },
                  { id: 'abnormal', label: `${tr('Abnormal / High / Low', 'असामान्य (High/Low)', 'असामान्य (High/Low)')} (${analysisResult.parameters.filter(p => isParamAbnormal(p)).length})` },
                  { id: 'normal', label: `${tr('Normal', 'सामान्य', 'सामान्य')} (${analysisResult.parameters.filter(p => isParamNormal(p)).length})` },
                  ...(analysisResult.parameters.some(p => isParamVerification(p))
                    ? [{ id: 'verification', label: `${tr('Verification Needed', 'सत्यापन आवश्यक', 'पडताळणी आवश्यक')} (${analysisResult.parameters.filter(p => isParamVerification(p)).length})` }]
                    : [])
                ].map(stTab => (
                  <button
                    key={stTab.id}
                    type="button"
                    onClick={() => setSelectedStatusFilter(stTab.id)}
                    className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                      selectedStatusFilter === stTab.id
                        ? (stTab.id === 'abnormal' ? 'bg-rose-600 text-white shadow-xs' : stTab.id === 'normal' ? 'bg-emerald-600 text-white shadow-xs' : 'bg-slate-900 text-white shadow-xs')
                        : 'text-slate-600 hover:bg-slate-100'
                    }`}
                  >
                    {stTab.label}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap items-center gap-1.5 bg-white p-2.5 rounded-2xl border border-slate-200 shadow-xs">
              {[
                { id: 'all', label: tr('All Biomarkers', 'सभी घटक', 'सर्व घटक') },
                { id: 'bones', label: tr('🦴 Bone & Minerals', '🦴 हड्डी व खनिज', '🦴 हाडे व खनिजे') },
                { id: 'cbc', label: tr('🩸 CBC & Blood', '🩸 रक्त व हीमोग्लोबिन', '🩸 रक्त व हिमोग्लोबिन') },
                { id: 'diabetes', label: tr('🍬 Diabetes & Sugar', '🍬 डायबिटीज व शुगर', '🍬 मधुमेह व साखर') },
                { id: 'lipids', label: tr('❤️ Heart & Lipids', '❤️ हृदय व कोलेस्ट्रॉल', '❤️ हृदय व कोलेस्टेरॉल') },
                { id: 'kidney', label: tr('🟣 Kidneys (KFT)', '🟣 किडनी (KFT)', '🟣 मूत्रपिंड (KFT)') },
                { id: 'liver', label: tr('🟤 Liver (LFT)', '🟤 लिवर (LFT)', '🟤 यकृत (LFT)') },
                { id: 'thyroid', label: tr('🧠 Thyroid & Neuro', '🧠 थायरॉइड व मस्तिष्क', '🧠 थायरॉईड व मेंदू') }
              ].map(cat => (
                <button
                  key={cat.id}
                  type="button"
                  onClick={() => setSelectedCategory(cat.id)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all ${
                    selectedCategory === cat.id
                      ? 'bg-teal-600 text-white shadow-xs'
                      : 'text-slate-600 hover:bg-slate-100'
                  }`}
                >
                  {cat.label}
                </button>
              ))}
              </div>
            </div>

            {/* Extracted Laboratory Results Table + Biomarkers Grid */}
            <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
                <h3 className="font-black text-base text-slate-900">
                  {language === 'mr' ? 'तपासणी केलेले घटक व मूल्ये' : language === 'hi' ? 'जांच किए गए पैरामीटर्स एवं सीमा' : 'Extracted Laboratory Results & Visual Reference Intervals'}
                </h3>
                <span className="text-xs font-semibold text-slate-500">
                  {filteredParameters.length} {tr('extracted items', 'निकाले गए मान', 'तपासलेले घटक')}
                </span>
              </div>

              {filteredParameters.some(p => p.needs_verification || String(p.status || '').toLowerCase().includes('verification')) && (
                <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-amber-900 text-xs flex items-start gap-2.5">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                  <div>
                    <span className="font-bold block">
                      {tr('Manual Verification Recommended for Highlighted Rows', 'चिह्नित मानों का मैन्युअल सत्यापन आवश्यक है', 'चिन्हांकित मूल्यांची प्रत्यक्ष पडताळणी आवश्यक आहे')}
                    </span>
                    <span>
                      {tr(
                        'One or more results had unreadable/non-numeric values or lacked a reference range and abnormality label in the source report. Please verify directly against your original lab report.',
                        'एक या अधिक परीक्षणों का मान स्पष्ट नहीं है या मूल रिपोर्ट में संदर्भ सीमा/स्थिति दर्ज नहीं है। कृपया मूल रिपोर्ट से मिलान करें।',
                        'एक किंवा अधिक चाचण्यांचे मूल्य अस्पष्ट आहे किंवा मूळ अहवालात संदर्भ मर्यादा/स्थिती दिलेली नाही. कृपया मूळ अहवालाशी पडताळणी करा.'
                      )}
                    </span>
                  </div>
                </div>
              )}

              {/* Structured Extracted Results Table */}
              <div className="overflow-x-auto rounded-2xl border border-slate-200">
                <table className="w-full text-left text-xs sm:text-sm border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-600 font-bold uppercase text-[11px] tracking-wide">
                      <th className="py-3 px-3.5">{tr('Test Name', 'जांच का नाम', 'चाचणीचे नाव')}</th>
                      <th className="py-3 px-3.5">{tr('Value', 'मान', 'मूल्य')}</th>
                      <th className="py-3 px-3.5">{tr('Unit', 'इकाई', 'एकक')}</th>
                      <th className="py-3 px-3.5">{tr('Reference Range', 'सामान्य सीमा', 'संदर्भ मर्यादा')}</th>
                      <th className="py-3 px-3.5">{tr('Report Label / Status', 'रिपोर्ट लेबल / स्थिति', 'अहवाल लेबल / स्थिती')}</th>
                      <th className="py-3 px-3.5">{tr('Clinical Explanation', 'चिकित्सा व्याख्या', 'वैद्यकीय स्पष्टीकरण')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100">
                    {filteredParameters.map((param, idx) => {
                      const statusLower = String(param.status || '').toLowerCase();
                      const isNormal = statusLower === 'normal';
                      const isHigh = statusLower === 'high' || statusLower === 'critical high';
                      const isLow = statusLower === 'low' || statusLower === 'critical low';
                      const isAbnormal = statusLower === 'abnormal';
                      const isVerification = Boolean(param.needs_verification) || statusLower.includes('verification');
                      const displayVal = param.value !== null && param.value !== undefined && param.value !== ''
                        ? param.value
                        : (param.raw_value || tr('Unreadable', 'अपठनीय', 'वाचता येत नाही'));

                      return (
                        <tr key={`row-${idx}`} className={isVerification ? 'bg-amber-50/40' : isHigh || isAbnormal ? 'bg-rose-50/30' : isLow ? 'bg-amber-50/25' : 'hover:bg-slate-50/70'}>
                          <td className="py-2.5 px-3.5 font-bold text-slate-900">
                            {param.name}
                            {param.verification_reason && (
                              <span className="block text-[11px] font-normal text-amber-700 mt-0.5">{param.verification_reason}</span>
                            )}
                          </td>
                          <td className="py-2.5 px-3.5 font-mono font-bold text-slate-800">
                            {displayVal}
                          </td>
                          <td className="py-2.5 px-3.5 text-slate-600">
                            {param.unit || '—'}
                          </td>
                          <td className="py-2.5 px-3.5 text-slate-600 text-xs">
                            {param.reference_range || tr('Not Provided', 'उपलब्ध नहीं', 'दिलेले नाही')}
                          </td>
                          <td className="py-2.5 px-3.5">
                            <span className={`inline-flex items-center gap-1 text-xs font-black px-2.5 py-0.5 rounded-full ${
                              isVerification
                                ? 'bg-slate-200 text-slate-800'
                                : isNormal
                                ? 'bg-emerald-100 text-emerald-800'
                                : isHigh || isAbnormal
                                ? 'bg-rose-100 text-rose-800'
                                : 'bg-amber-100 text-amber-800'
                            }`}>
                              {translateTerm(param.status, language)}
                            </span>
                            {param.report_label && (
                              <span className="block text-[10px] font-semibold text-slate-500 mt-0.5">
                                {tr('Printed:', 'रिपोर्ट पर दर्ज:', 'मूळ लेबल:')} {param.report_label}
                              </span>
                            )}
                          </td>
                          <td className="py-2.5 px-3.5 text-xs text-slate-700 leading-relaxed max-w-xs">
                            {(param.guidance && (param.guidance[language] || param.guidance.en)) || (param.meaning && (param.meaning[language] || param.meaning.en)) || '—'}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {filteredParameters.map((param, idx) => {
                  const statusLower = String(param.status || '').toLowerCase();
                  const isNormal = statusLower === 'normal';
                  const isHigh = statusLower === 'high' || statusLower === 'critical high';
                  const isLow = statusLower === 'low' || statusLower === 'critical low';
                  const isAbnormal = statusLower === 'abnormal';
                  const isVerification = Boolean(param.needs_verification) || statusLower.includes('verification');

                  const meaningText = param.meaning ? (param.meaning[language] || param.meaning.en) : '';
                  const adviceText = param.guidance ? (param.guidance[language] || param.guidance.en) : '';

                  const displayVal = param.value !== null && param.value !== undefined && param.value !== ''
                    ? param.value
                    : (param.raw_value || tr('Unreadable', 'अपठनीय', 'वाचता येत नाही'));

                  const hasPlottableRange =
                    typeof param.value === 'number' &&
                    !Number.isNaN(param.value) &&
                    typeof param.low_ref === 'number' &&
                    typeof param.high_ref === 'number' &&
                    param.high_ref > param.low_ref;

                  let needlePercent = 50;
                  if (hasPlottableRange) {
                    const min = param.low_ref * 0.7;
                    const max = param.high_ref * 1.3;
                    const range = max - min || 1;
                    const clampedVal = Math.min(Math.max(param.value, min), max);
                    needlePercent = Math.round(((clampedVal - min) / range) * 100);
                  }

                  return (
                    <div
                      key={idx}
                      className={`rounded-2xl p-4.5 border transition-all ${
                        isVerification
                          ? 'bg-slate-50 border-amber-300'
                          : isNormal
                          ? 'bg-slate-50/70 border-slate-200/90'
                          : isHigh || isAbnormal
                          ? 'bg-rose-50/50 border-rose-200'
                          : 'bg-amber-50/50 border-amber-200'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2 mb-2">
                        <div>
                          <h4 className="font-extrabold text-sm text-slate-900">
                            {param.name}
                          </h4>
                          <span className="text-[11px] text-slate-500">
                            {tr('Reference:', 'सामान्य सीमा:', 'संदर्भ मर्यादा:')} {param.reference_range ? `${param.reference_range} ${param.unit || ''}` : tr('Not Provided', 'उपलब्ध नहीं', 'दिलेले नाही')}
                          </span>
                          {param.report_label && (
                            <span className="block text-[10px] font-bold text-sky-700 mt-0.5">
                              {tr('Report Label:', 'रिपोर्ट लेबल:', 'मूळ लेबल:')} {param.report_label}
                            </span>
                          )}
                        </div>

                        {/* Status Badge */}
                        <span className={`inline-flex items-center gap-1 text-xs font-black px-2.5 py-1 rounded-full ${
                          isVerification
                            ? 'bg-slate-200 text-slate-800'
                            : isNormal
                            ? 'bg-emerald-100 text-emerald-800'
                            : isHigh || isAbnormal
                            ? 'bg-rose-100 text-rose-800'
                            : 'bg-amber-100 text-amber-800'
                        }`}>
                          {(isHigh || isAbnormal) && <ArrowUpRight className="w-3.5 h-3.5" />}
                          {isLow && <ArrowDownRight className="w-3.5 h-3.5" />}
                          {isNormal && <CheckCircle2 className="w-3.5 h-3.5" />}
                          {isVerification && <AlertTriangle className="w-3.5 h-3.5" />}
                          <span>{translateTerm(param.status, language)}</span>
                        </span>
                      </div>

                      {/* Detected Value & 3D Link */}
                      <div className="my-2.5 p-2.5 bg-white rounded-xl border border-slate-200/80 flex items-center justify-between">
                        <div>
                          <span className="text-[11px] text-slate-500 font-medium block">{tr('Your Value:', 'आपका मान:', 'तुमचे मूल्य:')}</span>
                          <span className={`text-base font-black ${
                            isVerification ? 'text-amber-800' : isNormal ? 'text-slate-900' : isHigh || isAbnormal ? 'text-rose-700' : 'text-amber-700'
                          }`}>
                            {displayVal} {param.unit && <span className="text-xs font-semibold text-slate-500">{param.unit}</span>}
                          </span>
                        </div>

                        {param.associated_organ && (
                          <button
                            type="button"
                            onClick={() => handleInspectOrganIn3D(param.associated_organ, param)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 bg-teal-50 hover:bg-teal-100 text-teal-800 rounded-lg text-[11px] font-bold border border-teal-200 transition-colors"
                          >
                            <span>{tr(`Inspect ${param.associated_organ} in 3D`, `3D में ${organNamesMap[param.associated_organ]?.hi || param.associated_organ} देखें`, `3D मध्ये ${organNamesMap[param.associated_organ]?.mr || param.associated_organ} पहा`)}</span>
                            <ArrowUpRight className="w-3 h-3" />
                          </button>
                        )}
                      </div>

                      {/* Visual Linear Range Bar (only when both numeric value and two-sided numeric ref exist) */}
                      {hasPlottableRange ? (
                        <div className="space-y-1 mb-3">
                          <div className="flex justify-between text-[10px] text-slate-400 font-bold">
                            <span>{tr('Low', 'कम', 'कमी')} (&lt;{param.low_ref})</span>
                            <span>{tr('Normal', 'सामान्य', 'सामान्य')}</span>
                            <span>{tr('High', 'अधिक', 'जास्त')} (&gt;{param.high_ref})</span>
                          </div>
                          <div className="relative h-2.5 w-full bg-slate-200 rounded-full overflow-hidden flex">
                            <div className="w-[30%] bg-amber-400/80" />
                            <div className="w-[40%] bg-emerald-500/80" />
                            <div className="w-[30%] bg-rose-500/80" />
                          </div>
                          {/* Needle */}
                          <div className="relative w-full h-2">
                            <div
                              className="absolute -top-3 w-2 h-3.5 bg-slate-900 rounded-xs shadow-md -translate-x-1/2"
                              style={{ left: `${needlePercent}%` }}
                            />
                          </div>
                        </div>
                      ) : (
                        <div className="mb-3 px-2.5 py-1.5 rounded-lg bg-slate-100 text-[11px] text-slate-600 font-medium">
                          {param.verification_reason || tr(
                            'Status preserved from extracted report data; numeric two-sided range bar not plotted.',
                            'रिपोर्ट में उपलब्ध डेटा के आधार पर स्थिति दिखाई गई है।',
                            'मूळ अहवालातील नोंदीनुसार स्थिती दाखवली आहे.'
                          )}
                        </div>
                      )}

                      {/* Clinical Meaning & Advice */}
                      <div className="space-y-1.5 text-xs text-slate-600 border-t border-slate-200/60 pt-2">
                        {meaningText && (
                          <p className="leading-relaxed">
                            <strong className="text-slate-700">{tr('Role:', 'कार्य:', 'भूमिका:')} </strong>
                            {meaningText}
                          </p>
                        )}
                        {adviceText && (
                          <p className={`leading-relaxed ${
                            isVerification ? 'text-amber-900 font-medium' : isNormal ? 'text-slate-600' : isHigh || isAbnormal ? 'text-rose-900 font-medium' : 'text-amber-950 font-medium'
                          }`}>
                            <strong className="text-slate-800">{tr(`Why It Is ${param.status}:`, 'व्याख्या व कारण:', 'विश्लेषण व कारण:')} </strong>
                            {adviceText}
                          </p>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
              </>
            )}

            {/* COMPREHENSIVE CLINICAL GUIDANCE SUITE (NOT A ONE-LINE SUMMARY) */}
            {(() => {
              const comp = analysisResult?.comprehensive_explanation?.[language] || analysisResult?.comprehensive_explanation?.en;
              return (
                <div className="space-y-6">

                  {/* 1. SYMPTOMS TO MONITOR CARD */}
                  {comp?.symptoms && comp.symptoms.length > 0 && (
                    <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm space-y-3">
                      <div className="flex items-center gap-2">
                        <HeartPulse className="w-5 h-5 text-rose-600" />
                        <h3 className="font-black text-base text-slate-900">
                          {language === 'mr' ? 'लक्षणे व शरीरातील बदल ज्याकडे लक्ष द्यावे' : language === 'hi' ? 'संभावित लक्षण एवं शारीरिक संकेत' : 'What You Might Feel: Physical Symptoms to Monitor'}
                        </h3>
                      </div>
                      <p className="text-xs text-slate-500">
                        {language === 'mr'
                          ? 'तपासणी घटकांतील बदलांमुळे शरीरात खालील लक्षणे जाणवू शकतात. यापैकी काही त्रास असल्यास डॉक्टरांशी संपर्क साधा.'
                          : language === 'hi'
                          ? 'जांच में आए असंतुलन से शरीर में नीचे दिए गए लक्षण महसूस हो सकते हैं। डॉक्टर से परामर्श लेते समय इन्हें बताएं।'
                          : 'These common bodily sensations correlate with the detected parameter variances. Report any persistent symptoms to your physician.'}
                      </p>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 pt-1">
                        {comp.symptoms.map((sym, idx) => (
                          <div key={idx} className="p-3 rounded-xl bg-rose-50/50 border border-rose-100 flex items-start gap-2.5 text-xs text-rose-950 font-medium">
                            <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                            <span>{sym}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* 2. ACTIONABLE NUTRITION PLAN: FOODS TO EAT VS FOODS TO AVOID */}
                  {comp?.foods_to_eat && comp.foods_to_eat.length > 0 && (
                    <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm space-y-4">
                      <div>
                        <h3 className="font-black text-base text-slate-900 flex items-center gap-2">
                          <Sparkles className="w-5 h-5 text-teal-600" />
                          <span>{language === 'mr' ? 'आहार व पोषण मार्गदर्शन (काय खावे व काय टाळावे)' : language === 'hi' ? 'आहार एवं पोषण योजना (क्या खाएं और क्या न खाएं)' : 'Wholesome Nutrition Action Plan: Foods to Eat vs Foods to Avoid'}</span>
                        </h3>
                        <p className="text-xs text-slate-500 mt-0.5">
                          {language === 'mr'
                            ? 'स्थानिक व सहज उपलब्ध असणारा सकस आहार जो शरीराला पुन्हा संतुलित करण्यास मदत करतो.'
                            : language === 'hi'
                            ? 'सुलभ और पौष्टिक आहार जो प्रभावित अंग को स्वस्थ बनाने में मदद करता है।'
                            : 'Targeted whole-food nutrition tailored to restore balance to your affected organ system.'}
                        </p>
                      </div>

                      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                        {/* Foods to Eat */}
                        <div className="bg-emerald-50/70 p-5 rounded-2xl border border-emerald-200 space-y-3">
                          <div className="flex items-center gap-2">
                            <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                            <h4 className="font-extrabold text-sm text-emerald-950">
                              {language === 'mr' ? 'खाण्यायोग्य गुणकारी पदार्थ (Foods to Eat)' : language === 'hi' ? 'लाभकारी आहार (Foods to Eat)' : 'Beneficial Foods to Emphasize (Foods to Eat)'}
                            </h4>
                          </div>
                          <ul className="space-y-2 text-xs text-emerald-900 font-medium">
                            {comp.foods_to_eat.map((item, idx) => (
                              <li key={idx} className="flex items-start gap-2">
                                <span className="text-emerald-600 font-bold mt-0.5">✔</span>
                                <span>{item}</span>
                              </li>
                            ))}
                          </ul>
                        </div>

                        {/* Foods to Avoid */}
                        <div className="bg-rose-50/70 p-5 rounded-2xl border border-rose-200 space-y-3">
                          <div className="flex items-center gap-2">
                            <AlertCircle className="w-5 h-5 text-rose-600" />
                            <h4 className="font-extrabold text-sm text-rose-950">
                              {language === 'mr' ? 'टाळावयाचे अपायकारक पदार्थ (Foods to Avoid)' : language === 'hi' ? 'परहेज करने योग्य चीजें (Foods to Avoid)' : 'Items to Restrict or Avoid (Foods to Avoid)'}
                            </h4>
                          </div>
                          <ul className="space-y-2 text-xs text-rose-900 font-medium">
                            {comp.foods_to_avoid.map((item, idx) => (
                              <li key={idx} className="flex items-start gap-2">
                                <span className="text-rose-600 font-bold mt-0.5">✖</span>
                                <span>{item}</span>
                              </li>
                            ))}
                          </ul>
                        </div>
                      </div>
                    </div>
                  )}

                  {/* 3. DAILY LIFESTYLE & HYDRATION ROUTINE */}
                  {comp?.lifestyle_routine && comp.lifestyle_routine.length > 0 && (
                    <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm space-y-3">
                      <div className="flex items-center gap-2">
                        <Activity className="w-5 h-5 text-sky-600" />
                        <h3 className="font-black text-base text-slate-900">
                          {language === 'mr' ? 'दैनिक दिनचर्या व पाणी पिण्याचे प्रमाण' : language === 'hi' ? 'दैनिक दिनचर्या एवं हाइड्रेशन योजना' : 'Daily Lifestyle, Movement & Hydration Routine'}
                        </h3>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
                        {comp.lifestyle_routine.map((act, idx) => (
                          <div key={idx} className="p-3.5 rounded-xl bg-sky-50/60 border border-sky-100 flex items-start gap-2.5 text-xs text-sky-950 font-medium">
                            <CheckCircle2 className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
                            <span>{act}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* 4. SEVERITY-BASED SUGGESTED DOCTORS & CONSULTATION CHECKLIST */}
                  <div id="suggested-doctors-section" className="bg-white rounded-3xl p-6 border border-slate-200 shadow-sm space-y-5">
                    {(() => {
                      const sevLower = (analysisResult.severity || 'Normal').toLowerCase();
                      const isCrit = sevLower.includes('critical');
                      const isSev = sevLower.includes('severe');
                      const isMod = sevLower.includes('moderate');
                      const isMild = sevLower.includes('mild');
                      const tierBadgeClass = isCrit
                        ? 'bg-rose-100 text-rose-800 border-rose-200'
                        : isSev
                        ? 'bg-orange-100 text-orange-800 border-orange-200'
                        : isMod
                        ? 'bg-amber-100 text-amber-800 border-amber-200'
                        : isMild
                        ? 'bg-sky-100 text-sky-800 border-sky-200'
                        : 'bg-emerald-100 text-emerald-800 border-emerald-200';

                      const consultAllUrl = `/doctors?specialization=${encodeURIComponent(analysisResult.specialist_recommended || '')}&affected_organ=${encodeURIComponent(analysisResult.affected_organ || '')}&severity=${encodeURIComponent(analysisResult.severity || 'Moderate')}&condition=${encodeURIComponent(analysisResult.condition_name || '')}`;

                      return (
                        <>
                          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                            <div>
                              <div className="flex flex-wrap items-center gap-2 mb-1">
                                <span className={`text-[10px] font-black uppercase tracking-wider px-2.5 py-0.5 rounded-full border ${tierBadgeClass}`}>
                                  {tr('Severity:', 'गंभीरता:', 'तीव्रता:')} {translateTerm(analysisResult.severity || 'Normal', language)}
                                </span>
                                <span className="text-[11px] font-bold text-teal-700 bg-teal-50 px-2.5 py-0.5 rounded-full">
                                  {localizedReport?.care_level || translateTerm(severityTriage?.care_level, language) || tr('Clinical Care Match', 'चिकित्सा परामर्श मिलान', 'वैद्यकीय उपचार')}
                                </span>
                              </div>
                              <h3 className="font-black text-base sm:text-lg text-slate-900 flex items-center gap-2">
                                <Stethoscope className="w-5 h-5 text-teal-600" />
                                <span>
                                  {language === 'mr'
                                    ? 'आजाराच्या तीव्रतेनुसार सुचवलेले तज्ज्ञ डॉक्टर'
                                    : language === 'hi'
                                    ? 'रोग की गंभीरता के अनुसार अनुशंसित डॉक्टर्स'
                                    : 'Suggested Doctors Based on Disease Severity'}
                                </span>
                              </h3>
                              <p className="text-xs text-slate-500 mt-0.5">
                                {translateTerm(severityTriage?.action_summary, language) || localizedReport?.consultation_window || tr('Verified doctors ranked by clinical severity tier, organ specialty, and hospital capability.', 'रोग की गंभीरता, विशेषज्ञता और अस्पताल सुविधा के आधार पर सत्यापित डॉक्टर।', 'आजाराची तीव्रता, तज्ज्ञता आणि रुग्णालयानुसार प्रमाणित डॉक्टर.')}
                              </p>
                            </div>

                            <Link
                              to={consultAllUrl}
                              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-xs transition-all shrink-0"
                            >
                              <span>{tr('Browse All Matched Doctors', 'सभी संबंधित डॉक्टर देखें', 'सर्व संबंधित डॉक्टर पहा')}</span>
                              <ChevronRight className="w-4 h-4" />
                            </Link>
                          </div>

                          {/* Critical Emergency Triage Alert */}
                          {isCrit && (
                            <div className="bg-rose-50 border-2 border-rose-300 rounded-2xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                              <div className="flex items-start gap-3">
                                <ShieldAlert className="w-6 h-6 text-rose-600 shrink-0 mt-0.5 animate-pulse" />
                                <div>
                                  <p className="text-xs font-black uppercase tracking-wider text-rose-800">
                                    {translateTerm(emergencyNotice?.level, language) || tr('Critical Emergency Alert', 'गंभीर आपातकालीन चेतावनी', 'अति तातडीची आणीबाणी सूचना')}
                                  </p>
                                  <p className="text-xs sm:text-sm text-rose-950 font-semibold mt-0.5">
                                    {emergencyNotice?.message || tr('Immediate emergency hospital / ICU evaluation required. Do not wait for a routine appointment.', 'तत्काल आपातकालीन अस्पताल / ICU में जाएं। नियमित अपॉइंटमेंट का इंतजार न करें।', 'तात्काळ आपत्कालीन रुग्णालय / ICU मध्ये जा. नियमित अपॉइंटमेंटची वाट पाहू नका.')}
                                  </p>
                                  <p className="text-[11px] text-rose-800 font-bold mt-1">
                                    {tr('Nearest Emergency Center:', 'नजदीकी आपातकालीन केंद्र:', 'जवळचे आणीबाणी केंद्र:')} {emergencyNotice?.emergency_hospital || 'Civil Hospital Sangli / Bharati Hospital Trauma Center'}
                                  </p>
                                </div>
                              </div>
                              <a
                                href="tel:108"
                                className="px-4 py-2.5 rounded-xl bg-rose-600 hover:bg-rose-700 text-white font-black text-xs flex items-center gap-2 shrink-0 shadow-md"
                              >
                                <Phone className="w-4 h-4" />
                                <span>{tr('Call 108 Ambulance', '108 एम्बुलेंस कॉल करें', '१०८ रुग्णवाहिका बोलवा')}</span>
                              </a>
                            </div>
                          )}

                          {/* Specialist Summary + Regional Filter */}
                          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 bg-sky-50/70 p-4 rounded-2xl border border-sky-100">
                            <div className="space-y-1">
                              <span className="text-[10px] font-black uppercase tracking-wider text-sky-900">
                                {tr('Recommended Specialist Role', 'अनुशंसित विशेषज्ञ भूमिका', 'शिफारस केलेले तज्ज्ञ डॉक्टर')} ({localizedReport?.consultation_window || localizedReport?.urgency || tr('OPD Review', 'OPD परामर्श', 'OPD तपासणी')})
                              </span>
                              <p className="text-sm font-black text-sky-950">
                                {localizedReport?.specialist_recommended || translateTerm(analysisResult.specialist_recommended || 'General Physician', language)}
                              </p>
                              {analysisResult.specialist_qualification && (
                                <p className="text-[11px] font-bold text-sky-700">
                                  {analysisResult.specialist_qualification}
                                </p>
                              )}
                              <p className="text-xs text-sky-800 leading-relaxed">
                                {translateTerm(analysisResult.specialist_reason, language) || tr('Schedule a clinical consultation to evaluate findings and discuss appropriate treatment.', 'निष्कर्षों की जांच और सही उपचार के लिए डॉक्टर से परामर्श लें।', 'तपासणी व योग्य उपचारांसाठी डॉक्टरांची भेट निश्चित करा.')}
                              </p>
                            </div>

                            {/* Quick Regional Location Filter */}
                            <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                              <span className="text-[11px] font-bold text-slate-500 flex items-center gap-1 mr-1">
                                <MapPin className="w-3.5 h-3.5 text-teal-600" /> {tr('Location:', 'स्थान:', 'ठिकाण:')}
                              </span>
                              {[
                                { id: '', label: tr('All', 'सभी', 'सर्व') },
                                { id: 'Sangli', label: tr('Sangli', 'सांगली', 'सांगली') },
                                { id: 'Tasgaon', label: tr('Tasgaon', 'तासगांव', 'तासगाव') },
                                { id: 'Budhgaon', label: tr('Budhgaon', 'बुधगांव', 'बुधगाव') }
                              ].map(loc => (
                                <button
                                  key={loc.id || 'all'}
                                  type="button"
                                  onClick={() => setDoctorLocationFilter(loc.id)}
                                  className={`px-2.5 py-1 rounded-lg text-[11px] font-bold transition-all ${
                                    doctorLocationFilter === loc.id
                                      ? 'bg-teal-600 text-white shadow-xs'
                                      : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-100'
                                  }`}
                                >
                                  {loc.label}
                                </button>
                              ))}
                            </div>
                          </div>

                          {/* Matched Doctor Cards */}
                          {loadingDoctors ? (
                            <div className="p-6 text-center text-xs font-semibold text-slate-500 flex items-center justify-center gap-2">
                              <RefreshCw className="w-4 h-4 animate-spin text-teal-600" />
                              <span>{tr('Matching verified specialists...', 'सत्यापित विशेषज्ञ खोजे जा रहे हैं...', 'तज्ज्ञ डॉक्टर शोधत आहोत...')}</span>
                            </div>
                          ) : suggestedDoctors.length > 0 ? (
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                              {suggestedDoctors.map((rawDoc) => {
                                const doc = localizeDoctor(rawDoc, language);
                                return (
                                <div
                                  key={doc.id}
                                  className={`rounded-2xl p-4 border transition-all flex flex-col justify-between gap-3 ${
                                    isCrit
                                      ? 'bg-rose-50/40 border-rose-200 hover:border-rose-300'
                                      : isSev
                                      ? 'bg-orange-50/30 border-orange-200 hover:border-orange-300'
                                      : 'bg-slate-50/70 border-slate-200 hover:border-teal-300'
                                  }`}
                                >
                                  <div className="space-y-2">
                                    <div className="flex items-start justify-between gap-2">
                                      <div>
                                        <span className={`inline-block text-[10px] font-black uppercase tracking-wider px-2 py-0.5 rounded-full border mb-1 ${tierBadgeClass}`}>
                                          {doc.match_badge_display || translateTerm(severityTriage?.badge_label, language) || tr('Verified Match', 'सत्यापित विशेषज्ञ', 'प्रमाणित डॉक्टर')}
                                        </span>
                                        <h4 className="text-sm font-black text-slate-900">{doc.name_display || localizeName(doc.name, language)}</h4>
                                        <p className="text-xs font-bold text-teal-700">{doc.specialization_display || doc.specialization}</p>
                                      </div>
                                      <div className="text-right shrink-0">
                                        <span className="inline-flex items-center gap-1 text-xs font-black text-amber-600 bg-amber-50 px-2 py-0.5 rounded-lg border border-amber-200">
                                          <Star className="w-3 h-3 fill-amber-500 text-amber-500" />
                                          {doc.rating}
                                        </span>
                                        <p className="text-xs font-black text-slate-900 mt-1">₹{doc.consultation_fee}</p>
                                      </div>
                                    </div>

                                    <p className="text-[11px] font-semibold text-slate-600">{doc.qualification} &bull; {doc.experience_years} {tr('yrs exp.', 'वर्ष अनुभव', 'वर्षे अनुभव')}</p>

                                    <div className="text-[11px] text-slate-600 flex items-start gap-1.5">
                                      <MapPin className="w-3.5 h-3.5 text-slate-400 shrink-0 mt-0.5" />
                                      <span>{doc.hospital_affiliation} ({doc.location_display || doc.location})</span>
                                    </div>

                                    {doc.match_reason_display && (
                                      <p className="text-[11px] text-slate-700 bg-white/80 p-2.5 rounded-xl border border-slate-200/80 leading-relaxed font-medium">
                                        {doc.match_reason_display}
                                      </p>
                                    )}
                                  </div>

                                  <div className="flex items-center justify-between gap-2 pt-2 border-t border-slate-200/70">
                                    {doc.google_maps_url ? (
                                      <a
                                        href={doc.google_maps_url}
                                        target="_blank"
                                        rel="noreferrer"
                                        className="text-[11px] font-bold text-slate-600 hover:text-sky-700 flex items-center gap-1"
                                      >
                                        <Navigation className="w-3.5 h-3.5" />
                                        <span>{tr('Clinic Map', 'क्लिनिक मानचित्र', 'नकाशा पहा')}</span>
                                      </a>
                                    ) : <span />}

                                    <button
                                      type="button"
                                      onClick={() => handleOpenQuickBook(doc)}
                                      className={`px-3.5 py-1.5 rounded-xl text-xs font-bold text-white shadow-xs transition-all flex items-center gap-1.5 ${
                                        isCrit
                                          ? 'bg-rose-600 hover:bg-rose-700'
                                          : isSev
                                          ? 'bg-orange-600 hover:bg-orange-700'
                                          : 'bg-teal-600 hover:bg-teal-700'
                                      }`}
                                    >
                                      <Calendar className="w-3.5 h-3.5" />
                                      <span>{isCrit || isSev ? tr('Priority Book', 'प्राथमिकता बुकिंग', 'तातडीची नोंदणी') : tr('Book Consultation', 'परामर्श बुक करें', 'अपॉइंटमेंट बुक करा')}</span>
                                    </button>
                                  </div>
                                </div>
                                );
                              })}
                            </div>
                          ) : (
                            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 text-xs text-slate-600 flex items-center justify-between">
                              <span>{tr('No doctors listed for this specific location filter. Try switching location to "All".', 'इस क्षेत्र में कोई डॉक्टर उपलब्ध नहीं। कृपया "सभी" चुनें।', 'या भागासाठी डॉक्टर उपलब्ध नाहीत. कृपया "सर्व" निवडा.')}</span>
                              <button
                                type="button"
                                onClick={() => setDoctorLocationFilter('')}
                                className="text-teal-700 font-bold underline"
                              >
                                {tr('Show All Locations', 'सभी स्थान दिखाएं', 'सर्व ठिकाणे पहा')}
                              </button>
                            </div>
                          )}

                          {/* Doctor Questions Checklist */}
                          <div className="bg-slate-50 p-4.5 rounded-2xl border border-slate-200 space-y-2">
                            <h4 className="font-extrabold text-xs uppercase tracking-wider text-slate-900">
                              {language === 'mr' ? 'डॉक्टरांना विचारण्यासाठी ४ महत्त्वाचे प्रश्न' : language === 'hi' ? 'डॉक्टर से पूछने के लिए 4 जरूरी सवाल' : '4 Empowered Questions to Ask Your Doctor'}
                            </h4>
                            {comp?.doctor_questions && comp.doctor_questions.length > 0 ? (
                              <ul className="space-y-1.5 text-xs text-slate-700 font-medium list-disc list-inside">
                                {comp.doctor_questions.map((q, idx) => (
                                  <li key={idx} className="leading-relaxed">{q}</li>
                                ))}
                              </ul>
                            ) : analysisResult?.modality && analysisResult.modality !== 'blood_test' ? (
                              <ul className="space-y-1.5 text-xs text-slate-700 font-medium list-disc list-inside">
                                <li>{tr('What specific anatomical region is affected and how severe is the finding?', 'प्रभावित शारीरिक भाग की गंभीरता कितनी है?', 'प्रभावित अवयवाची तीव्रता किती आहे?')}</li>
                                <li>{tr('Do I need urgent confirmatory imaging (such as CT or MRI) or specialist referral?', 'क्या मुझे तुरंत सीटी/एमआरआई या विशेषज्ञ जांच की आवश्यकता है?', 'मला तात्काळ सीटी/एमआरआय किंवा तज्ज्ञांच्या सल्ल्याची गरज आहे का?')}</li>
                                <li>{tr('What immobilization, rest, or immediate precautions should I follow safely?', 'मुझे कौन-सी सावधानियां और आराम का पालन करना चाहिए?', 'मी कोणती काळजी व विश्रांती घ्यावी?')}</li>
                                <li>{tr('When should follow-up imaging be scheduled to monitor healing?', 'सुधार देखने के लिए अगली जांच कब करवानी होगी?', 'तपासणीतील सुधारणा पाहण्यासाठी पुढील स्कॅन केव्हा करावा?')}</li>
                              </ul>
                            ) : (
                              <ul className="space-y-1.5 text-xs text-slate-700 font-medium list-disc list-inside">
                                <li>{tr('What is the primary underlying cause of these biomarker variances?', 'इन बायोमार्कर विचलनों का मुख्य कारण क्या है?', 'या तपासणीतील बदलांचे मुख्य कारण काय आहे?')}</li>
                                <li>{tr('Do I require prescription therapy or structured lifestyle intervention?', 'क्या मुझे दवाइयां लेने की आवश्यकता है या केवल जीवनशैली में बदलाव पर्याप्त है?', 'मला औषधोपचारांची गरज आहे का की जीवनशैलीतील बदल पुरेसे आहेत?')}</li>
                                <li>{tr('Are there any imaging or secondary confirmatory tests advised?', 'क्या कोई अतिरिक्त या पुष्टिकरण जांच (स्कैन/टेस्ट) आवश्यक है?', 'पुढील कोणती खात्रीशीर तपासणी किंवा स्कॅन करावा लागेल का?')}</li>
                                <li>{tr('When should we repeat this lab panel to verify recovery?', 'सुधार जांचने के लिए यह टेस्ट दोबारा कब करवाना चाहिए?', 'सुधारणा तपासण्यासाठी ही लॅब तपासणी पुन्हा कधी करावी?')}</li>
                              </ul>
                            )}
                          </div>

                          {/* Mandatory Medical Disclaimer Banner */}
                          <div className="bg-amber-50 border border-amber-200 rounded-2xl p-3.5 flex items-start gap-3">
                            <AlertCircle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                            <p className="text-xs text-amber-900 leading-relaxed font-medium">
                              {analysisResult.disclaimer || t('report_disclaimer_banner')}
                            </p>
                          </div>
                        </>
                      );
                    })()}
                  </div>

                </div>
              );
            })()}

          </div>
        )}

      </div>

      {/* Inline Quick Appointment Booking Modal */}
      {bookingDoctor && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4">
            <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <span className="text-[10px] font-black uppercase tracking-wider text-teal-700 bg-teal-50 px-2.5 py-0.5 rounded-full">
                  {translateTerm(bookingDoctor.match_badge, language) || tr('Priority Consultation', 'प्राथमिकता परामर्श', 'प्राधान्य तपासणी')}
                </span>
                <h3 className="text-lg font-black text-slate-900 mt-1">{localizeName(bookingDoctor.name, language)}</h3>
                <p className="text-xs font-bold text-slate-600">{translateTerm(bookingDoctor.specialization, language)} &bull; {translateTerm(bookingDoctor.location, language)}</p>
              </div>
              <button
                type="button"
                onClick={() => setBookingDoctor(null)}
                className="p-1.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-500"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {bookingSuccess ? (
              <div className="space-y-4 text-center py-2">
                <div className="w-12 h-12 rounded-2xl bg-emerald-100 text-emerald-600 flex items-center justify-center mx-auto">
                  <CheckCircle2 className="w-7 h-7" />
                </div>
                <div>
                  <h4 className="text-base font-black text-slate-900">{tr('Appointment Confirmed!', 'अपॉइंटमेंट तय हो गई!', 'अपॉइंटमेंट निश्चित झाली!')}</h4>
                  <p className="text-xs text-slate-600 mt-1">
                    {tr('Booked with', 'इनके साथ बुक किया गया:', 'यांच्यासोबत बुक झाले:')} <strong>{localizeName(bookingDoctor.name, language)}</strong> &bull; <strong>{bookingDate}</strong> &bull; <strong>{selectedSlot}</strong>.
                  </p>
                </div>
                <div className="flex items-center gap-2 justify-center">
                  <button
                    type="button"
                    onClick={() => navigate('/dashboard')}
                    className="px-4 py-2 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold"
                  >
                    {tr('View My Appointments', 'मेरी अपॉइंटमेंट्स देखें', 'माझ्या भेटी पहा')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setBookingDoctor(null)}
                    className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold"
                  >
                    {tr('Close', 'बंद करें', 'बंद करा')}
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleConfirmQuickBook} className="space-y-3.5">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Consultation Date', 'परामर्श तिथि', 'भेटीची तारीख')}</label>
                  <input
                    type="date"
                    required
                    value={bookingDate}
                    min={new Date().toISOString().split('T')[0]}
                    onChange={(e) => setBookingDate(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Available Time Slot', 'उपलब्ध समय स्लॉट', 'उपलब्ध वेळ निवडा')}</label>
                  <div className="grid grid-cols-3 gap-2">
                    {(bookingDoctor.available_time_slots || ['09:30 AM', '11:30 AM', '04:00 PM']).map(slot => (
                      <button
                        key={slot}
                        type="button"
                        onClick={() => setSelectedSlot(slot)}
                        className={`py-2 px-2 rounded-xl text-[11px] font-bold border transition-all ${
                          selectedSlot === slot
                            ? 'bg-teal-600 text-white border-teal-600 shadow-xs'
                            : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
                        }`}
                      >
                        {slot}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Report Context & Symptoms', 'रिपोर्ट विवरण एवं लक्षण', 'अहवाल तपशील व लक्षणे')}</label>
                  <textarea
                    rows={2}
                    value={bookingSymptoms}
                    onChange={(e) => setBookingSymptoms(e.target.value)}
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-200 rounded-xl text-xs text-slate-800 focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                </div>

                {bookingError && (
                  <div className="p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-700 font-semibold">
                    {bookingError}
                  </div>
                )}

                <div className="flex items-center justify-between pt-2">
                  <span className="text-xs font-bold text-slate-600">
                    {tr('Consultation Fee:', 'परामर्श शुल्क:', 'तपासणी शुल्क:')} <strong className="text-slate-900">₹{bookingDoctor.consultation_fee}</strong>
                  </span>
                  <button
                    type="submit"
                    disabled={isSubmittingBooking}
                    className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white text-xs font-bold flex items-center gap-1.5 shadow-sm"
                  >
                    {isSubmittingBooking ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Calendar className="w-3.5 h-3.5" />}
                    <span>{tr('Confirm Slot', 'स्लॉट पक्का करें', 'वेळ निश्चित करा')}</span>
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
