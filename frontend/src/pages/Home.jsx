import React, { useState } from 'react';
import { useNavigate, Link } from 'react-router-dom';
import {
  Search, Calendar, FileText, Activity, MapPin, Shield,
  ArrowRight, HeartPulse, CheckCircle2, PhoneCall, Sparkles,
  User, Settings, HelpCircle, AlertTriangle, ShieldCheck, Stethoscope,
  Upload, Layers, BookOpen, Navigation, Heart, Clock, Droplet
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useLanguage } from '../context/LanguageContext';

export default function Home() {
  const [searchQuery, setSearchQuery] = useState('');
  const { user, isAdmin } = useAuth();
  const { language, t, tr } = useLanguage();
  const navigate = useNavigate();

  const handleSearch = (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    const q = searchQuery.toLowerCase();
    if (q.includes('blood') || q.includes('donor') || q.includes('plasma') || q.includes('platelet')) {
      navigate('/blood-finder');
    } else if (q.includes('heart') || q.includes('cardio') || q.includes('doctor') || q.includes('dr')) {
      navigate(`/doctors?search=${encodeURIComponent(searchQuery)}`);
    } else if (q.includes('upload') || q.includes('scan') || q.includes('xray') || q.includes('mri')) {
      navigate('/upload');
    } else if (q.includes('report') || q.includes('analysis')) {
      navigate('/upload');
    } else if (q.includes('3d') || q.includes('anatomy') || q.includes('organ') || q.includes('lungs')) {
      navigate('/anatomy');
    } else if (q.includes('disease') || q.includes('symptom') || q.includes('pneumonia') || q.includes('diabetes')) {
      navigate(`/disease-info?condition=${encodeURIComponent(searchQuery)}`);
    } else if (q.includes('hospital') || q.includes('pharmacy') || q.includes('lab') || q.includes('clinic')) {
      navigate(`/facilities?search=${encodeURIComponent(searchQuery)}`);
    } else if (q.includes('scheme') || q.includes('ayushman') || q.includes('pmjay') || q.includes('insurance')) {
      navigate(`/schemes?search=${encodeURIComponent(searchQuery)}`);
    } else {
      navigate(`/doctors?search=${encodeURIComponent(searchQuery)}`);
    }
  };

  const coreModules = [
    {
      id: 'dashboard',
      title: 'Patient Health Dashboard',
      title_mr: 'रुग्ण आरोग्य डॅशबोर्ड',
      title_hi: 'रोगी स्वास्थ्य डैशबोर्ड',
      desc: 'View appointments, medical reports, 3D health twin, edit profile, and launch voice assistant.',
      desc_mr: 'अपॉइंटमेंट्स, वैद्यकीय अहवाल, 3D आरोग्य मॉडेल पहा आणि व्हॉइस सहाय्यक वापरा.',
      desc_hi: 'अपॉइंटमेंट, मेडिकल रिपोर्ट, 3D स्वास्थ्य रिकॉर्ड देखें और वॉइस सहायक चलाएं।',
      link: '/dashboard',
      icon: HeartPulse,
      color: 'bg-cyan-600',
      badge: tr('My Health Hub', 'मेरा स्वास्थ्य केंद्र', 'माझे आरोग्य केंद्र'),
      badgeColor: 'bg-cyan-50 text-cyan-700 border-cyan-200'
    },
    {
      id: 'upload',
      title: 'Upload Medical Report',
      title_mr: 'वैद्यकीय अहवाल अपलोड करा',
      title_hi: 'मेडिकल रिपोर्ट अपलोड करें',
      desc: 'AI Multi-Modality Vision: Analyzes X-Ray, MRI, CT, Blood Test, ECG, and Ultrasound.',
      desc_mr: 'एक्स-रे, एमआरआय, सीटी स्कॅन, रक्त तपासणी व ईसीजी स्कॅनचे अचूक विश्लेषण.',
      desc_hi: 'एक्स-रे, एमआरआई, सीटी स्कैन, ब्लड टेस्ट और ईसीजी का सटीक विश्लेषण।',
      link: '/upload',
      icon: Upload,
      color: 'bg-sky-600',
      badge: tr('AI Vision & OCR', 'AI विज़न व OCR', 'AI व्हिजन व OCR'),
      badgeColor: 'bg-sky-50 text-sky-700 border-sky-200'
    },
    {
      id: 'analysis',
      title: 'Report Analysis',
      title_mr: 'अहवाल विश्लेषण व अर्थ',
      title_hi: 'रिपोर्ट विश्लेषण व परिणाम',
      desc: 'Clear findings, 5-tier clinical severity, biomarker table, and doctor recommendation.',
      desc_mr: 'सोप्या भाषेत परिणाम, ५-स्तरीय तीव्रता, रक्ताचे घटक व तज्ज्ञ डॉक्टर मार्गदर्शन.',
      desc_hi: 'सरल भाषा में परिणाम, ५-स्तरीय गंभीरता, बायोमार्कर टेबल और डॉक्टर सलाह।',
      link: '/upload',
      icon: FileText,
      color: 'bg-teal-600',
      badge: tr('Severity & Organs', 'गंभीरता व अंग', 'तीव्रता व अवयव'),
      badgeColor: 'bg-teal-50 text-teal-700 border-teal-200'
    },
    {
      id: 'anatomy',
      title: '3D Human Anatomy',
      title_mr: '३D मानवी शरीर रचना',
      title_hi: '३D मानव शरीर रचना',
      desc: '360° interactive viewer with Skin, Muscle, Bone layers, and pathology glow.',
      desc_mr: '३६०° फिरवून पाहता येणारे अवयव, स्नायू, हाडांचे थर आणि आजार हायलाइट.',
      desc_hi: '३६०° इंटरएक्टिव मॉडल, त्वचा, मांसपेशियां, अस्थि स्तर और पैथोलॉजी ग्लो।',
      link: '/anatomy',
      icon: Activity,
      color: 'bg-indigo-600',
      badge: tr('Interactive WebGL', 'इंटरएक्टिव 3D', 'इंटरअॅक्टिव्ह 3D'),
      badgeColor: 'bg-indigo-50 text-indigo-700 border-indigo-200'
    },
    {
      id: 'disease_info',
      title: 'Disease Information Guide',
      title_mr: 'आजारांची माहिती व मार्गदर्शन',
      title_hi: 'रोग निर्देशिका व मार्गदर्शन',
      desc: 'Encyclopedia of common diagnoses, causes, warning symptoms, and specialist guides.',
      desc_mr: 'सामान्य आजार, कारणे, धोक्याची लक्षणे, आवश्यक तपासण्या व तज्ज्ञांचे मार्गदर्शन.',
      desc_hi: 'सामान्य रोग, कारण, लक्षण, जरूरी जांच और विशेषज्ञ परामर्श जानकारी।',
      link: '/disease-info',
      icon: BookOpen,
      color: 'bg-purple-600',
      badge: tr('Clinical Knowledge', 'चिकित्सा ज्ञान', 'वैद्यकीय माहिती'),
      badgeColor: 'bg-purple-50 text-purple-700 border-purple-200'
    },
    {
      id: 'doctors',
      title: 'Find a Doctor (Sangli Region)',
      title_mr: 'डॉक्टर शोधा (सांगली जिल्हा)',
      title_hi: 'डॉक्टर खोजें (सांगली क्षेत्र)',
      desc: 'Verified specialists in Sangli, Tasgaon, and Budhgaon with direct Google Maps routes.',
      desc_mr: 'सांगली, तासगाव, बुधगावमधील प्रमाणित तज्ज्ञ डॉक्टर्स व थेट गुगल मॅप्स रस्ता.',
      desc_hi: 'सांगली, तासगांव और बुधगांव के सत्यापित विशेषज्ञ और गूगल मैप्स दिशा-निर्देश।',
      link: '/doctors',
      icon: Stethoscope,
      color: 'bg-emerald-600',
      badge: tr('Sangli, Tasgaon & Budhgaon', 'सांगली, तासगांव व बुधगांव', 'सांगली, तासगाव व बुधगाव'),
      badgeColor: 'bg-emerald-50 text-emerald-700 border-emerald-200'
    },
    {
      id: 'blood_finder',
      title: 'Blood Stock & Donor Finder',
      title_mr: 'रक्तसाठा व रक्तदाते शोध',
      title_hi: 'रक्त भंडार व रक्तदाता खोज',
      desc: 'Add patient & parent record, ABO compatibility test, and find available blood stock in Tasgaon, Budhgaon, and Sangli.',
      desc_mr: 'रुग्ण व पालक नोंद, रक्तगट सुसंगतता, तासगाव/बुधगाव/सांगलीतील थेट रक्तसाठा व रक्तदाते शोध.',
      desc_hi: 'रोगी व माता-पिता रिकॉर्ड, कम्पैटिबिलिटी टेस्ट, और तासगांव, बुधगांव व सांगली में उपलब्ध रक्त स्टॉक खोजें।',
      link: '/blood-finder',
      icon: Droplet,
      color: 'bg-rose-600',
      badge: tr('Stock & Parent Match', 'स्टॉक व मिलान', 'रक्तसाठा व जुळणी'),
      badgeColor: 'bg-rose-50 text-rose-700 border-rose-200'
    },
    {
      id: 'my_reports',
      title: 'My Medical Reports',
      title_mr: 'माझे जुने अहवाल',
      title_hi: 'मेरी मेडिकल रिपोर्ट्स',
      desc: 'Digital archive of all past imaging scans, blood reports, and clinical observations.',
      desc_mr: 'मागील सर्व स्कॅन्स, रक्त तपासणी नोंदी व डिजिटल आरोग्य इतिहास.',
      desc_hi: 'अतीत के सभी स्कैन्स, ब्लड टेस्ट और डिजिटल स्वास्थ्य इतिहास का संग्रह।',
      link: '/my-reports',
      icon: Layers,
      color: 'bg-amber-600',
      badge: tr('Cloud Archive', 'डिजिटल संग्रह', 'डिजिटल संग्रह'),
      badgeColor: 'bg-amber-50 text-amber-800 border-amber-200'
    },
    {
      id: 'profile',
      title: 'Profile & Settings',
      title_mr: 'प्रोफाइल व प्राधान्ये',
      title_hi: 'प्रोफ़ाइल व सेटिंग्स',
      desc: 'Health passport, ABHA ID, emergency contact, and language selector.',
      desc_mr: 'वैयक्तिक माहिती, आभा कार्ड, आपत्कालीन संपर्क क्रमांक व भाषा निवड.',
      desc_hi: 'व्यक्तिगत जानकारी, आभा कार्ड, आपातकालीन संपर्क नंबर और भाषा चुनाव।',
      link: '/profile',
      icon: User,
      color: 'bg-slate-700',
      badge: tr('Health Passport', 'हेल्थ पासपोर्ट', 'हेल्थ पासपोर्ट'),
      badgeColor: 'bg-slate-100 text-slate-700 border-slate-200'
    },
    {
      id: 'facilities',
      title: 'Nearby Hospitals & Pharmacies',
      title_mr: 'जवळची रुग्णालये व औषधी केंद्रे',
      title_hi: 'नजदीकी अस्पताल व जन औषधि',
      desc: 'Live map of Civil Hospital Sangli, PHC Budhgaon, and Jan Aushadhi generic stores.',
      desc_mr: 'सिव्हिल हॉस्पिटल सांगली, उप जिल्हा रुग्णालय तासगाव व जन औषधी केंद्रे.',
      desc_hi: 'सिविल हॉस्पिटल सांगली, उप-जिला अस्पताल तासगांव व जन औषधि केंद्र।',
      link: '/facilities',
      icon: MapPin,
      color: 'bg-rose-600',
      badge: tr('Live Map & 24x7', 'लाइव मैप व 24x7', 'थेट नकाशा व २४x७'),
      badgeColor: 'bg-rose-50 text-rose-700 border-rose-200'
    },
    {
      id: 'schemes',
      title: 'Govt Schemes, Insurance & Golden Card',
      title_mr: 'शासकीय योजना, विमा व गोल्डन कार्ड',
      title_hi: 'सरकारी योजनाएं, बीमा व गोल्डन कार्ड',
      desc: 'PM-JAY & MJPJAY ₹5L Golden Card, 70+ Vaya Vandana, ABHA ID, and IRDAI claim guides.',
      desc_mr: 'आयुष्मान व महात्मा फुले ₹५ लाख गोल्डन कार्ड, ७०+ वय वंदना, आभा कार्ड व आरोग्य विमा.',
      desc_hi: 'आयुष्मान ₹5 लाख गोल्डन कार्ड, 70+ वय वंदना, आभा आईडी और स्वास्थ्य बीमा क्लेम गाइड।',
      link: '/schemes',
      icon: Shield,
      color: 'bg-emerald-700',
      badge: tr('Golden Card & ₹5L Cover', 'गोल्डन कार्ड व ₹5L कवर', 'गोल्डन कार्ड व ₹5L संरक्षण'),
      badgeColor: 'bg-emerald-50 text-emerald-700 border-emerald-200'
    }
  ];

  return (
    <div className="min-h-screen bg-slate-50 py-8 px-4 sm:px-6 lg:px-8 space-y-8 max-w-7xl mx-auto">
      {/* 1. Hero Banner */}
      <div className="bg-white rounded-3xl p-6 sm:p-10 border border-slate-200 shadow-sm relative overflow-hidden">
        <div className="absolute top-0 right-0 w-96 h-96 bg-gradient-to-br from-sky-100/50 via-teal-100/30 to-transparent rounded-full blur-3xl pointer-events-none" />

        <div className="relative z-10 flex flex-col lg:flex-row lg:items-center justify-between gap-8">
          <div className="space-y-3 max-w-2xl">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-sky-50 text-sky-700 text-xs font-bold border border-sky-100">
              <Sparkles className="w-3.5 h-3.5 text-sky-600" />
              <span>{tr('Smart Rural & Urban Healthcare Platform • Sangli District', 'स्मार्ट ग्रामीण व शहरी स्वास्थ्य मंच • सांगली जिला', 'स्मार्ट ग्रामीण व शहरी आरोग्य मंच • सांगली जिल्हा')}</span>
            </div>

            <h1 className="text-3xl sm:text-4xl lg:text-5xl font-black text-slate-900 tracking-tight leading-tight">
              {tr('AI Medical Report Analysis & 3D Human Anatomy', 'AI मेडिकल रिपोर्ट विश्लेषण और 3D मानव शरीर रचना', 'AI वैद्यकीय अहवाल विश्लेषण व 3D मानवी शरीर रचना')}
            </h1>

            <p className="text-sm sm:text-base text-slate-600 leading-relaxed">
              {tr(
                <>Upload any medical report (X-Ray, MRI, CT, Blood Test, ECG, Ultrasound) to get plain-language clinical explanations, explore the affected organs in interactive 3D, and connect directly with certified doctors in <strong>Sangli, Tasgaon, and Budhgaon</strong>.</>,
                <>कोई भी मेडिकल रिपोर्ट (एक्स-रे, एमआरआई, सीटी, ब्लड टेस्ट, ईसीजी, अल्ट्रासाउंड) अपलोड करें, सरल भाषा में निष्कर्ष जानें, 3D में प्रभावित अंग देखें और <strong>सांगली, तासगांव व बुधगांव</strong> के विशेषज्ञ डॉक्टरों से जुड़ें।</>,
                <>कोणताही वैद्यकीय अहवाल (एक्स-रे, MRI, CT, रक्त तपासणी, ECG, सोनोग्राफी) अपलोड करा, सोप्या भाषेत अर्थ जाणून घ्या, 3D मध्ये अवयव पहा आणि <strong>सांगली, तासगाव व बुधगाव</strong> मधील तज्ज्ञ डॉक्टरांशी संपर्क साधा.</>
              )}
            </p>

            <div className="flex flex-wrap items-center gap-3 pt-2">
              <Link
                to="/upload"
                className="px-6 py-3.5 rounded-2xl bg-sky-600 hover:bg-sky-700 text-white font-bold text-sm flex items-center gap-2 shadow-md shadow-sky-600/30 transition-all"
              >
                <Upload className="w-4 h-4" />
                <span>{tr('Upload Report for Analysis', 'रिपोर्ट जांच के लिए अपलोड करें', 'तपासणीसाठी अहवाल अपलोड करा')}</span>
              </Link>

              <Link
                to="/anatomy"
                className="px-6 py-3.5 rounded-2xl bg-slate-100 hover:bg-slate-200 text-slate-800 font-bold text-sm flex items-center gap-2 transition-all border border-slate-200"
              >
                <Activity className="w-4 h-4 text-sky-600" />
                <span>{tr('Explore 3D Human Anatomy', '3D मानव शरीर रचना देखें', '3D मानवी शरीर रचना पहा')}</span>
              </Link>
            </div>
          </div>

          {/* Quick SOS Box */}
          <div className="bg-red-50/90 border border-red-200 rounded-3xl p-6 lg:w-80 shrink-0 space-y-3 shadow-xs">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-2xl bg-red-600 text-white flex items-center justify-center font-bold shrink-0 shadow-md">
                <PhoneCall className="w-6 h-6 animate-pulse" />
              </div>
              <div>
                <span className="text-[11px] font-black text-red-600 uppercase tracking-wider block">
                  {tr('Emergency Medical Helpline', 'आपातकालीन चिकित्सा हेल्पलाइन', 'तातडीची वैद्यकीय मदत सेवा')}
                </span>
                <span className="text-xl font-black text-red-800">108 / 112</span>
              </div>
            </div>

            <p className="text-xs text-red-900 leading-relaxed">
              {tr(
                'Immediate 24x7 ambulance dispatch for Sangli, Miraj, Tasgaon, and Budhgaon. Completely toll-free.',
                'सांगली, मिरज, तासगांव और बुधगांव के लिए 24x7 त्वरित एम्बुलेंस सेवा। पूरी तरह टोल-फ्री।',
                'सांगली, मिरज, तासगाव आणि बुधगावसाठी २४x७ तात्काळ रुग्णवाहिका सेवा. पूर्णपणे टोल-फ्री.'
              )}
            </p>

            <a
              href="tel:108"
              className="w-full py-2.5 rounded-xl bg-red-600 hover:bg-red-700 text-white font-bold text-xs flex items-center justify-center gap-2 transition-all shadow-xs"
            >
              <span>{tr('Call 108 Ambulance', '108 एम्बुलेंस कॉल करें', '१०८ रुग्णवाहिकेला कॉल करा')}</span>
            </a>
          </div>
        </div>
      </div>

      {/* 2. Global Search Bar */}
      <form
        onSubmit={handleSearch}
        className="bg-white rounded-2xl p-2.5 border border-slate-200 shadow-sm flex flex-col sm:flex-row items-center gap-2"
      >
        <div className="flex items-center gap-3 w-full px-3 py-2">
          <Search className="w-5 h-5 text-slate-400 shrink-0" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder={
              language === 'mr'
                ? 'डॉक्टर, आजार, रक्त तपासणी, एक्स-रे किंवा ३D अवयव शोधा...'
                : language === 'hi'
                ? 'डॉक्टर, रोग, खून जांच, एक्स-रे या ३D अंग खोजें...'
                : 'Search doctors in Sangli, medical conditions, scans, or 3D organs...'
            }
            className="w-full text-slate-800 text-sm focus:outline-none placeholder-slate-400 font-medium"
          />
        </div>
        <button
          type="submit"
          className="w-full sm:w-auto px-6 py-2.5 bg-sky-600 hover:bg-sky-700 text-white rounded-xl text-xs sm:text-sm font-bold shadow-xs transition-colors shrink-0"
        >
          {t('hero_search_btn')}
        </button>
      </form>

      {/* 3. The 8 Dedicated Healthcare Services */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl sm:text-2xl font-black text-slate-900 tracking-tight">
              {tr('Complete Healthcare Modules', 'संपूर्ण स्वास्थ्य सेवाएं', 'संपूर्ण आरोग्य सेवा')}
            </h2>
            <p className="text-xs sm:text-sm text-slate-500 mt-0.5">
              {tr('Access all core services with intuitive touch navigation and instant response.', 'आसान स्पर्श नेविगेशन के साथ सभी प्रमुख स्वास्थ्य सेवाओं का उपयोग करें।', 'सोप्या टच नेव्हिगेशनद्वारे सर्व मुख्य आरोग्य सेवांचा लाभ घ्या.')}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {coreModules.map((mod) => {
            const Icon = mod.icon;
            const title = language === 'mr' ? mod.title_mr : language === 'hi' ? mod.title_hi : mod.title;
            const desc = language === 'mr' ? mod.desc_mr : language === 'hi' ? mod.desc_hi : mod.desc;

            return (
              <Link
                key={mod.id}
                to={mod.link}
                className="bg-white rounded-3xl p-6 border border-slate-200 hover:border-sky-400 hover:shadow-lg transition-all group flex flex-col justify-between"
              >
                <div className="space-y-3">
                  <div className="flex items-center justify-between">
                    <div className={`w-12 h-12 rounded-2xl ${mod.color} text-white flex items-center justify-center shadow-md group-hover:scale-105 transition-transform`}>
                      <Icon className="w-6 h-6" />
                    </div>
                    <span className={`text-[10px] font-bold px-2.5 py-0.5 rounded-full border ${mod.badgeColor}`}>
                      {mod.badge}
                    </span>
                  </div>

                  <div>
                    <h3 className="text-base font-bold text-slate-900 group-hover:text-sky-700 transition-colors">
                      {title}
                    </h3>
                    <p className="text-xs text-slate-500 mt-1 line-clamp-3 leading-relaxed">
                      {desc}
                    </p>
                  </div>
                </div>

                <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs font-bold text-sky-600 group-hover:text-sky-700">
                  <span>{tr('Open Service', 'सेवा खोलें', 'सेवा उघडा')}</span>
                  <ArrowRight className="w-4 h-4 group-hover:translate-x-1 transition-transform" />
                </div>
              </Link>
            );
          })}
        </div>
      </div>

      {/* 4. Sangli Regional Healthcare Directory Spotlight */}
      <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200 shadow-sm space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-slate-100 pb-3">
          <div>
            <h3 className="text-base sm:text-lg font-bold text-slate-900 flex items-center gap-2">
              <MapPin className="w-5 h-5 text-teal-600" />
              <span>{tr('Sangli District Healthcare Centers & Emergency Services', 'सांगली जिला स्वास्थ्य केंद्र और आपातकालीन सेवाएं', 'सांगली जिल्हा आरोग्य केंद्रे व तातडीच्या सेवा')}</span>
            </h3>
            <p className="text-xs text-slate-500">
              {tr('Verified key facilities located in Sangli City, Tasgaon, and Budhgaon.', 'सांगली शहर, तासगांव और बुधगांव में स्थित सत्यापित स्वास्थ्य केंद्र।', 'सांगली शहर, तासगाव आणि बुधगाव येथील प्रमाणित आरोग्य केंद्रे.')}
            </p>
          </div>
          <Link
            to="/facilities"
            className="text-xs font-bold text-teal-600 hover:underline shrink-0"
          >
            {tr('View all facilities on map →', 'मानचित्र पर सभी केंद्र देखें →', 'नकाशावर सर्व केंद्रे पहा →')}
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-1">
          <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-1.5">
            <span className="text-[10px] font-black uppercase px-2 py-0.5 rounded-md bg-rose-100 text-rose-800">
              {tr('Sangli City • 24x7 Emergency', 'सांगली शहर • 24x7 आपातकाल', 'सांगली शहर • २४x७ आणीबाणी')}
            </span>
            <h4 className="text-sm font-bold text-slate-900">{tr('Government Medical College & Civil Hospital', 'सरकारी मेडिकल कॉलेज व सिविल अस्पताल', 'शासकीय वैद्यकीय महाविद्यालय व सिव्हिल हॉस्पिटल')}</h4>
            <p className="text-xs text-slate-500">{tr('Rajwada Chowk, Sangli • 108 Emergency Ward', 'राजवाड़ा चौक, सांगली • 108 आपातकालीन वार्ड', 'राजवाडा चौक, सांगली • १०८ आपत्कालीन विभाग')}</p>
          </div>

          <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-1.5">
            <span className="text-[10px] font-black uppercase px-2 py-0.5 rounded-md bg-teal-100 text-teal-800">
              {tr('Tasgaon Taluka', 'तासगांव तालुका', 'तासगाव तालुका')}
            </span>
            <h4 className="text-sm font-bold text-slate-900">{tr('Sub-District Hospital (SDH) Tasgaon', 'उप-जिला अस्पताल (SDH) तासगांव', 'उपजिल्हा रुग्णालय (SDH) तासगाव')}</h4>
            <p className="text-xs text-slate-500">{tr('Station Road, Tasgaon • Maternity & Trauma', 'स्टेशन रोड, तासगांव • मातृत्व एवं ट्रॉमा', 'स्टेशन रोड, तासगाव • प्रसूती व ट्रॉमा केंद्र')}</p>
          </div>

          <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-1.5">
            <span className="text-[10px] font-black uppercase px-2 py-0.5 rounded-md bg-sky-100 text-sky-800">
              {tr('Budhgaon', 'बुधगांव', 'बुधगाव')}
            </span>
            <h4 className="text-sm font-bold text-slate-900">{tr('Primary Health Center (PHC) Budhgaon', 'प्राथमिक स्वास्थ्य केंद्र (PHC) बुधगांव', 'प्राथमिक आरोग्य केंद्र (PHC) बुधगाव')}</h4>
            <p className="text-xs text-slate-500">{tr('Near Bus Stand, Budhgaon • Immunization & OPD', 'बस स्टैंड के पास, बुधगांव • टीकाकरण व ओपीडी', 'बस स्टँड जवळ, बुधगाव • लसीकरण व OPD')}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
