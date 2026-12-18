import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Users, Building2, Calendar, FileText, ShieldAlert,
  BarChart3, Activity, Clock, Plus, CheckCircle, XCircle, ShieldCheck,
  Search, Filter, Upload, Database, AlertTriangle, Eye, Sparkles, X, ChevronRight, User,
  Shield, ExternalLink, Copy, CreditCard, BookOpen, Check, Phone, Edit3, Trash2
} from 'lucide-react';
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, Cell
} from 'recharts';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import { AdminPortalLogo, UrgencyBadge } from '../components/RoleBadges';
import { localizeScheme, localizeInsurance, localizeGoldenCard, translateTerm, localizeName } from '../utils/localizeContent';
import { apiUrl, apiFetch, extractApiError, formatNetworkError } from '../utils/api';
import { prepareReportFileForUpload } from '../utils/reportUpload';

export default function AdminDashboard() {
  const { user, token, isAdmin, isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const { language, tr } = useLanguage();

  const [stats, setStats] = useState(null);
  const [auditLogs, setAuditLogs] = useState([]);
  const [usersList, setUsersList] = useState([]);
  const [enrolledPatients, setEnrolledPatients] = useState([]);
  const [patientStats, setPatientStats] = useState({});
  const [activeTab, setActiveTab] = useState('patients'); // 'patients', 'load_data', 'overview', 'users', 'logs'
  const [loading, setLoading] = useState(true);

  // Filter & Search for Enrolled Patients
  const [urgencyFilter, setUrgencyFilter] = useState('all');
  const [patientSearch, setPatientSearch] = useState('');

  // Patient History Modal
  const [selectedPatientId, setSelectedPatientId] = useState(null);
  const [patientHistory, setPatientHistory] = useState(null);
  const [historyLoading, setHistoryLoading] = useState(false);

  // Data Loader State
  const [targetPatientId, setTargetPatientId] = useState('');
  const [loadMode, setLoadMode] = useState('scenario'); // 'scenario', 'file', 'text'
  const [selectedScenario, setSelectedScenario] = useState('blood_diabetic_panel');
  const [uploadTitle, setUploadTitle] = useState('');
  const [uploadModality, setUploadModality] = useState('');
  const [uploadBonePart, setUploadBonePart] = useState('');
  const [uploadFile, setUploadFile] = useState(null);
  const [manualText, setManualText] = useState('');
  const [isSubmittingData, setIsSubmittingData] = useState(false);
  const [dataLoadResult, setDataLoadResult] = useState(null);

  // Add Facility Modal
  const [facilityModalOpen, setFacilityModalOpen] = useState(false);
  const [newFacility, setNewFacility] = useState({
    name: '',
    facility_type: 'hospital',
    address: '',
    village_town: '',
    district: 'Sangli',
    pin_code: '416416',
    phone: '',
    services_summary: ''
  });

  // Schemes, Insurance & Golden Card Admin State
  const [adminSchemes, setAdminSchemes] = useState([]);
  const [adminInsurances, setAdminInsurances] = useState([]);
  const [goldenCardInfo, setGoldenCardInfo] = useState(null);
  const [schemesSubTab, setSchemesSubTab] = useState('schemes'); // 'schemes' | 'insurance' | 'golden_card'
  const [schemeSearch, setSchemeSearch] = useState('');
  const [selectedDossier, setSelectedDossier] = useState(null);
  const [copiedUrl, setCopiedUrl] = useState('');

  const [schemeModalOpen, setSchemeModalOpen] = useState(false);
  const [editingSchemeId, setEditingSchemeId] = useState(null);
  const [schemeForm, setSchemeForm] = useState({
    scheme_name: '',
    scheme_code: '',
    authority_level: 'Central',
    state_name: 'All India',
    description: '',
    eligibility_criteria: '',
    key_benefits: '',
    required_documents: '',
    official_portal_url: 'https://beneficiary.nha.gov.in',
    helpline_number: '14555',
    is_active: true
  });

  const [insuranceModalOpen, setInsuranceModalOpen] = useState(false);
  const [editingInsuranceId, setEditingInsuranceId] = useState(null);
  const [insuranceForm, setInsuranceForm] = useState({
    provider_name: '',
    policy_name: '',
    policy_type: 'Health Insurance',
    coverage_amount: '₹5,00,000',
    key_benefits: '',
    common_exclusions: '',
    claim_process_steps: '',
    official_link: 'https://irdai.gov.in'
  });

  const normalizePortalUrl = (raw) => {
    if (!raw || typeof raw !== 'string') return 'https://beneficiary.nha.gov.in';
    const trimmed = raw.trim();
    if (!trimmed) return 'https://beneficiary.nha.gov.in';
    return /^https?:\/\//i.test(trimmed) ? trimmed : `https://${trimmed}`;
  };

  const handleCopyUrl = (url) => {
    const clean = normalizePortalUrl(url);
    if (navigator?.clipboard?.writeText) {
      navigator.clipboard.writeText(clean).catch(() => {});
    }
    setCopiedUrl(clean);
    setTimeout(() => setCopiedUrl(''), 2000);
  };

  const clinicalScenarios = [
    {
      id: 'blood_diabetic_panel',
      title: tr('Diabetic Biochemistry Panel (HbA1c & Fasting Glucose)', 'मधुमेह जैव रसायन पैनल (HbA1c और फास्टिंग ग्लूकोज़)', 'मधुमेह बायोकेमिस्ट्री पॅनेल (HbA1c आणि फास्टिंग ग्लुकोज)'),
      modality: tr('Blood Test', 'रक्त जांच', 'रक्त तपासणी'),
      severity: tr('Severe', 'गंभीर', 'तीव्र'),
      description: tr('Fasting Plasma Glucose 248 mg/dL, HbA1c 10.4% - Severe hyperglycemia requiring medication review.', 'फास्टिंग प्लाज्मा ग्लूकोज़ 248 mg/dL, HbA1c 10.4% - दवा की समीक्षा के लिए गंभीर हाइपरग्लाइसेमिया।', 'फास्टिंग प्लाझ्मा ग्लुकोज 248 mg/dL, HbA1c 10.4% - औषधोपचाराच्या पुनरावलोकनासाठी तीव्र हायपरग्लायसेमिया.')
    },
    {
      id: 'ecg_stemi',
      title: tr('12-Lead Emergency ECG (Acute Anterior STEMI)', '12-लीड आपातकालीन ECG (तीव्र एन्टीरियर STEMI)', '12-लीड आपत्कालीन ECG (तीव्र अँटीरियर STEMI)'),
      modality: 'ECG',
      severity: tr('Critical', 'अति गंभीर', 'अत्यंत गंभीर'),
      description: tr('ST Elevation in V2-V4 (>3.5mm), Troponin I 2.8 ng/mL - Immediate ICU evaluation needed.', 'V2-V4 में ST एलिवेशन (>3.5mm), ट्रोपोनिन I 2.8 ng/mL - तत्काल ICU मूल्यांकन आवश्यक।', 'V2-V4 मध्ये ST एलिव्हेशन (>3.5mm), ट्रोपोनिन I 2.8 ng/mL - तात्काळ ICU तपासणी आवश्यक.')
    },
    {
      id: 'xray_pneumonia',
      title: tr('Chest X-Ray (Right Lower Lobe Pneumonia)', 'छाती का एक्स-रे (दाएं निचले लोब में निमोनिया)', 'छातीचा एक्स-रे (उजव्या खालच्या लोबमध्ये न्यूमोनिया)'),
      modality: tr('X-Ray', 'एक्स-रे', 'एक्स-रे'),
      severity: tr('Moderate', 'मध्यम', 'मध्यम'),
      description: tr('Patchy alveolar consolidation in the right lung base with air bronchograms.', 'एयर ब्रोंकोग्राम के साथ दाएं फेफड़े के निचले हिस्से में पैची एल्वियोलर कंसोलिडेशन।', 'एअर ब्रॉन्कोग्रामसह उजव्या फुफ्फुसाच्या तळाशी पॅची अल्व्हिओलर कन्सोलिडेशन.')
    },
    {
      id: 'mri_spine',
      title: tr('Lumbar Spine Sagittal MRI (L4-L5 Disc Extrusion)', 'लम्बर स्पाइन सैजिटल MRI (L4-L5 डिस्क एक्सट्रूज़न)', 'लंबर स्पाइन सॅजिटल MRI (L4-L5 डिस्क एक्सट्रुजन)'),
      modality: 'MRI',
      severity: tr('Moderate', 'मध्यम', 'मध्यम'),
      description: tr('Broad-based posterocentral disc protrusion at L4-L5 with mild spinal canal impingement.', 'हल्के स्पाइनल कैनाल इम्पिंजमेंट के साथ L4-L5 पर ब्रॉड-बेस्ड पोस्टीरोसेंट्रल डिस्क प्रोट्रूज़न।', 'सौम्य स्पाइनल कॅनाल इम्पिंजमेंटसह L4-L5 येथे ब्रॉड-बेस्ड पोस्टीरोसेंट्रल डिस्क प्रोट्रुजन.')
    },
    {
      id: 'usg_fatty_liver',
      title: tr('Abdominal Ultrasound (Grade II Hepatic Steatosis)', 'पेट का अल्ट्रासाउंड (ग्रेड II फैटी लिवर)', 'पोटाचा अल्ट्रासाउंड (ग्रेड II फॅटी लिव्हर)'),
      modality: tr('Ultrasound', 'अल्ट्रासाउंड', 'अल्ट्रासाउंड'),
      severity: tr('Moderate', 'मध्यम', 'मध्यम'),
      description: tr('Diffusely increased hepatic parenchymal echogenicity with sound attenuation.', 'साउंड एटेन्यूएशन के साथ लिवर पैरेंकाइमल इकोजेनिटी में व्यापक वृद्धि।', 'ध्वनी क्षीणतेसह यकृत पॅरेन्कायमल इकोजेनिसिटीमध्ये वाढ.')
    }
  ];

  useEffect(() => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    if (!isAdmin) {
      navigate('/dashboard');
      return;
    }

    loadDashboardData();
  }, [isAuthenticated, isAdmin, token]);

  const loadDashboardData = async () => {
    setLoading(true);
    try {
      const headers = { 'Authorization': `Bearer ${token}` };

      // 1. Fetch Admin Stats & Audit Logs
      const statsRes = await fetch(apiUrl('/api/admin/stats'), { headers });
      if (statsRes.ok) {
        const statsData = await statsRes.json();
        setStats(statsData.stats);
        setAuditLogs(statsData.recent_audit_logs || []);
      }

      // 2. Fetch Users
      const usersRes = await fetch(apiUrl('/api/admin/users'), { headers });
      if (usersRes.ok) {
        const usersData = await usersRes.json();
        setUsersList(usersData.users || []);
      }

      // 3. Fetch Enrolled Patients & Urgency
      const ptsRes = await fetch(apiUrl('/api/admin/patients'), { headers });
      if (ptsRes.ok) {
        const ptsData = await ptsRes.json();
        setEnrolledPatients(ptsData.patients || []);
        setPatientStats(ptsData.stats || {});
        if (ptsData.patients && ptsData.patients.length > 0 && !targetPatientId) {
          setTargetPatientId(ptsData.patients[0].id.toString());
        }
      }

      // 4. Fetch All Schemes, Insurance & Golden Card Reference
      const [schRes, insRes, gcRes] = await Promise.all([
        fetch(apiUrl('/api/admin/schemes'), { headers }),
        fetch(apiUrl('/api/admin/insurance'), { headers }),
        fetch(apiUrl('/api/golden-card'))
      ]);
      if (schRes.ok) {
        const schData = await schRes.json();
        setAdminSchemes(schData.schemes || []);
      }
      if (insRes.ok) {
        const insData = await insRes.json();
        setAdminInsurances(insData.insurance_policies || []);
      }
      if (gcRes.ok) {
        const gcData = await gcRes.json();
        setGoldenCardInfo(gcData);
      }
    } catch (err) {
      console.error('Failed to load admin data:', err);
    } finally {
      setLoading(false);
    }
  };

  const handleOpenPatientHistory = async (patientId) => {
    setSelectedPatientId(patientId);
    setHistoryLoading(true);
    try {
      const res = await fetch(apiUrl(`/api/admin/patients/${patientId}/history`), {
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setPatientHistory(data);
      }
    } catch (err) {
      console.error(err);
    } finally {
      setHistoryLoading(false);
    }
  };

  const handleLoadDataForPatient = async (e) => {
    e.preventDefault();
    if (!targetPatientId) {
      alert('Please select an enrolled patient first.');
      return;
    }

    setIsSubmittingData(true);
    setDataLoadResult(null);

    try {
      if (loadMode === 'scenario') {
        const res = await fetch(apiUrl('/api/admin/load-patient-data'), {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${token}`
          },
          body: JSON.stringify({
            patient_id: parseInt(targetPatientId),
            scenario_id: selectedScenario
          })
        });
        const json = await res.json();
        if (res.ok) {
          setDataLoadResult({
            success: true,
            message: json.message,
            report: json.report,
            patient: json.patient
          });
          loadDashboardData();
        } else {
          setDataLoadResult({ success: false, message: json.error || 'Failed to load dataset' });
        }
      } else {
        const formData = new FormData();
        const resolvedTitle = uploadTitle.trim() || (loadMode === 'file' && uploadFile ? uploadFile.name.replace(/\.[^/.]+$/, '') : 'Medical Investigation Report');
        formData.append('patient_id', targetPatientId);
        formData.append('title', resolvedTitle);
        if (uploadModality) {
          formData.append('modality', uploadModality);
        }
        if (uploadBonePart) {
          formData.append('bone_part', uploadBonePart);
        }
        if (loadMode === 'file' && uploadFile) {
          const preparedUpload = await prepareReportFileForUpload(uploadFile);
          formData.append('file', preparedUpload, preparedUpload.name);
          formData.append('original_file_size', String(uploadFile.size || preparedUpload.size));
          formData.append('upload_file_size', String(preparedUpload.size));
          if (uploadFile.type || preparedUpload.type) {
            formData.append('original_mime_type', uploadFile.type || preparedUpload.type);
          }
        } else if (loadMode === 'text') {
          formData.append('text', manualText);
        }

        const res = await apiFetch('/api/admin/reports/upload-for-patient', {
          method: 'POST',
          headers: { 'Authorization': `Bearer ${token}` },
          body: formData,
          timeoutMs: 90000,
          actionLabel: 'patient report upload'
        });
        if (res.ok) {
          const json = await res.json();
          setDataLoadResult({
            success: true,
            message: json.message,
            report: json.report,
            patient: json.patient
          });
          setUploadFile(null);
          setManualText('');
          setUploadTitle('');
          setUploadBonePart('');
          loadDashboardData();
        } else {
          setDataLoadResult({
            success: false,
            message: await extractApiError(res, 'Upload failed')
          });
        }
      }
    } catch (err) {
      setDataLoadResult({ success: false, message: formatNetworkError(err, 'patient report upload') });
    } finally {
      setIsSubmittingData(false);
    }
  };

  const handleToggleUserStatus = async (userId) => {
    try {
      const res = await fetch(apiUrl(`/api/admin/users/${userId}/toggle-status`), {
        method: 'PUT',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      const data = await res.json();
      if (res.ok) {
        setUsersList(prev => prev.map(u => u.id === userId ? { ...u, is_active: data.user.is_active } : u));
      } else {
        alert(data.error);
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleCreateFacility = async (e) => {
    e.preventDefault();
    try {
      const res = await fetch(apiUrl('/api/admin/facilities'), {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify(newFacility)
      });
      if (res.ok) {
        alert("Facility registered successfully!");
        setFacilityModalOpen(false);
        setNewFacility({
          name: '',
          facility_type: 'hospital',
          address: '',
          village_town: '',
          district: 'Sangli',
          pin_code: '416416',
          phone: '',
          services_summary: ''
        });
        loadDashboardData();
      }
    } catch (err) {
      alert("Failed to register facility.");
    }
  };

  const handleToggleSchemeActive = async (scheme) => {
    try {
      const res = await fetch(apiUrl(`/api/admin/schemes/${scheme.id}`), {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ is_active: !scheme.is_active })
      });
      if (res.ok) {
        loadDashboardData();
      }
    } catch (err) {
      console.error('Toggle scheme failed:', err);
    }
  };

  const handleOpenAddScheme = () => {
    setEditingSchemeId(null);
    setSchemeForm({
      scheme_name: '',
      scheme_code: '',
      authority_level: 'Central',
      state_name: 'All India',
      description: '',
      eligibility_criteria: '',
      key_benefits: '',
      required_documents: '',
      official_portal_url: 'https://beneficiary.nha.gov.in',
      helpline_number: '14555',
      is_active: true
    });
    setSchemeModalOpen(true);
  };

  const handleOpenEditScheme = (scheme) => {
    setEditingSchemeId(scheme.id);
    setSchemeForm({
      scheme_name: scheme.scheme_name || '',
      scheme_code: scheme.scheme_code || '',
      authority_level: scheme.authority_level || 'Central',
      state_name: scheme.state_name || 'All India',
      description: scheme.description || '',
      eligibility_criteria: scheme.eligibility_criteria || '',
      key_benefits: scheme.key_benefits || '',
      required_documents: scheme.required_documents || '',
      official_portal_url: scheme.official_portal_url || 'https://beneficiary.nha.gov.in',
      helpline_number: scheme.helpline_number || '14555',
      is_active: scheme.is_active !== false
    });
    setSchemeModalOpen(true);
  };

  const handleSaveScheme = async (e) => {
    e.preventDefault();
    try {
      const url = editingSchemeId ? `/api/admin/schemes/${editingSchemeId}` : '/api/admin/schemes';
      const method = editingSchemeId ? 'PUT' : 'POST';
      const res = await fetch(apiUrl(url), {
        method,
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          ...schemeForm,
          official_portal_url: normalizePortalUrl(schemeForm.official_portal_url)
        })
      });
      if (res.ok) {
        setSchemeModalOpen(false);
        loadDashboardData();
      } else {
        const d = await res.json();
        alert(d.error || 'Failed to save scheme');
      }
    } catch (err) {
      alert('Failed to save scheme.');
    }
  };

  const handleOpenAddInsurance = () => {
    setEditingInsuranceId(null);
    setInsuranceForm({
      provider_name: '',
      policy_name: '',
      policy_type: 'Health Insurance',
      coverage_amount: '₹5,00,000',
      key_benefits: '',
      common_exclusions: '',
      claim_process_steps: '',
      official_link: 'https://irdai.gov.in'
    });
    setInsuranceModalOpen(true);
  };

  const handleOpenEditInsurance = (pol) => {
    setEditingInsuranceId(pol.id);
    setInsuranceForm({
      provider_name: pol.provider_name || '',
      policy_name: pol.policy_name || '',
      policy_type: pol.policy_type || 'Health Insurance',
      coverage_amount: pol.coverage_amount || '₹5,00,000',
      key_benefits: pol.key_benefits || '',
      common_exclusions: pol.common_exclusions || '',
      claim_process_steps: pol.claim_process_steps || '',
      official_link: pol.official_link || 'https://irdai.gov.in'
    });
    setInsuranceModalOpen(true);
  };

  const handleSaveInsurance = async (e) => {
    e.preventDefault();
    try {
      const url = editingInsuranceId ? `/api/admin/insurance/${editingInsuranceId}` : '/api/admin/insurance';
      const method = editingInsuranceId ? 'PUT' : 'POST';
      const res = await fetch(apiUrl(url), {
        method,
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({
          ...insuranceForm,
          official_link: normalizePortalUrl(insuranceForm.official_link)
        })
      });
      if (res.ok) {
        setInsuranceModalOpen(false);
        loadDashboardData();
      } else {
        const d = await res.json();
        alert(d.error || 'Failed to save insurance policy');
      }
    } catch (err) {
      alert('Failed to save insurance policy.');
    }
  };

  const handleDeleteInsurance = async (id) => {
    if (!window.confirm('Remove this insurance guide from the platform?')) return;
    try {
      const res = await fetch(apiUrl(`/api/admin/insurance/${id}`), {
        method: 'DELETE',
        headers: { 'Authorization': `Bearer ${token}` }
      });
      if (res.ok) loadDashboardData();
    } catch (err) {
      console.error(err);
    }
  };

  const chartData = stats ? [
    { name: tr('Users', 'उपयोगकर्ता', 'वापरकर्ते'), count: stats.total_users, fill: '#7c3aed' },
    { name: tr('Patients', 'मरीज़', 'रुग्ण'), count: stats.total_patients, fill: '#0284c7' },
    { name: tr('Doctors', 'डॉक्टर', 'डॉक्टर'), count: stats.total_doctors, fill: '#0d9488' },
    { name: tr('Appts', 'अपॉइंटमेंट', 'भेटी'), count: stats.total_appointments, fill: '#6366f1' },
    { name: tr('Facilities', 'सुविधाएं', 'सुविधा'), count: stats.total_facilities, fill: '#f59e0b' },
    { name: tr('Reports', 'रिपोर्ट', 'अहवाल'), count: stats.total_reports, fill: '#10b981' },
    { name: tr('Schemes', 'योजनाएं', 'योजना'), count: stats.total_schemes, fill: '#8b5cf6' },
  ] : [];

  const filteredPatients = enrolledPatients.filter(p => {
    const matchesUrgency = urgencyFilter === 'all' || p.urgency.toLowerCase() === urgencyFilter.toLowerCase();
    const matchesSearch = !patientSearch ||
      p.full_name.toLowerCase().includes(patientSearch.toLowerCase()) ||
      p.phone.includes(patientSearch) ||
      (p.village_town && p.village_town.toLowerCase().includes(patientSearch.toLowerCase()));
    return matchesUrgency && matchesSearch;
  });

  return (
    <div className="min-h-screen bg-slate-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Header */}
        <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
          <AdminPortalLogo size="lg" />

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => setActiveTab('schemes_insurance')}
              className="flex items-center gap-1.5 px-4 py-2.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-md shadow-emerald-600/20 transition-all shrink-0"
            >
              <Shield className="w-4 h-4" />
              <span>{tr('Schemes, Insurance & Golden Card', 'सरकारी योजनाएं, बीमा व गोल्डन कार्ड', 'शासकीय योजना, विमा व गोल्डन कार्ड')}</span>
            </button>

            <button
              onClick={() => {
                setActiveTab('load_data');
              }}
              className="flex items-center gap-1.5 px-4 py-2.5 bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white rounded-xl text-xs font-bold shadow-md shadow-purple-600/20 transition-all shrink-0"
            >
              <Upload className="w-4 h-4" />
              <span>{tr('Load Patient Lab Data', 'मरीज का लैब डेटा जोड़ें', 'रुग्णाचा लॅब डेटा भरा')}</span>
            </button>

            <button
              onClick={() => setFacilityModalOpen(true)}
              className="flex items-center gap-1.5 px-4 py-2.5 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-xl text-xs font-bold transition-colors shrink-0"
            >
              <Plus className="w-4 h-4 text-slate-600" />
              <span>{tr('Add Facility', 'सुविधा जोड़ें', 'सुविधा जोडा')}</span>
            </button>
          </div>
        </div>

        {/* Quick Stats Grid */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-7 gap-3">
            <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
              <span className="text-[11px] text-slate-500 font-bold block">{tr('Total Accounts', 'कुल खाते', 'एकूण खाती')}</span>
              <span className="text-xl font-black text-purple-700 mt-0.5 block">{stats.total_users}</span>
            </div>
            <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
              <span className="text-[11px] text-slate-500 font-bold block">{tr('Enrolled Patients', 'पंजीकृत मरीज', 'नोंदणीकृत रुग्ण')}</span>
              <span className="text-xl font-black text-sky-700 mt-0.5 block">{enrolledPatients.length || stats.total_patients}</span>
            </div>
            <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
              <span className="text-[11px] text-slate-500 font-bold block">{tr('Verified Doctors', 'सत्यापित डॉक्टर', 'प्रमाणित डॉक्टर')}</span>
              <span className="text-xl font-black text-teal-700 mt-0.5 block">{stats.total_doctors}</span>
            </div>
            <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
              <span className="text-[11px] text-slate-500 font-bold block">{tr('Appointments', 'अपॉइंटमेंट्स', 'भेटी (Appointments)')}</span>
              <span className="text-xl font-black text-indigo-700 mt-0.5 block">{stats.total_appointments}</span>
            </div>
            <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
              <span className="text-[11px] text-slate-500 font-bold block">{tr('Facilities', 'स्वास्थ्य केंद्र', 'आरोग्य केंद्रे')}</span>
              <span className="text-xl font-black text-amber-700 mt-0.5 block">{stats.total_facilities}</span>
            </div>
            <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
              <span className="text-[11px] text-slate-500 font-bold block">{tr('OCR Lab Reports', 'लैब रिपोर्ट्स', 'लॅब अहवाल')}</span>
              <span className="text-xl font-black text-emerald-700 mt-0.5 block">{stats.total_reports}</span>
            </div>
            <button
              type="button"
              onClick={() => setActiveTab('schemes_insurance')}
              className="bg-gradient-to-br from-emerald-50 to-amber-50 p-3.5 rounded-2xl border border-emerald-200 shadow-xs text-left hover:border-emerald-400 transition-all"
            >
              <span className="text-[11px] text-emerald-800 font-bold block">{tr('Schemes & Insurance', 'योजनाएं व बीमा', 'योजना व विमा')}</span>
              <span className="text-xl font-black text-emerald-900 mt-0.5 block">
                {adminSchemes.length || stats.total_schemes} + {adminInsurances.length || stats.total_insurance || 0}
              </span>
            </button>
            <div className="bg-white p-3.5 rounded-2xl border border-slate-200 shadow-xs">
              <span className="text-[11px] text-slate-500 font-bold block">{tr('Critical Triage', 'गंभीर मामले', 'अति गंभीर रुग्ण')}</span>
              <span className="text-xl font-black text-rose-700 mt-0.5 block">{patientStats.critical_count || 0}</span>
            </div>
          </div>
        )}

        {/* Tab Toggle Navigation */}
        <div className="flex items-center gap-1.5 bg-slate-200/70 p-1.5 rounded-2xl overflow-x-auto w-full">
          <button
            onClick={() => setActiveTab('patients')}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
              activeTab === 'patients' ? 'bg-white text-purple-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Users className="w-4 h-4 text-sky-600" />
            <span>{tr('Enrolled Patients & Urgency', 'पंजीकृत मरीज व प्राथमिकता', 'नोंदणीकृत रुग्ण व स्थिती')} ({enrolledPatients.length})</span>
          </button>

          <button
            onClick={() => setActiveTab('schemes_insurance')}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
              activeTab === 'schemes_insurance' ? 'bg-white text-emerald-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Shield className="w-4 h-4 text-emerald-600" />
            <span>{tr('Schemes, Insurance & Golden Card', 'योजनाएं, बीमा व गोल्डन कार्ड', 'योजना, विमा व गोल्डन कार्ड')} ({adminSchemes.length + adminInsurances.length})</span>
          </button>

          <button
            onClick={() => setActiveTab('load_data')}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
              activeTab === 'load_data' ? 'bg-white text-purple-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Database className="w-4 h-4 text-purple-600" />
            <span>{tr('Load / Upload Patient Data', 'मरीज डेटा अपलोड करें', 'रुग्ण डेटा अपलोड करा')}</span>
          </button>

          <button
            onClick={() => setActiveTab('overview')}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
              activeTab === 'overview' ? 'bg-white text-purple-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <BarChart3 className="w-4 h-4 text-indigo-600" />
            <span>{tr('Analytics & Charts', 'विश्लेषण व चार्ट', 'आकडेवारी व चार्ट्स')}</span>
          </button>

          <button
            onClick={() => setActiveTab('users')}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
              activeTab === 'users' ? 'bg-white text-purple-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <ShieldCheck className="w-4 h-4 text-emerald-600" />
            <span>{tr('User Accounts', 'उपयोगकर्ता खाते', 'वापरकर्ता खाती')}</span>
          </button>

          <button
            onClick={() => setActiveTab('logs')}
            className={`flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs font-bold transition-all whitespace-nowrap ${
              activeTab === 'logs' ? 'bg-white text-purple-900 shadow-xs' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Clock className="w-4 h-4 text-amber-600" />
            <span>{tr('Audit Trail', 'ऑडिट लॉग्स', 'तपासणी नोंदी (Audit)')}</span>
          </button>
        </div>

        {/* TAB 1: Enrolled Patients & Urgency */}
        {activeTab === 'patients' && (
          <div className="space-y-4">
            <div className="bg-white p-4 rounded-2xl border border-slate-200 shadow-xs flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div className="relative flex-1">
                <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  placeholder={tr('Filter enrolled patients by name, phone, village...', 'नाम, फोन या गांव से मरीज खोजें...', 'नाव, फोन किंवा गावावरून रुग्ण शोधा...')}
                  value={patientSearch}
                  onChange={(e) => setPatientSearch(e.target.value)}
                  className="w-full pl-9 pr-3 py-2 text-xs sm:text-sm rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                />
              </div>

              {/* Urgency Filter */}
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0">
                <span className="text-xs text-slate-500 font-semibold mr-1">{tr('Triage:', 'प्राथमिकता:', 'तातडी:')}</span>
                {['all', 'critical', 'severe', 'moderate', 'routine'].map((level) => (
                  <button
                    key={level}
                    onClick={() => setUrgencyFilter(level)}
                    className={`px-3 py-1 rounded-full text-xs font-bold capitalize transition-colors ${
                      urgencyFilter === level
                        ? 'bg-purple-700 text-white shadow-xs'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
                    }`}
                  >
                    {level === 'all' ? tr('All', 'सभी', 'सर्व') : translateTerm(level.charAt(0).toUpperCase() + level.slice(1), language)}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {filteredPatients.map((p) => (
                <div
                  key={p.id}
                  className="bg-white rounded-2xl border border-slate-200 p-5 shadow-xs hover:border-purple-300 transition-all flex flex-col justify-between"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <span className="text-[10px] font-bold text-slate-400">{tr('PATIENT', 'मरीज', 'रुग्ण')} #{p.id}</span>
                        <h3 className="font-bold text-base text-slate-900">{localizeName(p.full_name, language)}</h3>
                        <p className="text-xs text-slate-500">{p.email}</p>
                      </div>
                      <UrgencyBadge level={p.urgency} size="sm" />
                    </div>

                    <div className="text-xs text-slate-600 space-y-1 bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                      <p><span className="font-semibold text-slate-700">{tr('Demographics:', 'विवरण:', 'माहिती:')}</span> {translateTerm(p.gender, language)} &bull; {tr('Blood:', 'रक्त:', 'रक्तगट:')} {p.blood_group}</p>
                      <p><span className="font-semibold text-slate-700">{tr('Location:', 'स्थान:', 'ठिकाण:')}</span> {translateTerm(p.village_town || 'Sangli', language)}, {translateTerm(p.district, language)}</p>
                      <p><span className="font-semibold text-slate-700">{tr('Phone:', 'फोन:', 'फोन:')}</span> {p.phone || tr('None', 'उपलब्ध नहीं', 'नाही')}</p>
                      <p><span className="font-semibold text-slate-700">{tr('Chronic:', 'पुरानी बीमारी:', 'जुने आजार:')}</span> {p.chronic_conditions || tr('None', 'कोई नहीं', 'काहीही नाही')}</p>
                    </div>

                    {/* Latest Medical Report */}
                    {p.latest_report ? (
                      <div className="bg-sky-50/70 border border-sky-100 p-2.5 rounded-xl text-xs space-y-0.5">
                        <div className="flex items-center justify-between text-sky-900 font-bold">
                          <span>{tr('Latest Lab Report', 'नवीनतम लैब रिपोर्ट', 'अलीकडील अहवाल')}</span>
                          <span className="text-[10px] uppercase">{p.latest_report.modality}</span>
                        </div>
                        <p className="font-bold text-slate-800 truncate">{p.latest_report.title}</p>
                        <p className="text-slate-600 text-[11px]">{tr('Finding:', 'निष्कर्ष:', 'निष्कर्ष:')} {translateTerm(p.latest_report.condition_name, language)} ({translateTerm(p.latest_report.severity, language)})</p>
                      </div>
                    ) : (
                      <div className="bg-slate-50 border border-dashed border-slate-200 p-2.5 rounded-xl text-xs text-slate-500 text-center">
                        {tr('No lab reports on file', 'कोई लैब रिपोर्ट नहीं', 'कोणताही अहवाल नोंदवलेला नाही')}
                      </div>
                    )}
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 grid grid-cols-2 gap-2">
                    <button
                      onClick={() => handleOpenPatientHistory(p.id)}
                      className="py-1.5 px-2 bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold rounded-xl flex items-center justify-center gap-1"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      <span>{tr('History', 'इतिहास', 'इतिहास')}</span>
                    </button>

                    <button
                      onClick={() => {
                        setTargetPatientId(p.id.toString());
                        setActiveTab('load_data');
                      }}
                      className="py-1.5 px-2 bg-purple-50 hover:bg-purple-100 text-purple-800 border border-purple-200 text-xs font-bold rounded-xl flex items-center justify-center gap-1"
                    >
                      <Upload className="w-3.5 h-3.5" />
                      <span>{tr('Load Data', 'डेटा जोड़ें', 'डेटा भरा')}</span>
                    </button>
                  </div>
                </div>
              ))}

              {filteredPatients.length === 0 && (
                <div className="col-span-full bg-white rounded-2xl border border-slate-200 p-8 text-center">
                  <Users className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                  <p className="text-sm font-bold text-slate-700">{tr('No enrolled patients found', 'कोई पंजीकृत मरीज नहीं मिला', 'कोणतेही नोंदणीकृत रुग्ण आढळले नाहीत')}</p>
                  <p className="text-xs text-slate-500 mt-1">{tr('Try adjusting the urgency or search query.', 'कृपया खोज या प्राथमिकता फ़िल्टर बदलकर देखें।', 'कृपया शोध किंवा फिल्टर बदलून पहा.')}</p>
                </div>
              )}
            </div>
          </div>
        )}

        {/* TAB 2: Load / Upload Patient Data */}
        {activeTab === 'load_data' && (
          <div className="max-w-3xl mx-auto space-y-6">
            <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-xs space-y-4">
              <div>
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-purple-100 text-purple-800 text-xs font-bold mb-1">
                  <Database className="w-3.5 h-3.5" />
                  <span>{tr('Admin Clinical Data Loader', 'एडमिन क्लिनिकल डेटा लोडर', 'अॅडमिन वैद्यकीय डेटा लोडर')}</span>
                </div>
                <h2 className="text-xl font-black text-slate-900 tracking-tight">
                  {tr('Load & Store Lab Reports for Enrolled Patients', 'पंजीकृत मरीजों के लिए लैब रिपोर्ट जोड़ें और सहेजें', 'नोंदणीकृत रुग्णांसाठी लॅब अहवाल भरा व जतन करा')}
                </h2>
                <p className="text-xs text-slate-500">
                  {tr(
                    'Select any enrolled patient and either upload a real lab report (PDF/Image) or load clinical benchmark test results. Reports are immediately analyzed by OCR and saved directly to the patient\'s record.',
                    'किसी भी पंजीकृत मरीज को चुनें और वास्तविक लैब रिपोर्ट (PDF/फोटो) या नमूना रिपोर्ट अपलोड करें। सिस्टम तुरंत OCR विश्लेषण कर मरीज के रिकॉर्ड में सहेजेगा।',
                    'कोणत्याही नोंदणीकृत रुग्णाची निवड करून प्रत्यक्ष लॅब अहवाल (PDF/फोटो) किंवा नमुना अहवाल अपलोड करा. प्रणाली त्वरित OCR विश्लेषण करून अहवाल जतन करेल.'
                  )}
                </p>
              </div>

              {/* Feedback Alert */}
              {dataLoadResult && (
                <div className={`p-4 rounded-2xl text-xs flex items-start gap-3 border ${
                  dataLoadResult.success
                    ? 'bg-emerald-50 text-emerald-900 border-emerald-200'
                    : 'bg-rose-50 text-rose-900 border-rose-200'
                }`}>
                  {dataLoadResult.success ? (
                    <CheckCircle className="w-5 h-5 text-emerald-600 shrink-0 mt-0.5" />
                  ) : (
                    <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
                  )}
                  <div className="space-y-1 flex-1">
                    <p className="font-bold">{dataLoadResult.message}</p>
                    {dataLoadResult.report && (
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-emerald-800 pt-1">
                        <span>
                          {tr('Saved:', 'सहेजा गया:', 'जतन केले:')} #{dataLoadResult.report.id} &bull; {translateTerm(dataLoadResult.report.condition_name || dataLoadResult.report.title, language)} ({dataLoadResult.report.modality?.toUpperCase()}, {tr('Severity', 'गंभीरता', 'तीव्रता')}: {translateTerm(dataLoadResult.report.severity, language)})
                        </span>
                        <Link
                          to={`/analysis/${dataLoadResult.report.id}`}
                          state={{ report: dataLoadResult.report }}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-700 text-white font-bold hover:bg-emerald-800 transition-colors"
                        >
                          <Eye className="w-3 h-3" />
                          <span>{tr('Inspect in 3D', '3D में देखें', '3D मध्ये पहा')}</span>
                        </Link>
                      </div>
                    )}
                  </div>
                </div>
              )}

              <form onSubmit={handleLoadDataForPatient} className="space-y-5">
                {/* Step 1: Select Enrolled Patient */}
                <div className="space-y-1.5">
                  <label className="text-xs font-bold text-slate-700 block">
                    {tr('1. Target Enrolled Patient', '1. मरीज चुनें', '१. रुग्ण निवडा')}
                  </label>
                  <select
                    value={targetPatientId}
                    onChange={(e) => setTargetPatientId(e.target.value)}
                    className="w-full px-3 py-2.5 text-xs sm:text-sm font-semibold rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-purple-500/20 focus:border-purple-600"
                    required
                  >
                    <option value="">{tr('-- Choose an enrolled patient --', '-- पंजीकृत मरीज चुनें --', '-- नोंदणीकृत रुग्ण निवडा --')}</option>
                    {enrolledPatients.map((p) => (
                      <option key={p.id} value={p.id}>
                        {tr('Patient', 'मरीज', 'रुग्ण')} #{p.id}: {localizeName(p.full_name, language)} ({translateTerm(p.gender, language)}, {tr('Blood', 'रक्त', 'रक्तगट')}: {p.blood_group}, {translateTerm(p.urgency, language)})
                      </option>
                    ))}
                  </select>
                </div>

                {/* Step 2: Choose Data Source Method */}
                <div className="space-y-2">
                  <label className="text-xs font-bold text-slate-700 block">
                    {tr('2. Select Data Source Mode', '2. डेटा स्रोत चुनें', '२. डेटा स्रोत निवडा')}
                  </label>
                  <div className="grid grid-cols-3 gap-2">
                    <button
                      type="button"
                      onClick={() => setLoadMode('scenario')}
                      className={`p-3 rounded-2xl border text-xs font-bold flex flex-col items-center gap-1 transition-all ${
                        loadMode === 'scenario'
                          ? 'border-purple-600 bg-purple-50 text-purple-900 shadow-xs'
                          : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      <Sparkles className="w-4 h-4 text-purple-600" />
                      <span>{tr('Clinical Scenarios', 'क्लिनिकल नमूना', 'वैद्यकीय नमुना')}</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setLoadMode('file')}
                      className={`p-3 rounded-2xl border text-xs font-bold flex flex-col items-center gap-1 transition-all ${
                        loadMode === 'file'
                          ? 'border-purple-600 bg-purple-50 text-purple-900 shadow-xs'
                          : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      <Upload className="w-4 h-4 text-purple-600" />
                      <span>{tr('Upload File (PDF/Image)', 'फ़ाइल अपलोड (PDF/फोटो)', 'फाईल अपलोड (PDF/फोटो)')}</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => setLoadMode('text')}
                      className={`p-3 rounded-2xl border text-xs font-bold flex flex-col items-center gap-1 transition-all ${
                        loadMode === 'text'
                          ? 'border-purple-600 bg-purple-50 text-purple-900 shadow-xs'
                          : 'border-slate-200 bg-white text-slate-600 hover:bg-slate-50'
                      }`}
                    >
                      <FileText className="w-4 h-4 text-purple-600" />
                      <span>{tr('Manual OCR Text', 'टेक्स्ट दर्ज करें', 'मजकूर भरा')}</span>
                    </button>
                  </div>
                </div>

                {/* Mode A: Clinical Scenarios */}
                {loadMode === 'scenario' && (
                  <div className="space-y-2">
                    <label className="text-xs font-bold text-slate-700 block">
                      {tr('Choose Verified Diagnostic Profile', 'सत्यापित क्लिनिकल नमूना चुनें', 'प्रमाणित वैद्यकीय नमुना निवडा')}
                    </label>
                    <div className="space-y-2">
                      {clinicalScenarios.map((sc) => (
                        <label
                          key={sc.id}
                          className={`flex items-start gap-3 p-3 rounded-xl border cursor-pointer transition-all ${
                            selectedScenario === sc.id
                              ? 'border-purple-600 bg-purple-50/70 ring-1 ring-purple-500/20'
                              : 'border-slate-200 bg-white hover:bg-slate-50'
                          }`}
                        >
                          <input
                            type="radio"
                            name="scenario"
                            value={sc.id}
                            checked={selectedScenario === sc.id}
                            onChange={(e) => setSelectedScenario(e.target.value)}
                            className="mt-1 text-purple-600 focus:ring-purple-500"
                          />
                          <div className="space-y-0.5 flex-1">
                            <div className="flex items-center justify-between">
                              <span className="font-bold text-xs text-slate-900">{sc.title}</span>
                              <UrgencyBadge level={sc.severity} size="sm" />
                            </div>
                            <p className="text-[11px] text-slate-500 leading-snug">{sc.description}</p>
                          </div>
                        </label>
                      ))}
                    </div>
                  </div>
                )}

                {/* Mode B: File Upload */}
                {loadMode === 'file' && (
                  <div className="space-y-3 bg-slate-50 p-4 rounded-2xl border border-slate-200">
                    <div>
                      <label className="text-xs font-bold text-slate-700 block mb-1">{tr('Report Title (Optional)', 'रिपोर्ट शीर्षक (वैकल्पिक)', 'अहवालाचे शीर्षक (ऐच्छिक)')}</label>
                      <input
                        type="text"
                        placeholder="e.g. Skull / Hand X-Ray or Lipid Profile (defaults to file name)"
                        value={uploadTitle}
                        onChange={(e) => setUploadTitle(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                      />
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="text-xs font-bold text-slate-700 block mb-1">{tr('Diagnostic Modality', 'जांच प्रकार', 'तपासणी प्रकार')}</label>
                        <select
                          value={uploadModality}
                          onChange={(e) => setUploadModality(e.target.value)}
                          className="w-full px-3 py-2 text-xs rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                        >
                          <option value="">{tr('Auto-Detect (Smart AI)', 'स्वचालित पहचान (Smart AI)', 'स्वयंचलित ओळख (Smart AI)')}</option>
                          <option value="blood_test">{tr('Blood Test / Biochemistry', 'रक्त जांच / पैथोलॉजी', 'रक्त तपासणी / पॅथॉलॉजी')}</option>
                          <option value="ecg">{tr('Electrocardiogram (ECG)', 'ईसीजी (ECG)', 'ईसीजी (ECG)')}</option>
                          <option value="xray">{tr('Digital X-Ray', 'डिजिटल एक्स-रे (X-Ray)', 'डिजिटल एक्स-रे (X-Ray)')}</option>
                          <option value="mri">{tr('Magnetic Resonance Imaging (MRI)', 'एमआरआई (MRI)', 'एमआरआय (MRI)')}</option>
                          <option value="ct_scan">{tr('Computed Tomography (CT)', 'सीटी (CT) स्कैन', 'सीटी (CT) स्कॅन')}</option>
                          <option value="ultrasound">{tr('Ultrasound (USG)', 'अल्ट्रासाउंड (USG)', 'सोनोग्राफी (USG)')}</option>
                        </select>
                      </div>

                      <div>
                        <label className="text-xs font-bold text-slate-700 block mb-1">{tr('Bone Region (If X-Ray)', 'हड्डी का हिस्सा (यदि एक्स-रे हो)', 'हाडाचा भाग (एक्स-रे असल्यास)')}</label>
                        <select
                          value={uploadBonePart}
                          onChange={(e) => setUploadBonePart(e.target.value)}
                          className="w-full px-3 py-2 text-xs rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                        >
                          <option value="">{tr('Auto-Detect Bone Site (AI)', 'स्वचालित पहचान (AI)', 'स्वयंचलित ओळख (AI)')}</option>
                          <option value="skull">{tr('Skull / Jaw (Cranium)', 'खोपड़ी / जबड़ा', 'कवटी / जबडा')}</option>
                          <option value="thumb">{tr('Thumb (1st Ray)', 'अंगूठा (Thumb)', 'अंगठा (Thumb)')}</option>
                          <option value="hand">{tr('Hand / Fingers', 'हाथ / उंगलियां', 'हात / बोटे')}</option>
                          <option value="forearm">{tr('Wrist / Forearm', 'कलाई / अग्रबाहु', 'मनगट / हात')}</option>
                          <option value="arm">{tr('Upper Arm / Shoulder', 'ऊपरी बांह / कंधा', 'दंड / खांदा')}</option>
                          <option value="spine">{tr('Spine (Vertebrae)', 'रीढ़ की हड्डी', 'पाठीचा कणा')}</option>
                          <option value="ribs">{tr('Ribs / Thoracic Cage', 'पसलियां / छाती', 'बरगड्या / छाती')}</option>
                          <option value="femur">{tr('Femur / Thigh / Hip', 'जांघ / कूल्हा', 'मांडी / कंबर')}</option>
                          <option value="knee">{tr('Knee (Patella)', 'घुटना', 'गुडघा')}</option>
                          <option value="lower_leg">{tr('Lower Leg (Tibia / Fibula)', 'निचला पैर', 'नडगी / पाय')}</option>
                          <option value="foot">{tr('Foot / Ankle', 'पैर / टखना', 'पाऊल / घोटा')}</option>
                        </select>
                      </div>
                    </div>

                    <div>
                      <label className="text-xs font-bold text-slate-700 block mb-1">{tr('Select File (PDF, PNG, JPG)', 'फ़ाइल चुनें (PDF, PNG, JPG)', 'फाईल निवडा (PDF, PNG, JPG)')}</label>
                      <input
                        type="file"
                        accept=".pdf,.png,.jpg,.jpeg,.webp"
                        onChange={(e) => {
                          const f = e.target.files[0];
                          setUploadFile(f || null);
                          if (f && !uploadTitle) {
                            setUploadTitle(f.name.replace(/\.[^/.]+$/, ''));
                          }
                        }}
                        className="w-full text-xs text-slate-600 file:mr-3 file:py-2 file:px-4 file:rounded-xl file:border-0 file:text-xs file:font-bold file:bg-purple-100 file:text-purple-800 hover:file:bg-purple-200"
                        required={loadMode === 'file'}
                      />
                    </div>
                  </div>
                )}

                {/* Mode C: Manual Text */}
                {loadMode === 'text' && (
                  <div className="space-y-3 bg-slate-50 p-4 rounded-2xl border border-slate-200">
                    <div>
                      <label className="text-xs font-bold text-slate-700 block mb-1">{tr('Report Title', 'रिपोर्ट शीर्षक', 'अहवालाचे शीर्षक')}</label>
                      <input
                        type="text"
                        placeholder="e.g. Fasting Blood Sugar Test"
                        value={uploadTitle}
                        onChange={(e) => setUploadTitle(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                      />
                    </div>
                    <div>
                      <label className="text-xs font-bold text-slate-700 block mb-1">{tr('Diagnostic Modality', 'जांच प्रकार', 'तपासणी प्रकार')}</label>
                      <select
                        value={uploadModality}
                        onChange={(e) => setUploadModality(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                      >
                        <option value="">{tr('Auto-Detect (Smart AI)', 'स्वचालित पहचान (Smart AI)', 'स्वयंचलित ओळख (Smart AI)')}</option>
                        <option value="blood_test">{tr('Blood Test / Biochemistry', 'रक्त जांच', 'रक्त तपासणी')}</option>
                        <option value="ecg">{tr('Electrocardiogram (ECG)', 'ईसीजी (ECG)', 'ईसीजी (ECG)')}</option>
                        <option value="xray">{tr('Digital X-Ray', 'एक्स-रे (X-Ray)', 'एक्स-रे (X-Ray)')}</option>
                        <option value="mri">MRI</option>
                        <option value="ct_scan">CT</option>
                        <option value="ultrasound">{tr('Ultrasound', 'अल्ट्रासाउंड', 'सोनोग्राफी')}</option>
                      </select>
                    </div>
                    <div>
                      <label className="text-xs font-bold text-slate-700 block mb-1">{tr('Raw Report Content', 'रिपोर्ट टेक्स्ट', 'अहवाल मजकूर')}</label>
                      <textarea
                        rows={4}
                        placeholder={tr('Enter lab values, findings, or doctor impressions...', 'लैब मान या रिपोर्ट निष्कर्ष लिखें...', 'तपासणी मूल्ये किंवा निष्कर्ष लिहा...')}
                        value={manualText}
                        onChange={(e) => setManualText(e.target.value)}
                        className="w-full px-3 py-2 text-xs rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-purple-500/20"
                        required={loadMode === 'text'}
                      />
                    </div>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={isSubmittingData}
                  className="w-full py-3 px-4 rounded-xl font-bold text-xs sm:text-sm bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white shadow-md shadow-purple-600/20 transition-all flex items-center justify-center gap-2"
                >
                  {isSubmittingData ? (
                    <>
                      <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                      <span>{tr('Processing & Saving to Patient Record...', 'प्रोसेस कर सहेजा जा रहा है...', 'प्रक्रिया करून जतन करत आहोत...')}</span>
                    </>
                  ) : (
                    <>
                      <Database className="w-4 h-4" />
                      <span>{tr('Process & Save to Selected Patient', 'चयनित मरीज के रिकॉर्ड में सहेजें', 'निवडलेल्या रुग्णाच्या खात्यात जतन करा')}</span>
                    </>
                  )}
                </button>
              </form>
            </div>
          </div>
        )}

        {/* TAB 3: Analytics Overview */}
        {activeTab === 'overview' && stats && (
          <div className="space-y-6">
            <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-xs">
              <h3 className="text-sm font-bold text-slate-900 mb-4 flex items-center gap-2">
                <BarChart3 className="w-4 h-4 text-purple-600" />
                <span>{tr('Platform Metrics Distribution', 'प्लेटफ़ॉर्म आंकड़ों का वितरण', 'प्लॅटफॉर्म आकडेवारी वितरण')}</span>
              </h3>
              <div className="h-64 sm:h-72">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" vertical={false} stroke="#f1f5f9" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={{ borderRadius: '12px', fontSize: '12px' }} />
                    <Bar dataKey="count" radius={[8, 8, 0, 0]}>
                      {chartData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>
        )}

        {/* TAB 4: Users Directory */}
        {activeTab === 'users' && (
          <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900">{tr('User Accounts Directory', 'उपयोगकर्ता खाते सूची', 'वापरकर्ता खाते यादी')}</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs text-slate-600">
                <thead className="bg-slate-50 uppercase text-[10px] text-slate-400 font-bold border-b border-slate-100">
                  <tr>
                    <th className="py-3 px-3">{tr('User', 'उपयोगकर्ता', 'वापरकर्ता')}</th>
                    <th className="py-3 px-3">{tr('Role', 'भूमिका', 'भूमिका')}</th>
                    <th className="py-3 px-3">{tr('Phone', 'फोन', 'फोन')}</th>
                    <th className="py-3 px-3">{tr('Status', 'स्थिति', 'स्थिती')}</th>
                    <th className="py-3 px-3 text-right">{tr('Action', 'कार्रवाई', 'कृती')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 font-medium">
                  {usersList.map((u) => (
                    <tr key={u.id} className="hover:bg-slate-50">
                      <td className="py-3 px-3 font-bold text-slate-800">
                        {localizeName(u.full_name, language)}
                        <span className="block text-[10px] font-normal text-slate-500">{u.email}</span>
                      </td>
                      <td className="py-3 px-3">
                        <span className="capitalize px-2 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[10px] font-bold">
                          {translateTerm(u.role, language)}
                        </span>
                      </td>
                      <td className="py-3 px-3">{u.phone || 'N/A'}</td>
                      <td className="py-3 px-3">
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                          u.is_active ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                        }`}>
                          {u.is_active ? tr('Active', 'सक्रिय', 'सक्रिय') : tr('Deactivated', 'निष्क्रिय', 'बंद')}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-right">
                        {u.id !== user?.id && (
                          <button
                            onClick={() => handleToggleUserStatus(u.id)}
                            className="text-xs font-bold text-purple-700 hover:text-purple-800 hover:underline"
                          >
                            {u.is_active ? tr('Deactivate', 'निष्क्रिय करें', 'बंद करा') : tr('Activate', 'सक्रिय करें', 'सक्रिय करा')}
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB 5: Audit Logs */}
        {activeTab === 'logs' && (
          <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900">{tr('System Security Audit Trail', 'सिस्टम सुरक्षा ऑडिट लॉग', 'प्रणाली सुरक्षा तपासणी नोंदी')}</h3>
            <div className="space-y-2">
              {auditLogs.map((log) => (
                <div key={log.id} className="p-3 bg-slate-50 rounded-xl text-xs space-y-0.5 border border-slate-100">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-purple-900">{log.action}</span>
                    <span className="text-slate-400">{new Date(log.timestamp).toLocaleString()}</span>
                  </div>
                  <p className="text-slate-700">{log.details}</p>
                  <p className="text-[10px] text-slate-400">{tr('Target:', 'लक्ष्य:', 'नोंद:')} {log.target_table} #{log.record_id} &bull; IP: {log.ip_address}</p>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* TAB 6: Schemes, Insurance & Golden Card Console */}
        {activeTab === 'schemes_insurance' && (
          <div className="space-y-6">
            {/* Control Header Bar */}
            <div className="bg-white rounded-3xl p-6 border border-slate-200 shadow-xs flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-100 text-emerald-800 text-xs font-bold mb-1">
                  <Shield className="w-3.5 h-3.5" />
                  <span>{tr('Verified Welfare, Cashless Insurance & Golden Card Hub', 'सत्यापित सरकारी योजना, कैशलेस बीमा व गोल्डन कार्ड केंद्र', 'प्रमाणित शासकीय योजना, कॅशलेस विमा व गोल्डन कार्ड केंद्र')}</span>
                </div>
                <h2 className="text-xl font-black text-slate-900">
                  {tr('Manage Healthcare Schemes, Insurance Policies & Official Portals', 'स्वास्थ्य योजनाएं, बीमा पॉलिसियां और आधिकारिक पोर्टल प्रबंधित करें', 'आरोग्य योजना, विमा पॉलिसी आणि अधिकृत पोर्टल्स व्यवस्थापित करा')}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  {tr(
                    'Every scheme & policy provides both a direct external government link AND a guaranteed in-app Offline Official Dossier (in case a portal is slow or unreachable).',
                    'प्रत्येक योजना और पॉलिसी में सीधे सरकारी पोर्टल लिंक के साथ ऐप के अंदर पूर्ण विवरण भी उपलब्ध है।',
                    'प्रत्येक योजनेसोबत अधिकृत सरकारी लिंक तसेच अ‍ॅपमधील संपूर्ण ऑफलाइन माहिती उपलब्ध आहे.'
                  )}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Link
                  to={`/schemes?tab=${schemesSubTab}`}
                  className="flex items-center gap-1.5 px-3.5 py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 rounded-xl text-xs font-bold transition-colors"
                >
                  <Eye className="w-3.5 h-3.5 text-sky-600" />
                  <span>{tr('Open Patient View (/schemes)', 'मरीज दृश्य खोलें (/schemes)', 'रुग्ण विभाग पहा (/schemes)')}</span>
                </Link>
                <button
                  type="button"
                  onClick={handleOpenAddScheme}
                  className="flex items-center gap-1.5 px-3.5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-xs font-bold shadow-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{tr('Add Scheme', 'योजना जोड़ें', 'योजना जोडा')}</span>
                </button>
                <button
                  type="button"
                  onClick={handleOpenAddInsurance}
                  className="flex items-center gap-1.5 px-3.5 py-2 bg-sky-600 hover:bg-sky-700 text-white rounded-xl text-xs font-bold shadow-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{tr('Add Insurance', 'बीमा जोड़ें', 'विमा जोडा')}</span>
                </button>
              </div>
            </div>

            {/* Sub-tabs & Search */}
            <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-1.5 bg-slate-100 p-1 rounded-xl">
                <button
                  type="button"
                  onClick={() => setSchemesSubTab('schemes')}
                  className={`px-3.5 py-2 rounded-lg text-xs font-bold transition-all ${
                    schemesSubTab === 'schemes' ? 'bg-white text-emerald-800 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {tr('Government Schemes', 'सरकारी योजनाएं', 'शासकीय योजना')} ({adminSchemes.length})
                </button>
                <button
                  type="button"
                  onClick={() => setSchemesSubTab('insurance')}
                  className={`px-3.5 py-2 rounded-lg text-xs font-bold transition-all ${
                    schemesSubTab === 'insurance' ? 'bg-white text-sky-800 shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  {tr('Insurance Policies', 'बीमा पॉलिसियां', 'विमा पॉलिसी')} ({adminInsurances.length})
                </button>
                <button
                  type="button"
                  onClick={() => setSchemesSubTab('golden_card')}
                  className={`px-3.5 py-2 rounded-lg text-xs font-bold flex items-center gap-1.5 transition-all ${
                    schemesSubTab === 'golden_card'
                      ? 'bg-gradient-to-r from-amber-500 to-yellow-500 text-slate-950 shadow-xs'
                      : 'text-amber-700 hover:bg-amber-50'
                  }`}
                >
                  <CreditCard className="w-3.5 h-3.5" />
                  <span>{tr('Ayushman Golden Card Guide', 'आयुष्मान गोल्डन कार्ड गाइड', 'आयुष्मान गोल्डन कार्ड माहिती')}</span>
                </button>
              </div>

              {schemesSubTab !== 'golden_card' && (
                <div className="relative w-full md:w-80">
                  <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={schemeSearch}
                    onChange={(e) => setSchemeSearch(e.target.value)}
                    placeholder={tr('Search scheme, code, or policy...', 'योजना, कोड या पॉलिसी खोजें...', 'योजना, कोड किंवा पॉलिसी शोधा...')}
                    className="w-full pl-9 pr-3 py-2 text-xs rounded-xl border border-slate-200 focus:outline-none focus:ring-2 focus:ring-emerald-500/20"
                  />
                </div>
              )}
            </div>

            {/* Sub-tab A: Schemes */}
            {schemesSubTab === 'schemes' && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {adminSchemes
                  .filter(s => !schemeSearch ||
                    (s.scheme_name || '').toLowerCase().includes(schemeSearch.toLowerCase()) ||
                    (s.scheme_code || '').toLowerCase().includes(schemeSearch.toLowerCase()) ||
                    (s.description || '').toLowerCase().includes(schemeSearch.toLowerCase())
                  )
                  .map((rawScheme) => {
                    const s = localizeScheme(rawScheme, language);
                    const safeUrl = normalizePortalUrl(s.official_portal_url);
                    return (
                      <div key={s.id} className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs flex flex-col justify-between space-y-4">
                        <div className="space-y-2.5">
                          <div className="flex items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className={`text-[10px] font-black uppercase px-2.5 py-0.5 rounded-full ${
                                s.authority_level === 'Central' ? 'bg-blue-100 text-blue-800' : 'bg-emerald-100 text-emerald-800'
                              }`}>
                                {s.authority_level_display || s.authority_level} &bull; {s.state_name_display || s.state_name}
                              </span>
                              <span className="text-[11px] font-bold text-slate-500">{s.scheme_code}</span>
                            </div>
                            <button
                              type="button"
                              onClick={() => handleToggleSchemeActive(rawScheme)}
                              className={`text-[10px] font-black px-2.5 py-0.5 rounded-full border ${
                                s.is_active
                                  ? 'bg-emerald-50 text-emerald-700 border-emerald-200'
                                  : 'bg-slate-100 text-slate-500 border-slate-200'
                              }`}
                            >
                              {s.is_active ? tr('Active', 'सक्रिय', 'सक्रिय') : tr('Hidden', 'छिपा', 'लपवलेले')}
                            </button>
                          </div>

                          <h3 className="font-black text-base text-slate-900">{s.scheme_name}</h3>
                          <p className="text-xs text-slate-600 line-clamp-2">{s.description}</p>

                          <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-100 text-[11px] space-y-1">
                            <p><strong className="text-slate-700">{tr('Benefits:', 'लाभ:', 'फायदे:')}</strong> {s.key_benefits}</p>
                            <p><strong className="text-slate-700">{tr('Helpline:', 'हेल्पलाइन:', 'हेल्पलाइन:')}</strong> <a href={`tel:${s.helpline_number}`} className="text-emerald-700 font-bold hover:underline">{s.helpline_number}</a></p>
                            <p className="truncate"><strong className="text-slate-700">{tr('Portal URL:', 'पोर्टल लिंक:', 'पोर्टल लिंक:')}</strong> <span className="text-sky-700">{safeUrl}</span></p>
                          </div>
                        </div>

                        <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => setSelectedDossier({ type: 'scheme', data: s, safeUrl })}
                              className="px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-900 border border-emerald-200 rounded-xl text-[11px] font-bold flex items-center gap-1"
                            >
                              <BookOpen className="w-3.5 h-3.5" />
                              <span>{tr('In-App Guide', 'पूर्ण जानकारी', 'अ‍ॅपमधील माहिती')}</span>
                            </button>
                            <a
                              href={safeUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl text-[11px] font-bold flex items-center gap-1"
                            >
                              <span>{tr('Open Portal', 'पोर्टल खोलें', 'पोर्टल उघडा')}</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                            <button
                              type="button"
                              onClick={() => handleCopyUrl(safeUrl)}
                              className="px-2.5 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-[11px] font-bold flex items-center gap-1"
                              title="Copy Portal Link"
                            >
                              {copiedUrl === safeUrl ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
                              <span>{copiedUrl === safeUrl ? tr('Copied', 'कॉपी हुआ', 'कॉपी झाले') : tr('Copy', 'कॉपी', 'कॉपी')}</span>
                            </button>
                          </div>

                          <button
                            type="button"
                            onClick={() => handleOpenEditScheme(rawScheme)}
                            className="px-2.5 py-1.5 text-purple-700 hover:bg-purple-50 rounded-xl text-[11px] font-bold flex items-center gap-1"
                          >
                            <Edit3 className="w-3.5 h-3.5" />
                            <span>{tr('Edit', 'संपादित करें', 'बदल करा')}</span>
                          </button>
                        </div>
                      </div>
                    );
                  })}
              </div>
            )}

            {/* Sub-tab B: Insurance Policies */}
            {schemesSubTab === 'insurance' && (
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                {adminInsurances
                  .filter(ins => !schemeSearch ||
                    (ins.policy_name || '').toLowerCase().includes(schemeSearch.toLowerCase()) ||
                    (ins.provider_name || '').toLowerCase().includes(schemeSearch.toLowerCase()) ||
                    (ins.key_benefits || '').toLowerCase().includes(schemeSearch.toLowerCase())
                  )
                  .map((rawIns) => {
                    const ins = localizeInsurance(rawIns, language);
                    const safeUrl = normalizePortalUrl(ins.official_link);
                    return (
                      <div key={ins.id} className="bg-white rounded-2xl p-5 border border-slate-200 shadow-xs flex flex-col justify-between space-y-4">
                        <div className="space-y-2.5">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <span className="text-[10px] font-extrabold uppercase px-2.5 py-0.5 rounded-full bg-sky-50 text-sky-700">
                                {ins.policy_type}
                              </span>
                              <h3 className="font-black text-base text-slate-900 mt-1">{ins.policy_name}</h3>
                              <p className="text-[11px] text-slate-500">{ins.provider_name}</p>
                            </div>
                            <span className="text-xs font-black text-emerald-700 bg-emerald-50 px-2.5 py-1 rounded-xl shrink-0">
                              {ins.coverage_amount}
                            </span>
                          </div>

                          <div className="bg-slate-50 p-2.5 rounded-xl border border-slate-100 text-[11px] space-y-1">
                            <p><strong className="text-slate-700">{tr('Inclusions:', 'मुख्य लाभ:', 'समाविष्ट लाभ:')}</strong> {ins.key_benefits}</p>
                            <p><strong className="text-slate-700">{tr('Claim Steps:', 'क्लेम प्रक्रिया:', 'क्लेम प्रक्रिया:')}</strong> {ins.claim_process_steps}</p>
                            <p className="truncate"><strong className="text-slate-700">{tr('Regulatory URL:', 'आधिकारिक लिंक:', 'अधिकृत लिंक:')}</strong> <span className="text-sky-700">{safeUrl}</span></p>
                          </div>
                        </div>

                        <div className="pt-2 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => setSelectedDossier({ type: 'insurance', data: ins, safeUrl })}
                              className="px-3 py-1.5 bg-sky-50 hover:bg-sky-100 text-sky-900 border border-sky-200 rounded-xl text-[11px] font-bold flex items-center gap-1"
                            >
                              <BookOpen className="w-3.5 h-3.5" />
                              <span>{tr('In-App Claims Guide', 'क्लेम गाइड देखें', 'क्लेम माहिती पहा')}</span>
                            </button>
                            <a
                              href={safeUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="px-3 py-1.5 bg-sky-600 hover:bg-sky-700 text-white rounded-xl text-[11px] font-bold flex items-center gap-1"
                            >
                              <span>{tr('Open Official Link', 'लिंक खोलें', 'लिंक उघडा')}</span>
                              <ExternalLink className="w-3 h-3" />
                            </a>
                            <button
                              type="button"
                              onClick={() => handleCopyUrl(safeUrl)}
                              className="px-2.5 py-1.5 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-xl text-[11px] font-bold flex items-center gap-1"
                            >
                              {copiedUrl === safeUrl ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
                              <span>{copiedUrl === safeUrl ? tr('Copied', 'कॉपी हुआ', 'कॉपी झाले') : tr('Copy', 'कॉपी', 'कॉपी')}</span>
                            </button>
                          </div>

                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => handleOpenEditInsurance(rawIns)}
                              className="p-1.5 text-purple-700 hover:bg-purple-50 rounded-lg"
                              title="Edit Policy"
                            >
                              <Edit3 className="w-3.5 h-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteInsurance(rawIns.id)}
                              className="p-1.5 text-rose-600 hover:bg-rose-50 rounded-lg"
                              title="Delete Policy"
                            >
                              <Trash2 className="w-3.5 h-3.5" />
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })}
              </div>
            )}

            {/* Sub-tab C: Golden Card Info Hub */}
            {schemesSubTab === 'golden_card' && goldenCardInfo && (() => {
              const locGolden = localizeGoldenCard(goldenCardInfo, language);
              return (
              <div className="space-y-5">
                <div className="bg-gradient-to-br from-amber-500 via-yellow-500 to-amber-600 text-slate-950 rounded-3xl p-6 sm:p-8 shadow-lg">
                  <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                    <div>
                      <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-slate-950/15 text-slate-950 text-[11px] font-black uppercase">
                        <CreditCard className="w-3.5 h-3.5" />
                        <span>PM-JAY + MJPJAY + Vaya Vandana 70+</span>
                      </span>
                      <h3 className="text-2xl font-black mt-2">{locGolden.title}</h3>
                      <p className="text-sm font-bold text-slate-900/90 mt-1">{locGolden.coverage_limit}</p>
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {locGolden.official_portals?.map((p, idx) => (
                        <a
                          key={idx}
                          href={normalizePortalUrl(p.url)}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="px-3.5 py-2 bg-slate-950 text-amber-300 hover:bg-slate-900 rounded-xl text-xs font-bold inline-flex items-center gap-1.5 shadow-sm"
                        >
                          <span>{p.label}</span>
                          <ExternalLink className="w-3.5 h-3.5" />
                        </a>
                      ))}
                    </div>
                  </div>
                </div>

                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <div className="bg-white rounded-2xl p-5 border border-slate-200 space-y-3">
                    <h4 className="font-black text-sm text-slate-900">{tr('4-Step Golden Card Application & e-KYC', 'गोल्डन कार्ड आवेदन व ई-केवाईसी के 4 चरण', 'गोल्डन कार्ड अर्ज व e-KYC चे ४ सोपे टप्पे')}</h4>
                    <div className="space-y-2.5">
                      {locGolden.steps_to_apply?.map((st) => (
                        <div key={st.step} className="p-3 bg-amber-50/70 rounded-xl border border-amber-200/70 text-xs">
                          <p className="font-bold text-amber-950">{tr('Step', 'चरण', 'टप्पा')} {st.step}: {st.title}</p>
                          <p className="text-slate-700 mt-0.5">{st.desc}</p>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-4">
                    <div className="bg-white rounded-2xl p-5 border border-slate-200 space-y-2">
                      <h4 className="font-black text-sm text-slate-900">{tr('Who Qualifies & Required Documents', 'पात्रता व आवश्यक दस्तावेज़', 'पात्रता व आवश्यक कागदपत्रे')}</h4>
                      <ul className="list-disc pl-4 space-y-1 text-xs text-slate-700">
                        {locGolden.eligibility_groups?.map((g, i) => <li key={i}>{g}</li>)}
                      </ul>
                      <div className="pt-2 border-t border-slate-100">
                        <p className="text-[11px] font-black uppercase text-slate-500 mb-1">{tr('Documents Needed', 'आवश्यक दस्तावेज़', 'आवश्यक कागदपत्रे')}</p>
                        <ul className="list-disc pl-4 space-y-0.5 text-xs text-slate-700">
                          {locGolden.required_documents?.map((d, i) => <li key={i}>{d}</li>)}
                        </ul>
                      </div>
                    </div>

                    <div className="bg-white rounded-2xl p-5 border border-slate-200 space-y-2">
                      <h4 className="font-black text-sm text-slate-900">{tr('Empaneled Golden Card Desks (Sangli Region)', 'सांगली क्षेत्र के अधिकृत गोल्डन कार्ड केंद्र', 'सांगली जिल्ह्यातील गोल्डन कार्ड केंद्रे')}</h4>
                      <ul className="list-disc pl-4 space-y-1 text-xs text-slate-700">
                        {locGolden.local_kiosk_desks?.map((desk, i) => <li key={i}>{desk}</li>)}
                      </ul>
                      <p className="text-xs font-bold text-emerald-700 pt-1">
                        {tr('Toll-Free Helplines:', 'टोल-फ्री हेल्पलाइन:', 'टोल-फ्री हेल्पलाइन:')} {locGolden.helplines?.join(' • ')}
                      </p>
                    </div>
                  </div>
                </div>
              </div>
              );
            })()}
          </div>
        )}
      </div>

      {/* Patient History Modal */}
      {selectedPatientId && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-3xl w-full max-h-[90vh] flex flex-col shadow-2xl border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-purple-50/50">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-purple-600 text-white flex items-center justify-center font-bold">
                  <User className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="font-bold text-base text-slate-900">
                    {patientHistory?.patient?.full_name ? localizeName(patientHistory.patient.full_name, language) : tr('Enrolled Patient Record', 'पंजीकृत मरीज रिकॉर्ड', 'नोंदणीकृत रुग्ण नोंद')}
                  </h3>
                  <p className="text-xs text-slate-500">
                    {tr('Clinical Overview & Stored Medical Reports', 'क्लिनिकल विवरण व सहेजी गई रिपोर्ट्स', 'वैद्यकीय माहिती व जतन केलेले अहवाल')}
                  </p>
                </div>
              </div>

              <div className="flex items-center gap-2">
                {patientHistory?.urgency && (
                  <UrgencyBadge level={patientHistory.urgency} size="md" />
                )}
                <button
                  onClick={() => { setSelectedPatientId(null); setPatientHistory(null); }}
                  className="p-1 rounded-lg text-slate-400 hover:text-slate-700"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-6">
              {historyLoading ? (
                <div className="py-12 flex flex-col items-center justify-center gap-2">
                  <div className="w-8 h-8 border-4 border-purple-600 border-t-transparent rounded-full animate-spin" />
                  <p className="text-xs text-slate-500 font-semibold">{tr('Loading dossier...', 'रिकॉर्ड लोड हो रहा है...', 'तपशील लोड होत आहे...')}</p>
                </div>
              ) : (
                <>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    <div className="bg-slate-50 p-3 rounded-xl border border-slate-100">
                      <span className="text-[10px] uppercase font-bold text-slate-400 block">{tr('Gender & DOB', 'लिंग व जन्म तिथि', 'लिंग व जन्मतारीख')}</span>
                      <span className="font-bold text-slate-900">{translateTerm(patientHistory?.profile?.gender, language) || 'N/A'} ({patientHistory?.profile?.date_of_birth || 'N/A'})</span>
                    </div>
                    <div className="bg-slate-50 p-3 rounded-xl border border-slate-100">
                      <span className="text-[10px] uppercase font-bold text-slate-400 block">{tr('Blood Group', 'रक्त समूह', 'रक्तगट')}</span>
                      <span className="font-bold text-slate-900">{patientHistory?.profile?.blood_group || tr('Unknown', 'अज्ञात', 'माहीत नाही')}</span>
                    </div>
                    <div className="bg-slate-50 p-3 rounded-xl border border-slate-100">
                      <span className="text-[10px] uppercase font-bold text-slate-400 block">{tr('Location', 'स्थान', 'ठिकाण')}</span>
                      <span className="font-bold text-slate-900 truncate block">{translateTerm(patientHistory?.profile?.village_town || 'Sangli', language)}, {translateTerm(patientHistory?.profile?.district, language)}</span>
                    </div>
                    <div className="bg-slate-50 p-3 rounded-xl border border-slate-100">
                      <span className="text-[10px] uppercase font-bold text-slate-400 block">{tr('Emergency Contact', 'आपातकालीन संपर्क', 'आपत्कालीन संपर्क')}</span>
                      <span className="font-bold text-slate-900 truncate block">{patientHistory?.profile?.emergency_contact_phone || tr('None', 'उपलब्ध नहीं', 'नाही')}</span>
                    </div>
                  </div>

                  <div className="space-y-3">
                    <h4 className="font-bold text-sm text-slate-900 flex items-center gap-2">
                      <FileText className="w-4 h-4 text-purple-600" />
                      <span>{tr('Stored Lab Reports', 'सहेजी गई लैब रिपोर्ट्स', 'जतन केलेले लॅब अहवाल')} ({patientHistory?.reports?.length || 0})</span>
                    </h4>

                    {patientHistory?.reports && patientHistory.reports.length > 0 ? (
                      <div className="space-y-2">
                        {patientHistory.reports.map((rep) => (
                          <div key={rep.id} className="border border-slate-200 rounded-xl p-3 bg-white space-y-1.5 text-xs">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold text-slate-900">{translateTerm(rep.title, language)}</span>
                              <UrgencyBadge level={rep.severity} size="sm" />
                            </div>
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <p className="text-slate-600">
                                {tr('Modality:', 'प्रकार:', 'प्रकार:')} <span className="font-semibold uppercase">{rep.modality}</span> &bull; {tr('Condition:', 'स्थिति:', 'आजार:')} {translateTerm(rep.condition_name, language)}
                              </p>
                              <Link
                                to={`/analysis/${rep.id}`}
                                state={{ report: rep }}
                                className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-purple-50 text-purple-700 font-bold hover:bg-purple-100 border border-purple-200"
                              >
                                <Eye className="w-3 h-3" />
                                <span>{tr('Inspect 3D', '3D देखें', '3D पहा')}</span>
                              </Link>
                            </div>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-slate-500 bg-slate-50 p-4 rounded-xl text-center">
                        {tr('No lab reports recorded for this patient.', 'इस मरीज के लिए कोई रिपोर्ट दर्ज नहीं है।', 'या रुग्णासाठी कोणताही अहवाल नोंदवलेला नाही.')}
                      </p>
                    )}
                  </div>
                </>
              )}
            </div>

            <div className="px-6 py-3 border-t border-slate-200 bg-slate-50 flex justify-between items-center">
              <button
                onClick={() => {
                  setTargetPatientId(selectedPatientId.toString());
                  setSelectedPatientId(null);
                  setActiveTab('load_data');
                }}
                className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white font-bold text-xs rounded-xl flex items-center gap-1.5"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>{tr('Load Data for this Patient', 'इस मरीज का डेटा जोड़ें', 'या रुग्णाचा डेटा भरा')}</span>
              </button>

              <button
                onClick={() => setSelectedPatientId(null)}
                className="px-4 py-2 bg-slate-200 hover:bg-slate-300 text-slate-800 font-bold text-xs rounded-xl"
              >
                {tr('Close', 'बंद करें', 'बंद करा')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Add Facility Modal */}
      {facilityModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <form
            onSubmit={handleCreateFacility}
            className="bg-white rounded-3xl max-w-md w-full p-6 shadow-2xl border border-slate-200 space-y-4"
          >
            <div className="flex items-center justify-between">
              <h3 className="font-bold text-base text-slate-900">{tr('Add Healthcare Facility', 'स्वास्थ्य केंद्र जोड़ें', 'आरोग्य सुविधा जोडा')}</h3>
              <button
                type="button"
                onClick={() => setFacilityModalOpen(false)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-2 text-xs">
              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Facility Name', 'केंद्र का नाम', 'केंद्राचे नाव')}</label>
                <input
                  type="text"
                  placeholder="e.g. Sangli Diagnostic Center"
                  value={newFacility.name}
                  onChange={(e) => setNewFacility({ ...newFacility, name: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                  required
                />
              </div>

              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Facility Type', 'सुविधा प्रकार', 'सुविधेचा प्रकार')}</label>
                <select
                  value={newFacility.facility_type}
                  onChange={(e) => setNewFacility({ ...newFacility, facility_type: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                >
                  <option value="hospital">{tr('Hospital', 'अस्पताल', 'रुग्णालय')}</option>
                  <option value="clinic">{tr('Clinic', 'क्लिनिक', 'क्लिनिक')}</option>
                  <option value="pharmacy">{tr('Pharmacy', 'फार्मेसी / औषधि केंद्र', 'औषध दुकान')}</option>
                  <option value="diagnostic_lab">{tr('Diagnostic Lab', 'जांच प्रयोगशाला', 'पॅथॉलॉजी लॅब')}</option>
                </select>
              </div>

              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Address & Town', 'पता व शहर', 'पत्ता व शहर')}</label>
                <input
                  type="text"
                  placeholder={tr('Street / Landmark', 'सड़क / पहचान चिह्न', 'रस्ता / जवळची खूण')}
                  value={newFacility.address}
                  onChange={(e) => setNewFacility({ ...newFacility, address: e.target.value })}
                  className="w-full px-3 py-2 rounded-xl border border-slate-200"
                  required
                />
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setFacilityModalOpen(false)}
                className="px-4 py-2 bg-slate-100 text-slate-700 font-bold text-xs rounded-xl"
              >
                {tr('Cancel', 'रद्द करें', 'रद्द करा')}
              </button>
              <button
                type="submit"
                className="px-5 py-2 bg-sky-600 hover:bg-sky-700 text-white font-bold text-xs rounded-xl"
              >
                {tr('Save Facility', 'केंद्र सहेजें', 'सुविधा जतन करा')}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* In-App Official Dossier & Offline Portal Fallback Modal */}
      {selectedDossier && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <div className="bg-white rounded-3xl max-w-2xl w-full max-h-[88vh] flex flex-col shadow-2xl border border-slate-200 overflow-hidden">
            <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between bg-emerald-50/70">
              <div>
                <span className="text-[10px] font-black uppercase text-emerald-700 tracking-wider">
                  {selectedDossier.type === 'scheme'
                    ? tr('Government Scheme Official Dossier', 'सरकारी योजना आधिकारिक विवरण', 'शासकीय योजना अधिकृत माहिती')
                    : tr('Health Insurance Claim Guide', 'स्वास्थ्य बीमा क्लेम गाइड', 'आरोग्य विमा क्लेम मार्गदर्शक')}
                </span>
                <h3 className="font-black text-base text-slate-900">
                  {selectedDossier.type === 'scheme' ? selectedDossier.data.scheme_name : selectedDossier.data.policy_name}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedDossier(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-6 space-y-4 text-xs">
              {selectedDossier.type === 'scheme' ? (
                <>
                  <p className="text-slate-700 leading-relaxed">{selectedDossier.data.description}</p>
                  <div className="p-3.5 rounded-2xl bg-emerald-50 border border-emerald-200">
                    <h4 className="font-black text-emerald-900 mb-1">{tr('Coverage & Key Benefits', 'कवरेज व मुख्य लाभ', 'कव्हरेज व मुख्य फायदे')}</h4>
                    <p className="text-slate-700 leading-relaxed">{selectedDossier.data.key_benefits}</p>
                  </div>
                  <div className="p-3.5 rounded-2xl bg-sky-50 border border-sky-200">
                    <h4 className="font-black text-sky-900 mb-1">{tr('Eligibility Criteria', 'पात्रता नियम', 'पात्रता अटी')}</h4>
                    <p className="text-slate-700 leading-relaxed">{selectedDossier.data.eligibility_criteria}</p>
                  </div>
                  <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200">
                    <h4 className="font-black text-amber-900 mb-1">{tr('Required Documents & Desk Procedure', 'आवश्यक दस्तावेज़ व प्रक्रिया', 'आवश्यक कागदपत्रे व प्रक्रिया')}</h4>
                    <p className="text-slate-700 leading-relaxed">{selectedDossier.data.required_documents}</p>
                  </div>
                </>
              ) : (
                <>
                  <p className="font-bold text-slate-700">{tr('Provider:', 'प्रदाता:', 'प्रदाता:')} {selectedDossier.data.provider_name} &bull; {tr('Cover:', 'कवर:', 'कव्हरेज:')} {selectedDossier.data.coverage_amount}</p>
                  <div className="p-3.5 rounded-2xl bg-emerald-50 border border-emerald-200">
                    <h4 className="font-black text-emerald-900 mb-1">{tr('Key Inclusions', 'मुख्य लाभ', 'समाविष्ट लाभ')}</h4>
                    <p className="text-slate-700 leading-relaxed">{selectedDossier.data.key_benefits}</p>
                  </div>
                  <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200">
                    <h4 className="font-black text-rose-900 mb-1">{tr('Common Exclusions', 'अपवाद (क्या कवर नहीं है)', 'वगळलेले घटक')}</h4>
                    <p className="text-slate-700 leading-relaxed">{selectedDossier.data.common_exclusions}</p>
                  </div>
                  <div className="p-3.5 rounded-2xl bg-sky-50 border border-sky-200">
                    <h4 className="font-black text-sky-900 mb-1">{tr('Step-by-Step Cashless & Reimbursement Claim', 'कैशलेस व क्लेम प्रक्रिया', 'कॅशलेस व रिइम्बर्समेंट प्रक्रिया')}</h4>
                    <p className="text-slate-700 leading-relaxed">{selectedDossier.data.claim_process_steps}</p>
                  </div>
                </>
              )}

              <div className="p-3.5 rounded-2xl bg-slate-100 border border-slate-200 space-y-2">
                <p className="font-bold text-slate-800">{tr('Official Portal & Fallback Access', 'आधिकारिक पोर्टल लिंक', 'अधिकृत पोर्टल व लिंक')}</p>
                <p className="text-[11px] text-slate-600">
                  {tr('Direct Link:', 'सीधा लिंक:', 'थेट लिंक:')} <span className="font-mono text-sky-700 break-all">{selectedDossier.safeUrl}</span>
                </p>
                <div className="flex flex-wrap gap-2 pt-1">
                  <a
                    href={selectedDossier.safeUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="px-3.5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white font-bold rounded-xl inline-flex items-center gap-1.5"
                  >
                    <span>{tr('Open External Government Portal', 'बाहरी सरकारी पोर्टल खोलें', 'शासकीय पोर्टल उघडा')}</span>
                    <ExternalLink className="w-3.5 h-3.5" />
                  </a>
                  <button
                    type="button"
                    onClick={() => handleCopyUrl(selectedDossier.safeUrl)}
                    className="px-3.5 py-2 bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 font-bold rounded-xl inline-flex items-center gap-1.5"
                  >
                    <Copy className="w-3.5 h-3.5" />
                    <span>{copiedUrl === selectedDossier.safeUrl ? tr('URL Copied!', 'लिंक कॉपी हुआ!', 'लिंक कॉपी झाली!') : tr('Copy URL', 'लिंक कॉपी करें', 'लिंक कॉपी करा')}</span>
                  </button>
                  {selectedDossier.type === 'scheme' && selectedDossier.data.helpline_number && (
                    <a
                      href={`tel:${selectedDossier.data.helpline_number}`}
                      className="px-3.5 py-2 bg-amber-100 text-amber-900 font-bold rounded-xl inline-flex items-center gap-1.5"
                    >
                      <Phone className="w-3.5 h-3.5" />
                      <span>{tr('Call', 'कॉल', 'कॉल')} {selectedDossier.data.helpline_number}</span>
                    </a>
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Add / Edit Government Scheme Modal */}
      {schemeModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <form onSubmit={handleSaveScheme} className="bg-white rounded-3xl max-w-xl w-full max-h-[90vh] overflow-y-auto p-6 shadow-2xl border border-slate-200 space-y-3 text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <h3 className="font-black text-base text-slate-900">
                {editingSchemeId ? tr('Edit Government Scheme', 'सरकारी योजना संपादित करें', 'सरकारी योजना संपादित करा') : tr('Add Government Scheme', 'सरकारी योजना जोड़ें', 'सरकारी योजना जोडा')}
              </h3>
              <button type="button" onClick={() => setSchemeModalOpen(false)} className="text-slate-400 hover:text-slate-700"><X className="w-5 h-5" /></button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Scheme Name', 'योजना का नाम', 'योजनेचे नाव')}</label>
                <input type="text" required value={schemeForm.scheme_name} onChange={(e) => setSchemeForm({ ...schemeForm, scheme_name: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Scheme Code', 'योजना कोड', 'योजना कोड')}</label>
                <input type="text" required placeholder={tr('e.g. PMJAY-STATE', 'जैसे PMJAY-STATE', 'उदा. PMJAY-STATE')} value={schemeForm.scheme_code} onChange={(e) => setSchemeForm({ ...schemeForm, scheme_code: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Authority', 'प्राधिकरण', 'प्राधिकरण')}</label>
                <select value={schemeForm.authority_level} onChange={(e) => setSchemeForm({ ...schemeForm, authority_level: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200">
                  <option value="Central">{tr('Central', 'केंद्र', 'केंद्र')}</option>
                  <option value="State">{tr('State', 'राज्य', 'राज्य')}</option>
                </select>
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Official Portal URL', 'आधिकारिक पोर्टल URL', 'अधिकृत पोर्टल URL')}</label>
                <input type="text" required value={schemeForm.official_portal_url} onChange={(e) => setSchemeForm({ ...schemeForm, official_portal_url: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Helpline Number', 'हेल्पलाइन नंबर', 'हेल्पलाइन क्रमांक')}</label>
                <input type="text" value={schemeForm.helpline_number} onChange={(e) => setSchemeForm({ ...schemeForm, helpline_number: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Description', 'विवरण', 'वर्णन')}</label>
                <textarea rows={2} required value={schemeForm.description} onChange={(e) => setSchemeForm({ ...schemeForm, description: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Key Benefits & Coverage', 'मुख्य लाभ और कवरेज', 'मुख्य फायदे व संरक्षण')}</label>
                <textarea rows={2} required value={schemeForm.key_benefits} onChange={(e) => setSchemeForm({ ...schemeForm, key_benefits: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Eligibility Criteria', 'पात्रता मानदंड', 'पात्रता निकष')}</label>
                <textarea rows={2} required value={schemeForm.eligibility_criteria} onChange={(e) => setSchemeForm({ ...schemeForm, eligibility_criteria: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Required Documents', 'आवश्यक दस्तावेज़', 'आवश्यक कागदपत्रे')}</label>
                <input type="text" required value={schemeForm.required_documents} onChange={(e) => setSchemeForm({ ...schemeForm, required_documents: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setSchemeModalOpen(false)} className="px-4 py-2 bg-slate-100 rounded-xl font-bold text-slate-700">{tr('Cancel', 'रद्द करें', 'रद्द करा')}</button>
              <button type="submit" className="px-5 py-2 bg-emerald-600 hover:bg-emerald-700 text-white rounded-xl font-bold">{tr('Save Scheme', 'योजना सहेजें', 'योजना जतन करा')}</button>
            </div>
          </form>
        </div>
      )}

      {/* Add / Edit Insurance Modal */}
      {insuranceModalOpen && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
          <form onSubmit={handleSaveInsurance} className="bg-white rounded-3xl max-w-xl w-full max-h-[90vh] overflow-y-auto p-6 shadow-2xl border border-slate-200 space-y-3 text-xs">
            <div className="flex items-center justify-between pb-2 border-b border-slate-100">
              <h3 className="font-black text-base text-slate-900">
                {editingInsuranceId ? tr('Edit Insurance Guide', 'बीमा मार्गदर्शिका संपादित करें', 'विमा मार्गदर्शिका संपादित करा') : tr('Add Insurance Policy Guide', 'बीमा पॉलिसी मार्गदर्शिका जोड़ें', 'विमा पॉलिसी मार्गदर्शिका जोडा')}
              </h3>
              <button type="button" onClick={() => setInsuranceModalOpen(false)} className="text-slate-400 hover:text-slate-700"><X className="w-5 h-5" /></button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Policy Name', 'पॉलिसी का नाम', 'पॉलिसीचे नाव')}</label>
                <input type="text" required value={insuranceForm.policy_name} onChange={(e) => setInsuranceForm({ ...insuranceForm, policy_name: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Provider / Authority', 'प्रदाता / प्राधिकरण', 'प्रदाता / प्राधिकरण')}</label>
                <input type="text" required value={insuranceForm.provider_name} onChange={(e) => setInsuranceForm({ ...insuranceForm, provider_name: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div>
                <label className="font-bold text-slate-700 block mb-1">{tr('Coverage Amount', 'कवरेज राशि', 'संरक्षण रक्कम')}</label>
                <input type="text" required value={insuranceForm.coverage_amount} onChange={(e) => setInsuranceForm({ ...insuranceForm, coverage_amount: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Official Regulatory / Policy URL', 'आधिकारिक नियामक / पॉलिसी URL', 'अधिकृत नियामक / पॉलिसी URL')}</label>
                <input type="text" required value={insuranceForm.official_link} onChange={(e) => setInsuranceForm({ ...insuranceForm, official_link: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Key Benefits', 'मुख्य लाभ', 'मुख्य फायदे')}</label>
                <textarea rows={2} required value={insuranceForm.key_benefits} onChange={(e) => setInsuranceForm({ ...insuranceForm, key_benefits: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Common Exclusions', 'सामान्य अपवाद', 'सामान्य अपवाद')}</label>
                <textarea rows={2} required value={insuranceForm.common_exclusions} onChange={(e) => setInsuranceForm({ ...insuranceForm, common_exclusions: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
              <div className="sm:col-span-2">
                <label className="font-bold text-slate-700 block mb-1">{tr('Claim Process Steps', 'दावा प्रक्रिया के चरण', 'दावा प्रक्रियेचे टप्पे')}</label>
                <textarea rows={2} required value={insuranceForm.claim_process_steps} onChange={(e) => setInsuranceForm({ ...insuranceForm, claim_process_steps: e.target.value })} className="w-full px-3 py-2 rounded-xl border border-slate-200" />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setInsuranceModalOpen(false)} className="px-4 py-2 bg-slate-100 rounded-xl font-bold text-slate-700">{tr('Cancel', 'रद्द करें', 'रद्द करा')}</button>
              <button type="submit" className="px-5 py-2 bg-sky-600 hover:bg-sky-700 text-white rounded-xl font-bold">{tr('Save Policy', 'पॉलिसी सहेजें', 'पॉलिसी जतन करा')}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
