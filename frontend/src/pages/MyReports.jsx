import React, { useState, useEffect } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  FileText, Activity, Stethoscope, AlertTriangle, CheckCircle2,
  Calendar, Trash2, ExternalLink, ArrowRight, Upload, Filter,
  ShieldAlert, RefreshCw, Eye, Sparkles, Layers, LogIn, Lock
} from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';
import { useAuth } from '../context/AuthContext';
import { translateTerm } from '../utils/localizeContent';
import { apiFetch, extractApiError, formatNetworkError } from '../utils/api';
import { PatientPortalLogo, UrgencyBadge } from '../components/RoleBadges';

export default function MyReports() {
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState('');
  const [modalityFilter, setModalityFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [searchQuery, setSearchQuery] = useState('');

  const navigate = useNavigate();
  const { language, t, tr } = useLanguage();
  const { user, token, isAuthenticated } = useAuth();

  const fetchReports = async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      if (!token) {
        setReports([]);
        return;
      }
      const res = await apiFetch('/api/reports', {
        headers: { 'Authorization': `Bearer ${token}` },
        timeoutMs: 30000,
        actionLabel: 'loading medical reports'
      });
      if (res.ok) {
        const data = await res.json();
        setReports(data.reports || []);
      } else {
        setErrorMsg(await extractApiError(res, 'Could not load your medical reports.'));
        setReports([]);
      }
    } catch (err) {
      console.warn('Could not fetch user reports:', err);
      setErrorMsg(formatNetworkError(err, 'loading medical reports'));
      setReports([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchReports();
  }, [token]);

  const handleDeleteReport = async (reportId) => {
    if (!window.confirm('Are you sure you want to delete this report from your archive?')) {
      return;
    }

    try {
      if (token) {
        const res = await apiFetch(`/api/reports/${reportId}`, {
          method: 'DELETE',
          headers: { Authorization: `Bearer ${token}` },
          timeoutMs: 25000,
          actionLabel: 'deleting report'
        });
        if (!res.ok) {
          throw new Error(await extractApiError(res, 'Failed to delete report'));
        }
      }
      setReports(prev => prev.filter(r => r.id !== reportId));
    } catch (e) {
      console.warn(e);
      setErrorMsg(formatNetworkError(e, 'deleting report'));
    }
  };

  const filteredReports = reports.filter(r => {
    const rModality = (r.modality || r.report_type || '').toLowerCase();
    const rSeverity = (r.severity || '').toLowerCase();

    const matchesModality = modalityFilter === 'all' || rModality.includes(modalityFilter.toLowerCase());
    const matchesSeverity = severityFilter === 'all' || rSeverity === severityFilter.toLowerCase();
    const matchesSearch =
      searchQuery === '' ||
      (r.title && r.title.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (r.condition_name && r.condition_name.toLowerCase().includes(searchQuery.toLowerCase())) ||
      (r.affected_organ && r.affected_organ.toLowerCase().includes(searchQuery.toLowerCase()));

    return matchesModality && matchesSeverity && matchesSearch;
  });

  const getModalityIcon = (modality) => {
    const m = (modality || '').toLowerCase();
    if (m.includes('xray') || m.includes('x-ray')) return '🩻';
    if (m.includes('mri')) return '🧲';
    if (m.includes('ct')) return '🔄';
    if (m.includes('ultrasound') || m.includes('usg')) return '📡';
    if (m.includes('blood') || m.includes('pathology')) return '🩸';
    if (m.includes('ecg')) return '📈';
    return '📄';
  };

  return (
    <div className="min-h-screen bg-slate-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Header */}
        <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-6">
          <PatientPortalLogo size="lg" />

          <div className="shrink-0 flex items-center gap-3">
            <Link
              to="/upload"
              className="px-5 py-3 rounded-2xl bg-sky-600 hover:bg-sky-700 text-white font-bold text-xs sm:text-sm flex items-center gap-2 shadow-md shadow-sky-600/30 transition-all"
            >
              <Upload className="w-4 h-4" />
              <span>{tr('Upload New Report', 'नई रिपोर्ट अपलोड करें', 'नवीन अहवाल अपलोड करा')}</span>
            </Link>
          </div>
        </div>

        {!isAuthenticated && (
          <div className="bg-sky-50 border border-sky-200 rounded-2xl p-4 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <Lock className="w-5 h-5 text-sky-600 shrink-0" />
              <p className="text-xs text-sky-950">
                <span className="font-bold">{tr('Guest Mode:', 'अतिथि मोड:', 'अतिथी मोड:')}</span>{' '}
                {tr('Sign in to access your personal patient dossier and doctor-reviewed lab reports.', 'अपनी व्यक्तिगत रिपोर्ट्स और डॉक्टर समीक्षा देखने के लिए साइन इन करें।', 'तुमचे वैयक्तिक अहवाल आणि डॉक्टरांचे अभिप्राय पाहण्यासाठी साइन इन करा.')}
              </p>
            </div>
            <Link
              to="/login"
              className="px-4 py-1.5 rounded-xl bg-sky-600 text-white text-xs font-bold shrink-0 hover:bg-sky-700"
            >
              {t('nav_login')}
            </Link>
          </div>
        )}

        {errorMsg && (
          <div className="bg-rose-50 border border-rose-200 rounded-2xl p-4 text-xs sm:text-sm text-rose-700 font-semibold flex items-center justify-between gap-3">
            <span>{errorMsg}</span>
            <button
              type="button"
              onClick={fetchReports}
              className="px-3 py-1 rounded-lg bg-rose-100 hover:bg-rose-200 text-rose-800 text-xs font-bold shrink-0"
            >
              {tr('Retry', 'पुनः प्रयास करें', 'पुन्हा प्रयत्न करा')}
            </button>
          </div>
        )}

        {/* Filter & Search Bar */}
        <div className="bg-white rounded-2xl p-4 border border-slate-200 shadow-xs space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-12 gap-3">
            <div className="sm:col-span-6">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={tr('Search reports by title, condition, or affected organ...', 'शीर्षक, बीमारी या प्रभावित अंग से रिपोर्ट खोजें...', 'शीर्षक, आजार किंवा प्रभावित अवयवानुसार अहवाल शोधा...')}
                className="w-full px-4 py-2.5 rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-sky-500 text-xs sm:text-sm font-medium"
              />
            </div>

            <div className="sm:col-span-3">
              <select
                value={modalityFilter}
                onChange={(e) => setModalityFilter(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-sky-500 text-xs sm:text-sm font-medium bg-white"
              >
                <option value="all">{tr('All Modalities', 'सभी जांच प्रकार', 'सर्व तपासणी प्रकार')}</option>
                <option value="xray">{tr('X-Ray Scans', 'एक्स-रे स्कैन', 'एक्स-रे स्कॅन')}</option>
                <option value="mri">{tr('MRI Scans', 'एमआरआई (MRI)', 'एमआरआय (MRI)')}</option>
                <option value="ct">{tr('CT Scans', 'सीटी (CT) स्कैन', 'सीटी (CT) स्कॅन')}</option>
                <option value="ultrasound">{tr('Ultrasound (USG)', 'अल्ट्रासाउंड (USG)', 'सोनोग्राफी (USG)')}</option>
                <option value="blood">{tr('Blood & Pathology', 'रक्त व लैब जांच', 'रक्त व लॅब तपासणी')}</option>
                <option value="ecg">{tr('12-Lead ECG', 'ईसीजी (ECG)', 'ईसीजी (ECG)')}</option>
              </select>
            </div>

            <div className="sm:col-span-3">
              <select
                value={severityFilter}
                onChange={(e) => setSeverityFilter(e.target.value)}
                className="w-full px-3 py-2.5 rounded-xl border border-slate-300 focus:outline-none focus:ring-2 focus:ring-sky-500 text-xs sm:text-sm font-medium bg-white"
              >
                <option value="all">{tr('All Severities', 'सभी गंभीरता स्तर', 'सर्व तीव्रता पातळी')}</option>
                <option value="normal">{tr('Normal', 'सामान्य', 'सामान्य')}</option>
                <option value="mild">{tr('Mild', 'हल्का', 'सौम्य')}</option>
                <option value="moderate">{tr('Moderate', 'मध्यम', 'मध्यम')}</option>
                <option value="severe">{tr('Severe', 'गंभीर', 'गंभीर')}</option>
                <option value="critical">{tr('Critical', 'अति गंभीर', 'अति गंभीर')}</option>
              </select>
            </div>
          </div>
        </div>

        {/* Reports Grid */}
        {loading ? (
          <div className="p-12 text-center text-slate-500 text-sm">
            <RefreshCw className="w-8 h-8 animate-spin text-sky-600 mx-auto mb-2" />
            <span>{tr('Loading medical reports archive...', 'मेडिकल रिपोर्ट लोड हो रही हैं...', 'वैद्यकीय अहवाल लोड होत आहेत...')}</span>
          </div>
        ) : filteredReports.length === 0 ? (
          <div className="bg-white rounded-3xl p-12 text-center border border-slate-200 text-slate-500 space-y-3">
            <FileText className="w-12 h-12 text-slate-300 mx-auto" />
            <h3 className="font-bold text-base text-slate-800">{tr('No medical reports found', 'कोई मेडिकल रिपोर्ट नहीं मिली', 'कोणताही वैद्यकीय अहवाल आढळला नाही')}</h3>
            <p className="text-xs text-slate-500 max-w-sm mx-auto">
              {tr('No reports match your selected search or filter criteria.', 'आपकी खोज या फ़िल्टर के अनुसार कोई रिपोर्ट नहीं मिली।', 'तुमच्या शोधानुसार कोणताही अहवाल सापडला नाही.')}
            </p>
            <button
              onClick={() => {
                setModalityFilter('all');
                setSeverityFilter('all');
                setSearchQuery('');
              }}
              className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-xs font-bold text-slate-700"
            >
              {tr('Reset Filters', 'फ़िल्टर रीसेट करें', 'फिल्टर रीसेट करा')}
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            {filteredReports.map((item) => {
              const severity = item.severity || 'Moderate';
              const isCritical = severity.toLowerCase() === 'critical';
              const isSevere = severity.toLowerCase() === 'severe';
              const isModerate = severity.toLowerCase() === 'moderate';

              const severityColor = isCritical
                ? 'bg-rose-100 text-rose-800 border-rose-300'
                : isSevere
                ? 'bg-orange-100 text-orange-800 border-orange-300'
                : isModerate
                ? 'bg-amber-100 text-amber-800 border-amber-300'
                : 'bg-emerald-100 text-emerald-800 border-emerald-300';

              const organ = item.affected_organ || 'lungs';
              const specialist = item.specialist_recommended || 'General Physician';
              const condition = item.condition_name || item.title;

              return (
                <div
                  key={item.id}
                  className="bg-white rounded-3xl p-6 border border-slate-200 hover:border-sky-300 hover:shadow-md transition-all flex flex-col md:flex-row md:items-center justify-between gap-6"
                >
                  <div className="flex items-start gap-4">
                    <div className="w-14 h-14 rounded-2xl bg-slate-100 flex items-center justify-center text-3xl shrink-0 shadow-inner">
                      {getModalityIcon(item.modality || item.report_type)}
                    </div>

                    <div className="space-y-1.5">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 uppercase">
                          {item.modality || item.report_type}
                        </span>
                        <span className={`text-xs font-bold px-2.5 py-0.5 rounded-full border ${severityColor}`}>
                          {translateTerm(severity, language)}
                        </span>
                        <span className="text-xs text-slate-400 flex items-center gap-1">
                          <Calendar className="w-3.5 h-3.5" />
                          <span>{new Date(item.created_at || Date.now()).toLocaleDateString()}</span>
                        </span>
                      </div>

                      <h3 className="text-lg font-black text-slate-900">
                        {item.title}
                      </h3>

                      <p className="text-xs text-slate-600 line-clamp-2 max-w-2xl leading-relaxed">
                        {item.summary || tr('Clinical evaluation performed.', 'क्लिनिकल मूल्यांकन पूर्ण हुआ।', 'वैद्यकीय तपासणी पूर्ण झाली.')}
                      </p>

                      <div className="flex flex-wrap items-center gap-3 pt-1 text-xs">
                        <span className="font-semibold text-slate-700">
                          {tr('Affected Organ:', 'प्रभावित अंग:', 'प्रभावित अवयव:')} <span className="font-bold text-sky-700 uppercase">{organ}</span>
                        </span>
                        <span className="text-slate-300">&bull;</span>
                        <span className="font-semibold text-slate-700">
                          {tr('Recommended Specialist:', 'सुझाए गए विशेषज्ञ:', 'शिफारस तज्ज्ञ:')} <span className="font-bold text-teal-700">{translateTerm(specialist, language)}</span>
                        </span>
                      </div>
                    </div>
                  </div>

                  {/* Actions Column */}
                  <div className="shrink-0 flex flex-wrap md:flex-col items-center md:items-end gap-2">
                    <Link
                      to={`/analysis/${item.id}`}
                      state={{ report: item }}
                      className="w-full md:w-auto px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 text-white font-bold text-xs flex items-center justify-center gap-1.5 shadow-xs transition-all"
                    >
                      <Eye className="w-3.5 h-3.5" />
                      <span>{tr('View Full Analysis', 'पूरा विश्लेषण देखें', 'संपूर्ण विश्लेषण पहा')}</span>
                    </Link>

                    <Link
                      to={`/anatomy?organ=${encodeURIComponent(organ)}&condition=${encodeURIComponent(condition)}&severity=${encodeURIComponent(severity)}`}
                      className="w-full md:w-auto px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold text-xs flex items-center justify-center gap-1.5 transition-all"
                    >
                      <Activity className="w-3.5 h-3.5 text-sky-600" />
                      <span>{tr('Inspect in 3D', '3D में देखें', '3D मध्ये पहा')}</span>
                    </Link>

                    <Link
                      to={`/doctors?specialization=${encodeURIComponent(specialist)}&affected_organ=${encodeURIComponent(organ)}&severity=${encodeURIComponent(severity)}`}
                      className="w-full md:w-auto px-4 py-2 rounded-xl bg-teal-50 hover:bg-teal-100 text-teal-800 font-bold text-xs flex items-center justify-center gap-1.5 transition-all border border-teal-200"
                    >
                      <Stethoscope className="w-3.5 h-3.5 text-teal-600" />
                      <span>{tr('Find Doctor in Sangli', 'सांगली में डॉक्टर खोजें', 'सांगलीत डॉक्टर शोधा')}</span>
                    </Link>

                    <button
                      type="button"
                      onClick={() => handleDeleteReport(item.id)}
                      className="p-2 text-slate-400 hover:text-red-600 rounded-xl hover:bg-red-50 transition-colors"
                      title="Delete Report"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
