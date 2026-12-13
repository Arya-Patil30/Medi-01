import React, { useState, useEffect } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Calendar, FileText, User, HeartPulse, Clock, AlertTriangle,
  MapPin, CheckCircle, XCircle, Edit3, Shield, Phone, Sparkles, Plus, Mic
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';
import MedicalRecord3DVisualizer, { getRecommendedProcedure } from '../components/MedicalRecord3DVisualizer';
import { PatientPortalLogo } from '../components/RoleBadges';
import { apiUrl } from '../utils/api';
import { localizeReport, translateTerm, localizeName } from '../utils/localizeContent';

export default function PatientDashboard() {
  const { user, token, isAuthenticated, updateProfile } = useAuth();
  const { language, t, tr } = useLanguage();
  const navigate = useNavigate();

  const [appointments, setAppointments] = useState([]);
  const [reports, setReports] = useState([]);
  const [activeTab, setActiveTab] = useState('appointments'); // 'appointments', 'reports', 'twin3d', 'profile'
  const [loading, setLoading] = useState(true);

  // 3D Medical Record Visualizer Modal
  const [selectedRecord3D, setSelectedRecord3D] = useState(null);
  const [visualizerModalOpen, setVisualizerModalOpen] = useState(false);

  // Profile Edit Modal
  const [editModalOpen, setEditModalOpen] = useState(false);
  const [editFormData, setEditFormData] = useState({
    blood_group: '',
    allergies: '',
    chronic_conditions: '',
    emergency_contact_name: '',
    emergency_contact_phone: '',
    village_town: '',
    district: '',
    pin_code: '',
    height_cm: '',
    weight_kg: ''
  });

  useEffect(() => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }

    if (user?.profile) {
      setEditFormData({
        blood_group: user.profile.blood_group || '',
        allergies: user.profile.allergies || '',
        chronic_conditions: user.profile.chronic_conditions || '',
        emergency_contact_name: user.profile.emergency_contact_name || '',
        emergency_contact_phone: user.profile.emergency_contact_phone || '',
        village_town: user.profile.village_town || '',
        district: user.profile.district || '',
        pin_code: user.profile.pin_code || '',
        height_cm: user.profile.height_cm || '',
        weight_kg: user.profile.weight_kg || ''
      });
    }

    // Fetch user appointments
    fetch(apiUrl('/api/appointments'), {
      headers: { 'Authorization': `Bearer ${token}` }
    })
      .then(res => (res.ok ? res.json() : { appointments: [] }))
      .then(data => setAppointments(data.appointments || []))
      .catch(err => console.error(err));

    // Fetch user medical reports
    fetch(apiUrl('/api/reports'), {
      headers: { 'Authorization': `Bearer ${token}` }
    })
      .then(res => (res.ok ? res.json() : { reports: [] }))
      .then(data => setReports(data.reports || []))
      .catch(err => console.error(err))
      .finally(() => setLoading(false));
  }, [isAuthenticated, token, user]);

  const handleUpdateStatus = async (apptId, newStatus) => {
    try {
      const res = await fetch(apiUrl(`/api/appointments/${apptId}/status`), {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`
        },
        body: JSON.stringify({ status: newStatus })
      });
      if (res.ok) {
        setAppointments(prev => prev.map(a => a.id === apptId ? { ...a, status: newStatus } : a));
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleProfileSubmit = async (e) => {
    e.preventDefault();
    try {
      await updateProfile(editFormData);
      setEditModalOpen(false);
    } catch (err) {
      alert(err.message);
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 py-8 px-4 sm:px-6 lg:px-8">
      <div className="max-w-7xl mx-auto space-y-6">
        {/* Brand Phase Logo */}
        <div className="bg-white rounded-3xl p-5 border border-slate-200 shadow-xs flex items-center justify-between">
          <PatientPortalLogo size="lg" />
          <Link
            to="/upload"
            className="flex items-center gap-1.5 px-4 py-2 bg-sky-600 hover:bg-sky-700 text-white rounded-xl text-xs font-bold shadow-xs transition-colors"
          >
            <Plus className="w-4 h-4" />
            <span>{tr('Upload New Lab Report', 'नई रिपोर्ट अपलोड करें', 'नवीन अहवाल अपलोड करा')}</span>
          </Link>
        </div>

        {/* User Welcome Banner */}
        <div className="bg-gradient-to-r from-sky-700 via-sky-600 to-teal-600 rounded-3xl p-6 sm:p-8 text-white shadow-xl flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="flex items-start sm:items-center gap-4">
            <div className="w-16 h-16 rounded-2xl bg-white/20 backdrop-blur-md flex items-center justify-center text-white text-2xl font-black shrink-0 shadow-md">
              {user?.full_name?.charAt(0) || 'P'}
            </div>
            <div>
              <div className="flex items-center gap-2">
                <span className="text-xs uppercase font-extrabold tracking-wider bg-white/20 px-2.5 py-0.5 rounded-full">
                  {tr('Patient Health Dashboard', 'रोगी स्वास्थ्य डैशबोर्ड', 'रुग्ण आरोग्य डॅशबोर्ड')}
                </span>
                {user?.profile?.blood_group && (
                  <span className="text-xs font-black bg-rose-500/90 text-white px-2 py-0.5 rounded-full">
                    {tr('Blood:', 'रक्त समूह:', 'रक्तगट:')} {user.profile.blood_group}
                  </span>
                )}
              </div>
              <h1 className="text-2xl sm:text-3xl font-black tracking-tight mt-1">
                {localizeName(user?.full_name, language)}
              </h1>
              <p className="text-xs sm:text-sm text-sky-100 flex items-center gap-2 mt-1">
                <span>{user?.email}</span>
                <span>•</span>
                <span>{user?.phone || tr('Mobile not registered', 'मोबाइल पंजीकृत नहीं', 'मोबाईल नोंदवलेला नाही')}</span>
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            <button
              type="button"
              onClick={() => window.dispatchEvent(new CustomEvent('medikiosk:open-assistant', { detail: { startVoice: true } }))}
              className="flex items-center gap-1.5 px-4 py-2 bg-emerald-500 hover:bg-emerald-400 text-white rounded-xl text-xs font-bold shadow-md transition-colors"
            >
              <Mic className="w-3.5 h-3.5" />
              <span>{tr('Voice Assistant', 'वॉइस सहायक', 'व्हॉइस सहाय्यक')}</span>
            </button>
            <button
              onClick={() => setEditModalOpen(true)}
              className="flex items-center gap-1.5 px-4 py-2 bg-white/10 hover:bg-white/20 text-white border border-white/20 rounded-xl text-xs font-bold transition-colors"
            >
              <Edit3 className="w-3.5 h-3.5" />
              <span>{tr('Edit Medical Profile', 'प्रोफ़ाइल संपादित करें', 'माहिती बदला')}</span>
            </button>
            <Link
              to="/doctors"
              className="flex items-center gap-1.5 px-4 py-2 bg-white text-sky-800 hover:bg-sky-50 rounded-xl text-xs font-bold shadow-md transition-colors"
            >
              <Plus className="w-3.5 h-3.5" />
              <span>{tr('New Appointment', 'नई अपॉइंटमेंट', 'नवीन अपॉइंटमेंट')}</span>
            </Link>
          </div>
        </div>

        {/* Quick Stats Grid */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div className="bg-white p-5 rounded-3xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-500 font-bold block">
              {language === 'mr' ? 'एकूण भेटी (Appointments)' : language === 'hi' ? 'कुल नियुक्तियां' : 'Total Appointments'}
            </span>
            <span className="text-2xl font-black text-slate-900 mt-1 block">{appointments.length}</span>
          </div>
          <div className="bg-white p-5 rounded-3xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-500 font-bold block">
              {language === 'mr' ? 'सक्रिय भेटी' : language === 'hi' ? 'सक्रिय परामर्श' : 'Active Consultations'}
            </span>
            <span className="text-2xl font-black text-sky-600 mt-1 block">
              {appointments.filter(a => a.status === 'booked' || a.status === 'rescheduled').length}
            </span>
          </div>
          <div className="bg-white p-5 rounded-3xl border border-slate-200 shadow-sm">
            <span className="text-xs text-slate-500 font-bold block">
              {language === 'mr' ? 'तपासणी अहवाल (Reports)' : language === 'hi' ? 'जांच रिपोर्ट्स' : 'Medical Reports'}
            </span>
            <span className="text-2xl font-black text-teal-600 mt-1 block">{reports.length}</span>
          </div>
          <div className="bg-rose-50/60 p-5 rounded-3xl border border-rose-200 shadow-sm">
            <span className="text-xs text-rose-700 font-bold block">
              {language === 'mr' ? 'रुग्णवाहिका आपत्कालीन' : language === 'hi' ? 'एम्बुलेंस आपातकालीन' : 'Ambulance Emergency'}
            </span>
            <a href="tel:108" className="text-2xl font-black text-rose-700 mt-1 block hover:underline">108</a>
          </div>
        </div>

        {/* Tab Navigation */}
        <div className="flex items-center gap-2 bg-slate-200/70 p-1.5 rounded-2xl w-fit flex-wrap">
          <button
            onClick={() => setActiveTab('appointments')}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-black transition-all ${
              activeTab === 'appointments' ? 'bg-white text-sky-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Calendar className="w-3.5 h-3.5" />
            <span>
              {language === 'mr' ? `माझ्या भेटी (${appointments.length})` : language === 'hi' ? `मेरी नियुक्तियां (${appointments.length})` : `My Consultations (${appointments.length})`}
            </span>
          </button>
          <button
            onClick={() => setActiveTab('reports')}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-black transition-all ${
              activeTab === 'reports' ? 'bg-white text-teal-700 shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <FileText className="w-3.5 h-3.5" />
            <span>
              {language === 'mr' ? `माझे अहवाल (${reports.length})` : language === 'hi' ? `मेरी रिपोर्ट्स (${reports.length})` : `My Lab Reports (${reports.length})`}
            </span>
          </button>
          <button
            onClick={() => setActiveTab('twin3d')}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-black transition-all ${
              activeTab === 'twin3d' ? 'bg-gradient-to-r from-sky-600 to-indigo-600 text-white shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <Sparkles className="w-3.5 h-3.5 text-amber-300" />
            <span>
              {language === 'mr' ? '३D वैद्यकीय मॉडेल' : language === 'hi' ? '3D मेडिकल मॉडल' : '3D Medical Record'}
            </span>
          </button>
          <button
            onClick={() => setActiveTab('profile')}
            className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-xs font-black transition-all ${
              activeTab === 'profile' ? 'bg-white text-slate-800 shadow-sm' : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <User className="w-3.5 h-3.5" />
            <span>
              {language === 'mr' ? 'आरोग्य माहिती व इतिहास' : language === 'hi' ? 'स्वास्थ्य इतिहास' : 'Health History & Vitals'}
            </span>
          </button>
        </div>

        {/* Tab 1: Appointments List */}
        {activeTab === 'appointments' && (
          <div className="space-y-4">
            {appointments.length === 0 ? (
              <div className="bg-white rounded-2xl p-12 text-center border border-slate-200 space-y-3">
                <Calendar className="w-12 h-12 text-slate-300 mx-auto" />
                <h3 className="font-bold text-base text-slate-800">{tr('No appointments scheduled yet.', 'अभी कोई अपॉइंटमेंट बुक नहीं है।', 'अद्याप कोणतीही भेट निश्चित केलेली नाही.')}</h3>
                <p className="text-xs text-slate-500 max-w-sm mx-auto">
                  {tr('Find certified cardiologists, physicians, and pediatricians in your town and schedule a consultation.', 'अपने शहर के प्रमाणित विशेषज्ञ डॉक्टर खोजें और अपॉइंटमेंट बुक करें।', 'तुमच्या शहरातील प्रमाणित तज्ज्ञ डॉक्टर शोधा आणि भेट निश्चित करा.')}
                </p>
                <Link
                  to="/doctors"
                  className="inline-flex items-center gap-2 px-4 py-2 bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold rounded-xl shadow-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{t('nav_doctors')}</span>
                </Link>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {appointments.map(appt => {
                  const isCancelled = appt.status === 'cancelled';
                  const isCompleted = appt.status === 'completed';

                  return (
                    <div
                      key={appt.id}
                      className={`bg-white rounded-2xl p-6 border shadow-sm space-y-3 transition-all ${
                        isCancelled ? 'opacity-60 border-slate-200' : 'border-slate-200 hover:border-slate-300'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-2">
                        <span className="text-[11px] font-bold text-slate-400">
                          Appt #{appt.id}
                        </span>
                        <span className={`text-[10px] font-extrabold uppercase px-2.5 py-0.5 rounded-full ${
                          appt.status === 'booked'
                            ? 'bg-sky-100 text-sky-800'
                            : appt.status === 'rescheduled'
                            ? 'bg-amber-100 text-amber-800'
                            : isCompleted
                            ? 'bg-emerald-100 text-emerald-800'
                            : 'bg-slate-100 text-slate-600'
                        }`}>
                          {appt.status}
                        </span>
                      </div>

                      <div>
                        <h3 className="font-extrabold text-base text-slate-900">
                          {localizeName(appt.doctor_name, language)}
                        </h3>
                        <p className="text-xs font-semibold text-slate-500">
                          {translateTerm(appt.doctor_specialization, language)} • {translateTerm(appt.doctor_location, language)}
                        </p>
                      </div>

                      <div className="bg-slate-50 p-3 rounded-xl border border-slate-100 flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2">
                          <Calendar className="w-4 h-4 text-sky-600" />
                          <span className="font-bold text-slate-800">{appt.appointment_date}</span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Clock className="w-4 h-4 text-slate-400" />
                          <span className="font-semibold text-slate-700">{appt.time_slot}</span>
                        </div>
                      </div>

                      {appt.symptoms_description && (
                        <p className="text-xs text-slate-600">
                          <strong className="text-slate-700 font-semibold">{tr('Symptoms:', 'लक्षण:', 'लक्षणे:')} </strong>
                          {appt.symptoms_description}
                        </p>
                      )}

                      {!isCancelled && !isCompleted && (
                        <div className="pt-2 flex items-center justify-end gap-2 border-t border-slate-100">
                          <button
                            onClick={() => handleUpdateStatus(appt.id, 'cancelled')}
                            className="px-3 py-1.5 text-xs font-bold text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                          >
                            {tr('Cancel Visit', 'अपॉइंटमेंट रद्द करें', 'भेट रद्द करा')}
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )}

        {/* Tab 2: Reports List */}
        {activeTab === 'reports' && (
          <div className="space-y-4">
            {reports.length === 0 ? (
              <div className="bg-white rounded-2xl p-12 text-center border border-slate-200 space-y-3">
                <FileText className="w-12 h-12 text-slate-300 mx-auto" />
                <h3 className="font-bold text-base text-slate-800">{tr('No medical reports uploaded yet.', 'अभी कोई मेडिकल रिपोर्ट अपलोड नहीं हुई है।', 'अद्याप कोणताही वैद्यकीय अहवाल अपलोड केलेला नाही.')}</h3>
                <p className="text-xs text-slate-500 max-w-sm mx-auto">
                  {tr('Upload your blood tests or lab documents to extract parameters and view simple language summaries.', 'सरल भाषा में रिपोर्ट समझने के लिए अपनी लैब रिपोर्ट या एक्स-रे अपलोड करें।', 'सोप्या भाषेत अहवाल समजून घेण्यासाठी लॅब अहवाल किंवा एक्स-रे अपलोड करा.')}
                </p>
                <Link
                  to="/reports"
                  className="inline-flex items-center gap-2 px-4 py-2 bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold rounded-xl shadow-xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>{tr('Upload Lab Report', 'रिपोर्ट अपलोड करें', 'अहवाल अपलोड करा')}</span>
                </Link>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {reports.map(rep => (
                  <div key={rep.id} className="bg-white rounded-2xl p-6 border border-slate-200 shadow-sm space-y-3">
                    <div className="flex items-center justify-between gap-2 border-b border-slate-100 pb-2">
                      <span className="text-[11px] font-bold text-teal-700 bg-teal-50 px-2 py-0.5 rounded-full">
                        {rep.report_type}
                      </span>
                      <span className="text-xs text-slate-400">
                        {rep.uploaded_at ? new Date(rep.uploaded_at).toLocaleDateString() : ''}
                      </span>
                    </div>

                    <h3 className="font-black text-base text-slate-900">{rep.title}</h3>

                    {rep.multilingual_summary && (
                      <p className="text-xs text-slate-600 leading-relaxed bg-slate-50 p-2.5 rounded-xl border border-slate-100">
                        {rep.multilingual_summary[language] || rep.multilingual_summary.en}
                      </p>
                    )}

                    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 pt-3 border-t border-slate-100">
                      <button
                        onClick={() => {
                          setSelectedRecord3D(rep);
                          setVisualizerModalOpen(true);
                        }}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 bg-gradient-to-r from-sky-50 to-indigo-50 hover:from-sky-100 hover:to-indigo-100 text-sky-800 text-xs font-black rounded-xl transition-all border border-sky-200 shadow-xs"
                      >
                        <Sparkles className="w-3.5 h-3.5 text-sky-600" />
                        <span>{tr('View 3D Anatomical Record', '3D शरीर रिकॉर्ड देखें', '3D शरीर नोंदी पहा')}</span>
                      </button>

                      <Link
                        to="/reports"
                        className="text-teal-700 hover:text-teal-800 font-bold"
                      >
                        {tr('Open Full Analysis →', 'पूरा विश्लेषण खोलें →', 'संपूर्ण विश्लेषण पहा →')}
                      </Link>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Tab: 3D Medical Twin / Anatomical Record Visualizer */}
        {activeTab === 'twin3d' && (
          <div className="space-y-4">
            <div className="bg-white rounded-2xl p-6 border border-slate-200 shadow-sm flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-sky-50 text-sky-800 text-xs font-bold mb-2">
                  <Sparkles className="w-3.5 h-3.5" />
                  <span>{tr('Interactive Patient 3D Health Twin', 'इंटरैक्टिव मरीज़ 3D स्वास्थ्य ट्विन', 'इंटरअॅक्टिव्ह रुग्ण 3D आरोग्य ट्विन')}</span>
                </div>
                <h3 className="text-xl sm:text-2xl font-black text-slate-900">
                  {tr(
                    `${user?.full_name}'s 3D Anatomical Health Record`,
                    `${localizeName(user?.full_name, language)} का 3D शारीरिक स्वास्थ्य रिकॉर्ड`,
                    `${localizeName(user?.full_name, language)} यांचा 3D शारीरिक आरोग्य अहवाल`
                  )}
                </h3>
                <p className="text-xs sm:text-sm text-slate-600 mt-1 max-w-2xl">
                  {tr(
                    'Interactive procedural 3D anatomy for all major organs (Brain, Heart, Lungs, Liver, Kidneys, Stomach, and Joints) with surgical structures and interactive (+) callout pins.',
                    'सभी प्रमुख अंगों (मस्तिष्क, हृदय, फेफड़े, यकृत, गुर्दे, पेट और जोड़) के लिए इंटरैक्टिव 3D शरीर रचना और (+) कॉलआउट पिन।',
                    'सर्व प्रमुख अवयवांसाठी (मेंदू, हृदय, फुफ्फुस, यकृत, मूत्रपिंड, पोट आणि सांधे) इंटरअॅक्टिव्ह 3D शरीर रचना व (+) कॉलआउट पिन्स.'
                  )}
                </p>
              </div>

              {reports.length > 0 && (
                <div className="text-xs bg-slate-50 p-3 rounded-2xl border border-slate-200 shrink-0">
                  <span className="font-bold text-slate-500 block text-[11px] uppercase">{tr('Mapped Medical Record:', 'लिंक्ड मेडिकल रिकॉर्ड:', 'जोडलेला वैद्यकीय अहवाल:')}</span>
                  <span className="text-sky-900 font-black text-sm">{localizeReport(reports[0], language).title}</span>
                </div>
              )}
            </div>

            <MedicalRecord3DVisualizer
              patientRecord={reports[0] || null}
              activeProcedure={getRecommendedProcedure(reports[0])}
            />
          </div>
        )}

        {/* Tab 3: Medical History & Profile */}
        {activeTab === 'profile' && (
          <div className="bg-white rounded-2xl p-6 border border-slate-200 shadow-sm space-y-6">
            <div className="flex items-center justify-between border-b border-slate-100 pb-4">
              <div>
                <h3 className="font-black text-lg text-slate-900">
                  {tr('Medical Profile & Emergency Contacts', 'मेडिकल प्रोफ़ाइल और आपातकालीन संपर्क', 'वैद्यकीय प्रोफाइल आणि आपत्कालीन संपर्क')}
                </h3>
                <p className="text-xs text-slate-500">
                  {tr('Essential health information accessible during medical consultations.', 'परामर्श के दौरान उपलब्ध आवश्यक स्वास्थ्य जानकारी।', 'वैद्यकीय सल्लामसलतीदरम्यान उपलब्ध असलेली आवश्यक आरोग्य माहिती.')}
                </p>
              </div>
              <button
                onClick={() => setEditModalOpen(true)}
                className="px-4 py-2 bg-sky-50 text-sky-700 hover:bg-sky-100 rounded-xl text-xs font-bold transition-colors"
              >
                {tr('Update Information', 'जानकारी अपडेट करें', 'माहिती अद्ययावत करा')}
              </button>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-xs">
              <div className="space-y-1">
                <span className="text-slate-400 font-semibold uppercase">{tr('Blood Group', 'रक्त समूह', 'रक्तगट')}</span>
                <p className="text-base font-black text-slate-900">{user?.profile?.blood_group || tr('Not recorded', 'दर्ज नहीं', 'नोंदवलेले नाही')}</p>
              </div>
              <div className="space-y-1">
                <span className="text-slate-400 font-semibold uppercase">{tr('Village / Town & District', 'गांव / शहर और जिला', 'गाव / शहर व जिल्हा')}</span>
                <p className="text-sm font-bold text-slate-800">
                  {user?.profile?.village_town || tr('Village', 'गांव', 'गाव')}, {user?.profile?.district || tr('District', 'जिला', 'जिल्हा')} ({user?.profile?.pin_code || tr('PIN', 'पिन', 'पिन')})
                </p>
              </div>
              <div className="space-y-1">
                <span className="text-slate-400 font-semibold uppercase">{tr('Emergency Contact', 'आपातकालीन संपर्क', 'आपत्कालीन संपर्क')}</span>
                <p className="text-sm font-bold text-slate-800">
                  {user?.profile?.emergency_contact_name || tr('Relative', 'परिजन', 'नातेवाईक')} &bull; {user?.profile?.emergency_contact_phone || tr('None', 'कोई नहीं', 'नाही')}
                </p>
              </div>
              <div className="space-y-1 md:col-span-2">
                <span className="text-slate-400 font-semibold uppercase">{tr('Drug / Environmental Allergies', 'दवा / पर्यावरणीय एलर्जी', 'औषध / पर्यावरणीय अॅलर्जी')}</span>
                <p className="text-xs text-slate-700 bg-amber-50 p-2.5 rounded-xl border border-amber-200/80 font-medium">
                  {user?.profile?.allergies || tr('No allergies recorded', 'कोई एलर्जी दर्ज नहीं', 'कोणतीही अॅलर्जी नोंदवलेली नाही')}
                </p>
              </div>
              <div className="space-y-1 md:col-span-1">
                <span className="text-slate-400 font-semibold uppercase">{tr('Chronic Conditions', 'पुरानी बीमारियां', 'जुनाट आजार')}</span>
                <p className="text-xs text-slate-700 bg-slate-50 p-2.5 rounded-xl border border-slate-200/80 font-medium">
                  {user?.profile?.chronic_conditions || tr('None reported', 'कोई जानकारी नहीं', 'कोणतीही नोंद नाही')}
                </p>
              </div>
            </div>
          </div>
        )}

        {/* Profile Edit Modal */}
        {editModalOpen && (
          <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-xs flex items-center justify-center p-4">
            <div className="bg-white rounded-3xl max-w-xl w-full p-6 shadow-2xl border border-slate-200 animate-in fade-in duration-150 max-h-[90vh] overflow-y-auto">
              <div className="flex items-center justify-between pb-3 border-b border-slate-100 mb-4">
                <h3 className="font-black text-base text-slate-900">
                  {tr('Edit Personal & Medical Profile', 'व्यक्तिगत और मेडिकल प्रोफ़ाइल संपादित करें', 'वैयक्तिक व वैद्यकीय प्रोफाइल संपादित करा')}
                </h3>
                <button
                  onClick={() => setEditModalOpen(false)}
                  className="text-slate-400 hover:text-slate-700 p-1"
                >
                  ✕
                </button>
              </div>

              <form onSubmit={handleProfileSubmit} className="space-y-4">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Blood Group', 'रक्त समूह', 'रक्तगट')}</label>
                    <input
                      type="text"
                      value={editFormData.blood_group}
                      onChange={(e) => setEditFormData({ ...editFormData, blood_group: e.target.value })}
                      placeholder={tr('e.g. O+, B+, A-', 'जैसे O+, B+, A-', 'उदा. O+, B+, A-')}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">{tr('PIN Code', 'पिन कोड', 'पिन कोड')}</label>
                    <input
                      type="text"
                      value={editFormData.pin_code}
                      onChange={(e) => setEditFormData({ ...editFormData, pin_code: e.target.value })}
                      placeholder={tr('e.g. 412205', 'जैसे 412205', 'उदा. 412205')}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Village / Town', 'गांव / शहर', 'गाव / शहर')}</label>
                    <input
                      type="text"
                      value={editFormData.village_town}
                      onChange={(e) => setEditFormData({ ...editFormData, village_town: e.target.value })}
                      placeholder={tr('e.g. Khed Shivapur', 'जैसे खेड शिवापुर', 'उदा. खेड शिवापूर')}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">{tr('District', 'जिला', 'जिल्हा')}</label>
                    <input
                      type="text"
                      value={editFormData.district}
                      onChange={(e) => setEditFormData({ ...editFormData, district: e.target.value })}
                      placeholder={tr('e.g. Pune', 'जैसे पुणे', 'उदा. पुणे')}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Emergency Contact Name', 'आपातकालीन संपर्क नाम', 'आपत्कालीन संपर्क नाव')}</label>
                    <input
                      type="text"
                      value={editFormData.emergency_contact_name}
                      onChange={(e) => setEditFormData({ ...editFormData, emergency_contact_name: e.target.value })}
                      placeholder={tr('e.g. Spouse / Brother', 'जैसे जीवनसाथी / भाई', 'उदा. जोडीदार / भाऊ')}
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Emergency Contact Phone', 'आपातकालीन संपर्क फोन', 'आपत्कालीन संपर्क फोन')}</label>
                    <input
                      type="text"
                      value={editFormData.emergency_contact_phone}
                      onChange={(e) => setEditFormData({ ...editFormData, emergency_contact_phone: e.target.value })}
                      placeholder="+91 94220 00000"
                      className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Known Allergies (Medications / Food)', 'ज्ञात एलर्जी (दवा / भोजन)', 'माहीत असलेली अॅलर्जी (औषधे / अन्न)')}</label>
                  <textarea
                    rows={2}
                    value={editFormData.allergies}
                    onChange={(e) => setEditFormData({ ...editFormData, allergies: e.target.value })}
                    placeholder={tr('e.g. Penicillin, Aspirin, Peanuts', 'जैसे पेनिसिलिन, एस्पिरिन, मूंगफली', 'उदा. पेनिसिलिन, अॅस्पिरिन, शेंगदाणे')}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                  />
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">{tr('Chronic Conditions', 'पुरानी बीमारियां', 'जुनाट आजार')}</label>
                  <textarea
                    rows={2}
                    value={editFormData.chronic_conditions}
                    onChange={(e) => setEditFormData({ ...editFormData, chronic_conditions: e.target.value })}
                    placeholder={tr('e.g. Hypertension, Diabetes Type 2, Asthma', 'जैसे उच्च रक्तचाप, मधुमेह टाइप 2, अस्थमा', 'उदा. उच्च रक्तदाब, मधुमेह प्रकार 2, दमा')}
                    className="w-full bg-slate-50 border border-slate-200 rounded-xl px-3 py-2 text-xs"
                  />
                </div>

                <div className="pt-2 flex items-center justify-end gap-2 border-t border-slate-100">
                  <button
                    type="button"
                    onClick={() => setEditModalOpen(false)}
                    className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl"
                  >
                    {tr('Cancel', 'रद्द करें', 'रद्द करा')}
                  </button>
                  <button
                    type="submit"
                    className="px-5 py-2 bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold rounded-xl shadow-xs"
                  >
                    {tr('Save Changes', 'परिवर्तन सहेजें', 'बदल जतन करा')}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
        {/* Full-Screen 3D Medical Record Visualizer Modal */}
        {visualizerModalOpen && selectedRecord3D && (
          <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-md flex items-center justify-center p-2 sm:p-6 animate-in fade-in duration-200">
            <div className="relative w-full max-w-6xl h-[85vh] bg-slate-900 rounded-3xl overflow-hidden shadow-2xl border border-slate-700">
              <MedicalRecord3DVisualizer
                patientRecord={selectedRecord3D}
                activeProcedure={getRecommendedProcedure(selectedRecord3D)}
                onClose={() => setVisualizerModalOpen(false)}
                fullScreen={false}
              />
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
