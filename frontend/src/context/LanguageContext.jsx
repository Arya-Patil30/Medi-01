import React, { createContext, useContext, useState, useEffect } from 'react';

const LanguageContext = createContext();

export const translations = {
  en: {
    // Navigation & Common
    platform_name: 'Medikiosk',
    platform_tagline: 'Smart Healthcare Access & Medical Visualization',
    nav_home: 'Home',
    nav_dashboard: 'My Health',
    nav_upload_report: 'Upload Report',
    nav_analysis: 'Report Analysis',
    nav_disease_info: 'Disease Guide',
    nav_anatomy: '3D Anatomy',
    nav_doctors: 'Find a Doctor',
    nav_my_reports: 'My Reports',
    nav_profile: 'Profile & Settings',
    nav_reports: 'Report Analyzer',
    nav_facilities: 'Nearby Facilities',
    nav_schemes: 'Govt Schemes & Insurance',
    nav_admin: 'Admin Portal',
    nav_login: 'Login',
    nav_register: 'Register',
    nav_logout: 'Logout',
    emergency_call: 'Emergency Ambulance: 108',
    emergency_title: 'Medical Emergency?',
    emergency_subtitle: 'Dial 108 (Ambulance) or 112 (National Emergency) immediately. Free 24/7 service.',

    // Home Page
    hero_title: 'Healthcare Made Simple for Everyone',
    hero_subtitle: 'A centralized digital platform connecting patients with certified doctors, diagnostic laboratories, clear report explanations, government health schemes, and interactive 3D human anatomy.',
    hero_search_placeholder: 'Search doctors, facilities, health schemes, or symptoms...',
    hero_search_btn: 'Search',
    quick_help_rural: 'Easy & Accessible for All',
    quick_help_rural_desc: 'Available in English, Hindi, and Marathi. Designed for seamless operation even on low-speed internet.',

    // Feature Cards
    feature_appointments_title: 'Doctor Consultations',
    feature_appointments_desc: 'Find verified specialists, view clinic locations, check fees, and book or reschedule visits effortlessly.',
    feature_reports_title: 'Medical Report Explainer',
    feature_reports_desc: 'Upload your lab reports and get clear, simple explanations with reference ranges and zero confusing jargon.',
    feature_anatomy_title: 'Interactive 3D Anatomy',
    feature_anatomy_desc: 'Explore human organs in 3D, understand their functions, and learn about common diseases in simple language.',
    feature_facilities_title: 'Nearby Health Facilities',
    feature_facilities_desc: 'Discover verified hospitals, clinics, diagnostic centers, and Jan Aushadhi generic pharmacies near you.',
    feature_schemes_title: 'Govt Schemes & Insurance',
    feature_schemes_desc: 'Search Ayushman Bharat PM-JAY, state health cards, eligibility criteria, and step-by-step insurance claim guides.',

    // Assistant
    assistant_title: 'Multilingual Voice & Health Assistant',
    assistant_placeholder: 'Ask or speak symptoms (e.g. cough remedies), reports, or schemes...',
    assistant_send: 'Send',
    assistant_disclaimer: 'Educational assistant only. Not a medical diagnosis or prescription. In emergency, call 108.',
    assistant_voice_ready: 'Voice input supported in Chrome / Edge',

    // Report Analyzer
    report_title: 'Medical Report Understanding',
    report_subtitle: 'Upload your lab reports (PDF or image). Our smart OCR extracts vital parameters and explains reference ranges in plain words.',
    report_upload_drag: 'Click or drag blood test / lab report here',
    report_upload_formats: 'Supports PDF, PNG, JPG, JPEG (Max 16MB)',
    report_btn_analyze: 'Analyze Report',
    report_btn_demo: 'Load Sample Lab Report',
    report_disclaimer_banner: 'Educational analysis only. Automated interpretation does not replace certified physician evaluation.',
    report_normal: 'Within Normal Range',
    report_high: 'Above Reference Range',
    report_low: 'Below Reference Range',

    // 3D Anatomy
    anatomy_title: 'Interactive 3D Human Anatomy',
    anatomy_subtitle: 'Select any organ to examine its location, primary function, and common health conditions with educational guidance.',
    anatomy_controls_hint: 'Left-Click + Drag to rotate | Scroll to zoom | Click an organ to inspect',
    anatomy_disclaimer: 'Educational 3D visualization. Illustrations are for instructional purposes and do not represent individual diagnostic scans.',

    // Buttons & Status
    btn_book_now: 'Book Appointment',
    btn_view_details: 'View Details',
    btn_cancel: 'Cancel',
    btn_reschedule: 'Reschedule',
    btn_filter: 'Filter',
    btn_clear: 'Clear All',
    verified_facility: 'Verified Facility',
    open_24_7: 'Open 24x7',
    btn_go_back: 'Go Back',
    btn_home: 'Dashboard',
    login_title: 'Sign In to Medikiosk',
    login_subtitle: 'Simple & secure healthcare access for you and your family',
    login_identifier_label: 'Mobile Number or Email',
    login_identifier_placeholder: 'Enter 10-digit mobile number or email',
    login_password_label: 'Password',
    login_password_placeholder: 'Enter your password',
    login_btn: 'Sign In',
    login_forgot_password: 'Forgot Password?',
    login_forgot_desc: 'For password recovery assistance, please speak with the kiosk operator or call free medical helpline 108.',
    login_demo_title: '1-Click Quick Demo Accounts:',
    login_dont_have_account: 'New patient? Register here',
    dashboard_welcome: 'Welcome to Medikiosk',
    dashboard_subtitle: 'Select any healthcare service box below to continue',
    view_front: 'Front View',
    view_back: 'Back View',
    view_left: 'Left View',
    view_right: 'Right View',
    view_zoom_in: 'Zoom In',
    view_zoom_out: 'Zoom Out',
    view_reset: 'Reset',
    status_completed: 'Completed',
    status_urgent: 'Urgent',
    status_warning: 'Pending',
    status_info: 'Information',
    module_records: 'Patient Records',
    module_records_desc: 'View personal health card, past visits, and vital signs.',
    module_anatomy: '3D Human Anatomy',
    module_anatomy_desc: 'Explore human body organs, functions, and simple health guides.',
    module_appointments: 'Doctor Consultations',
    module_appointments_desc: 'Consult specialist doctors and book easy clinic visits.',
    module_reports: 'Medical Reports',
    module_reports_desc: 'Scan or upload lab reports with simple reference ranges.',
    module_facilities: 'Nearby Facilities',
    module_facilities_desc: 'Find verified hospitals, diagnostic labs, and generic pharmacies.',
    module_schemes: 'Govt Schemes & Insurance',
    module_schemes_desc: 'Check Ayushman Bharat, MJPJAY, and free medical aid.',
    module_support: 'Help & Support',
    module_support_desc: 'Direct ambulance lines (108/112) and multilingual AI health guide.',
    module_settings: 'Profile & Settings',
    module_settings_desc: 'Manage your language preference, address, and emergency contact.'
  },
  hi: {
    // Navigation & Common
    platform_name: 'मेडीकियोस्क',
    platform_tagline: 'स्मार्ट स्वास्थ्य सेवा और 3D चिकित्सा विज़ुअलाइज़ेशन',
    nav_home: 'होम',
    nav_dashboard: 'मेरा स्वास्थ्य',
    nav_upload_report: 'रिपोर्ट अपलोड',
    nav_analysis: 'रिपोर्ट विश्लेषण',
    nav_disease_info: 'रोग निर्देशिका',
    nav_anatomy: '3D मानव शरीर',
    nav_doctors: 'डॉक्टर खोजें',
    nav_my_reports: 'मेरी रिपोर्ट्स',
    nav_profile: 'प्रोफ़ाइल व सेटिंग्स',
    nav_reports: 'रिपोर्ट विश्लेषक',
    nav_facilities: 'नजदीकी अस्पताल व केंद्र',
    nav_schemes: 'सरकारी योजनाएं व बीमा',
    nav_admin: 'एडमिन पोर्टल',
    nav_login: 'लॉग इन',
    nav_register: 'पंजीकरण',
    nav_logout: 'लॉग आउट',
    emergency_call: 'आपातकालीन एम्बुलेंस: 108',
    emergency_title: 'चिकित्सा आपातकाल?',
    emergency_subtitle: 'तुरंत 108 (एम्बुलेंस) या 112 डायल करें। निःशुल्क 24/7 सेवा।',

    // Home Page
    hero_title: 'स्वास्थ्य सेवा अब सभी के लिए सरल',
    hero_subtitle: 'एक एकीकृत डिजिटल मंच जो मरीजों को अनुभवी डॉक्टरों, पैथोलॉजी लैब्स, सरल मेडिकल रिपोर्ट व्याख्या, सरकारी योजनाओं और इंटरएक्टिव 3D शरीर रचना से जोड़ता है।',
    hero_search_placeholder: 'डॉक्टर, अस्पताल, जन औषधि या योजना खोजें...',
    hero_search_btn: 'खोजें',
    quick_help_rural: 'ग्रामीण व शहरी सभी के लिए सुलभ',
    quick_help_rural_desc: 'हिंदी, मराठी और अंग्रेजी में उपलब्ध। धीमी इंटरनेट स्पीड पर भी सुचारू संचालन।',

    // Feature Cards
    feature_appointments_title: 'डॉक्टर परामर्श',
    feature_appointments_desc: 'सत्यापित विशेषज्ञ खोजें, क्लिनिक पता देखें, परामर्श शुल्क जानें और आसानी से अपॉइंटमेंट बुक करें।',
    feature_reports_title: 'मेडिकल रिपोर्ट समझें',
    feature_reports_desc: 'अपनी रक्त जांच रिपोर्ट अपलोड करें और सामान्य सीमा के साथ सरल भाषा में स्पष्टीकरण पाएं।',
    feature_anatomy_title: 'इंटरएक्टिव 3D शरीर',
    feature_anatomy_desc: '3D में शरीर के मुख्य अंगों को घुमाकर देखें, उनके कार्य समझें और संबंधित बीमारियों की जानकारी लें।',
    feature_facilities_title: 'नजदीकी स्वास्थ्य सुविधाएं',
    feature_facilities_desc: 'अपने पास के प्रमाणित अस्पताल, क्लिनिक, जांच केंद्र और जन औषधि generic दवा केंद्र खोजें।',
    feature_schemes_title: 'सरकारी योजनाएं व बीमा',
    feature_schemes_desc: 'आयुष्मान भारत (PM-JAY), राज्य स्वास्थ्य योजनाएं, पात्रता नियम और बीमा क्लेम की संपूर्ण जानकारी।',

    // Assistant
    assistant_title: 'बहुभाषी वॉइस स्वास्थ्य मित्र',
    assistant_placeholder: 'खांसी/बुखार के घरेलू उपाय, रिपोर्ट या डॉक्टर पूछें...',
    assistant_send: 'भेजें',
    assistant_disclaimer: 'केवल शैक्षणिक सहायक। यह चिकित्सा निदान या नुस्खा नहीं है। आपातकाल में 108 पर कॉल करें।',
    assistant_voice_ready: 'माइक्रोफ़ोन आवाज़ इनपुट समर्थित',

    // Report Analyzer
    report_title: 'मेडिकल रिपोर्ट विश्लेषक',
    report_subtitle: 'अपनी लैब रिपोर्ट (PDF या फोटो) अपलोड करें। हमारा OCR सिस्टम जांच के मुख्य मानों को सरल शब्दों में समझाता है।',
    report_upload_drag: 'ब्लड टेस्ट या लैब रिपोर्ट की फोटो / PDF यहां चुनें',
    report_upload_formats: 'PDF, PNG, JPG समर्थित (अधिकतम 16MB)',
    report_btn_analyze: 'रिपोर्ट विश्लेषण करें',
    report_btn_demo: 'नमूना रिपोर्ट लोड करें',
    report_disclaimer_banner: 'केवल शैक्षणिक जानकारी। यह स्वचालित विश्लेषण योग्य डॉक्टर के परामर्श का विकल्प नहीं है।',
    report_normal: 'सामान्य सीमा में',
    report_high: 'संदर्भ सीमा से अधिक',
    report_low: 'संदर्भ सीमा से कम',

    // 3D Anatomy
    anatomy_title: 'इंटरएक्टिव 3D मानव शरीर रचना',
    anatomy_subtitle: 'शरीर के किसी भी अंग पर क्लिक करें और उसकी स्थिति, मुख्य कार्य और संबंधित रोगों की जानकारी प्राप्त करें।',
    anatomy_controls_hint: 'घुमाने के लिए ड्रैग करें | ज़ूम करने के लिए स्क्रॉल करें | जानकारी के लिए अंग पर क्लिक करें',
    anatomy_disclaimer: 'शैक्षणिक 3D विज़ुअलाइज़ेशन। यह केवल समझने के उद्देश्य से है, व्यक्तिगत डायग्नोस्टिक स्कैन नहीं।',

    // Buttons & Status
    btn_book_now: 'अपॉइंटमेंट लें',
    btn_view_details: 'विवरण देखें',
    btn_cancel: 'रद्द करें',
    btn_reschedule: 'समय बदलें',
    btn_filter: 'फ़िल्टर करें',
    btn_clear: 'रीसेट करें',
    verified_facility: 'सत्यापित केंद्र',
    open_24_7: '24x7 खुला',
    btn_go_back: 'पीछे जाएं',
    btn_home: 'डैशबोर्ड',
    login_title: 'मेडीकियोस्क में लॉगिन करें',
    login_subtitle: 'आपके और आपके परिवार के लिए सरल व सुरक्षित स्वास्थ्य सेवा',
    login_identifier_label: 'मोबाइल नंबर या ईमेल',
    login_identifier_placeholder: '१० अंकों का मोबाइल नंबर या ईमेल दर्ज करें',
    login_password_label: 'पासवर्ड',
    login_password_placeholder: 'अपना पासवर्ड दर्ज करें',
    login_btn: 'लॉगिन करें',
    login_forgot_password: 'पासवर्ड भूल गए?',
    login_forgot_desc: 'पासवर्ड सहायता के लिए कियोस्क ऑपरेटर से संपर्क करें या 108 पर कॉल करें।',
    login_demo_title: '१-क्लिक त्वरित डेमो खाते:',
    login_dont_have_account: 'नए मरीज? यहां पंजीकरण करें',
    dashboard_welcome: 'मेडीकियोस्क में आपका स्वागत है',
    dashboard_subtitle: 'आगे बढ़ने के लिए नीचे किसी भी सेवा बॉक्स पर क्लिक करें',
    view_front: 'सामने का दृश्य',
    view_back: 'पीछे का दृश्य',
    view_left: 'बाईं ओर',
    view_right: 'दाईं ओर',
    view_zoom_in: 'बड़ा करें (+)',
    view_zoom_out: 'छोटा करें (-)',
    view_reset: 'रीसेट करें',
    status_completed: 'पूर्ण',
    status_urgent: 'तत्काल ध्यान',
    status_warning: 'लंबित',
    status_info: 'जानकारी',
    module_records: 'मरीज रिकॉर्ड्स',
    module_records_desc: 'डिजिटल स्वास्थ्य कार्ड, पुरानी जांच और मुख्य स्वास्थ्य आंकड़े देखें।',
    module_anatomy: '3D मानव शरीर',
    module_anatomy_desc: 'शरीर के मुख्य अंगों को 3D में देखें और सरल स्वास्थ्य नियम समझें।',
    module_appointments: 'डॉक्टर परामर्श',
    module_appointments_desc: 'विशेषज्ञ डॉक्टर खोजें और क्लिनिक अपॉइंटमेंट बुक करें।',
    module_reports: 'मेडिकल रिपोर्ट विश्लेषक',
    module_reports_desc: 'लैब रिपोर्ट अपलोड करें और सरल शब्दों में सामान्य सीमा जानें।',
    module_facilities: 'नजदीकी अस्पताल',
    module_facilities_desc: 'प्रमाणित अस्पताल, पैथोलॉजी लैब और जन औषधि केंद्र खोजें।',
    module_schemes: 'सरकारी योजनाएं व बीमा',
    module_schemes_desc: 'आयुष्मान भारत, राज्य योजनाएं और मुफ्त इलाज की जानकारी।',
    module_support: 'सहायता व आपातकाल',
    module_support_desc: 'सीधी एम्बुलेंस सेवा (108/112) और बहुभाषी AI स्वास्थ्य मित्र।',
    module_settings: 'प्रोफ़ाइल व सेटिंग्स',
    module_settings_desc: 'अपनी भाषा, पता और आपातकालीन संपर्क नंबर बदलें।'
  },
  mr: {
    // Navigation & Common
    platform_name: 'मेडीकिओस्क',
    platform_tagline: 'स्मार्ट आरोग्य सेवा व 3D वैद्यकीय रचना',
    nav_home: 'मुख्यपृष्ठ',
    nav_dashboard: 'माझे आरोग्य',
    nav_upload_report: 'अहवाल अपलोड',
    nav_analysis: 'अहवाल विश्लेषण',
    nav_disease_info: 'आजारांची माहिती',
    nav_anatomy: '3D मानवी शरीर',
    nav_doctors: 'डॉक्टर शोधा',
    nav_my_reports: 'माझे अहवाल',
    nav_profile: 'प्रोफाइल व सेटिंग्स',
    nav_reports: 'अहवाल विश्लेषक',
    nav_facilities: 'जवळची रुग्णालये',
    nav_schemes: 'शासकीय योजना व विमा',
    nav_admin: 'प्रशासक पोर्टल',
    nav_login: 'लॉग इन',
    nav_register: 'नोंदणी',
    nav_logout: 'लॉग आउट',
    emergency_call: 'तातडीची रुग्णवाहिका: 108',
    emergency_title: 'वैद्यकीय आणीबाणी?',
    emergency_subtitle: 'त्वरित 108 (रुग्णवाहिका) किंवा 112 वर कॉल करा. विनामूल्य २४/७ सेवा.',

    // Home Page
    hero_title: 'आरोग्य सेवा आता प्रत्येकासाठी सोपी',
    hero_subtitle: 'रुग्णांना निष्णात डॉक्टर्स, रक्त तपासणी लॅब्स, अहवालांचे सोपे विश्लेषण, शासकीय आरोग्य योजना आणि 3D मानवी अवयव रचनेशी जोडणारे डिजिटल व्यासपीठ.',
    hero_search_placeholder: 'डॉक्टर, रुग्णालय, जन औषधी किंवा योजना शोधा...',
    hero_search_btn: 'शोधा',
    quick_help_rural: 'ग्रामीण व शहरी सर्वांसाठी सहज सुलभ',
    quick_help_rural_desc: 'मराठी, हिंदी आणि इंग्रजीत उपलब्ध. कमी इंटरनेट वेगातही सुरळीतपणे कार्यक्षम.',

    // Feature Cards
    feature_appointments_title: 'डॉक्टर सल्लामसलत',
    feature_appointments_desc: 'प्रमाणित तज्ज्ञ शोधा, क्लिनिकचा पत्ता व फी तपासा आणि सोयीनुसार थेट अपॉइंटमेंट बुक करा.',
    feature_reports_title: 'वैद्यकीय अहवाल समजून घ्या',
    feature_reports_desc: 'रक्त चाचणी अहवाल अपलोड करा आणि प्रमाण सामान्य मर्यादेत आहे का हे सोप्या मराठीत जाणून घ्या.',
    feature_anatomy_title: 'इंटरॲक्टिव्ह 3D शरीर रचना',
    feature_anatomy_desc: 'मेंदू, हृदय, फुफ्फुसे, यकृत, जठर या अवयवांची 3D मध्ये पाहणी करा आणि संबंधित आजारांची माहिती घ्या.',
    feature_facilities_title: 'जवळच्या आरोग्य सुविधा',
    feature_facilities_desc: 'आपल्या परिसरातील शासकीय व खाजगी रुग्णालये, पॅथॉलॉजी लॅब्स आणि स्वस्त जन औषधी केंद्रे शोधा.',
    feature_schemes_title: 'शासकीय योजना व विमा',
    feature_schemes_desc: 'महात्मा जोतीराव फुले जन आरोग्य योजना (MJPJAY), आयुष्मान भारत, मोफत उपचार पात्रता व विमा क्लेम मार्गदर्शन.',

    // Assistant
    assistant_title: 'बहुभाषी व्हॉइस आरोग्य सहाय्यक',
    assistant_placeholder: 'खोकला/ताप घरगुती उपाय, अहवाल किंवा डॉक्टर विचारा...',
    assistant_send: 'पाठवा',
    assistant_disclaimer: 'केवळ शैक्षणिक सहाय्यक. हे औषध किंवा वैद्यकीय निदान नाही. आणीबाणीत 108 डायल करा.',
    assistant_voice_ready: 'आवाज इनपुट उपलब्ध',

    // Report Analyzer
    report_title: 'वैद्यकीय अहवाल विश्लेषक',
    report_subtitle: 'आपल्या रक्त चाचणीचा फोटो किंवा PDF अपलोड करा. आमचे स्मार्ट OCR तंत्रज्ञान घटक वेगळे करून सोप्या भाषेत अर्थ सांगते.',
    report_upload_drag: 'रक्त चाचणीचा अहवाल (PDF किंवा फोटो) येथे निवडा',
    report_upload_formats: 'PDF, PNG, JPG समर्थित (कमाल १६ MB)',
    report_btn_analyze: 'अहवाल तपासा',
    report_btn_demo: 'नमुना अहवाल लोड करा',
    report_disclaimer_banner: 'केवळ शैक्षणिक माहिती. हे स्वयंचलित विश्लेषण डॉक्टरांच्या प्रत्यक्ष तपासणीची जागा घेऊ शकत नाही.',
    report_normal: 'सामान्य मर्यादेत',
    report_high: 'संदर्भ मर्यादेपेक्षा जास्त',
    report_low: 'संदर्भ मर्यादेपेक्षा कमी',

    // 3D Anatomy
    anatomy_title: 'इंटरॲक्टिव्ह 3D मानवी शरीर रचना',
    anatomy_subtitle: 'शरीराच्या अवयवावर क्लिक करा आणि त्याचे स्थान, मुख्य कार्य आणि संबंधित आजारांची शैक्षणिक माहिती मिळवा.',
    anatomy_controls_hint: 'फिरवण्यासाठी ड्रॅग करा | झूम करण्यासाठी स्क्रोल करा | माहितीसाठी अवयवावर क्लिक करा',
    anatomy_disclaimer: 'शैक्षणिक 3D सादरीकरण. हे केवळ समजावून सांगण्यासाठी असून प्रत्यक्ष निदानाचा भाग नाही.',

    // Buttons & Status
    btn_book_now: 'अपॉइंटमेंट बुक करा',
    btn_view_details: 'तपशील पहा',
    btn_cancel: 'रद्द करा',
    btn_reschedule: 'वेळ बदला',
    btn_filter: 'फिल्टर',
    btn_clear: 'रीसेट',
    verified_facility: 'सत्यापित केंद्र',
    open_24_7: '२४x७ खुले',
    btn_go_back: 'मागे जा',
    btn_home: 'मुख्य डॅशबोर्ड',
    login_title: 'मेडीकिओस्क मध्ये लॉगिन करा',
    login_subtitle: 'आपल्या व कुटुंबासाठी सोपी, आधुनिक आणि सुरक्षित आरोग्य सेवा',
    login_identifier_label: 'मोबाईल नंबर किंवा ईमेल',
    login_identifier_placeholder: '१० अंकी मोबाईल नंबर किंवा ईमेल टाका',
    login_password_label: 'पासवर्ड',
    login_password_placeholder: 'आपला पासवर्ड टाका',
    login_btn: 'लॉगिन करा',
    login_forgot_password: 'पासवर्ड विसरलात?',
    login_forgot_desc: 'पासवर्ड संदर्भात मदतीसाठी किओस्क केंद्रचालकाशी बोला किंवा मोफत १०८ नंबरवर कॉल करा.',
    login_demo_title: '१-क्लिक चाचणी खाती (डेमो वापरकर्ते):',
    login_dont_have_account: 'नवीन रुग्ण आहात? येथे नोंदणी करा',
    dashboard_welcome: 'मेडीकिओस्क मध्ये आपले स्वागत आहे',
    dashboard_subtitle: 'पुढे जाण्यासाठी खालील कोणत्याही आरोग्य सेवेवर क्लिक करा',
    view_front: 'समोरील दृश्य',
    view_back: 'मागील दृश्य',
    view_left: 'डावी बाजू',
    view_right: 'उजवी बाजू',
    view_zoom_in: 'मोठे करा (+)',
    view_zoom_out: 'लहान करा (-)',
    view_reset: 'मूळ स्थिती',
    status_completed: 'पूर्ण झाले',
    status_urgent: 'तातडीचे लक्ष',
    status_warning: 'प्रलंबित',
    status_info: 'माहिती',
    module_records: 'माझे आरोग्य रेकॉर्ड्स',
    module_records_desc: 'डिजिटल हेल्थ कार्ड, मागील तपासण्या आणि महत्वाच्या नोंदी.',
    module_anatomy: '3D मानवी शरीर रचना',
    module_anatomy_desc: 'अवयवांची 3D रचना, कार्ये आणि आजारांची सोप्या मराठीत माहिती.',
    module_appointments: 'डॉक्टर सल्लामसलत',
    module_appointments_desc: 'तज्ज्ञ डॉक्टर्स शोधा आणि क्लिनिक भेट निश्चित करा.',
    module_reports: 'वैद्यकीय अहवाल विश्लेषक',
    module_reports_desc: 'रक्त चाचणी अहवाल अपलोड करा आणि प्रमाण सामान्य आहे का ते तपासा.',
    module_facilities: 'जवळची रुग्णालये',
    module_facilities_desc: 'प्रमाणित रुग्णालये, लॅब आणि स्वस्त जन औषधी केंद्र शोधा.',
    module_schemes: 'शासकीय योजना व विमा',
    module_schemes_desc: 'महात्मा फुले योजना (MJPJAY), आयुष्मान भारत व मोफत उपचार.',
    module_support: 'मदत व आणीबाणी',
    module_support_desc: 'तातडीची रुग्णवाहिका (108/112) आणि व्हॉइस आरोग्य सहाय्यक.',
    module_settings: 'प्रोफाइल व सेटिंग्स',
    module_settings_desc: 'भाषा, पत्ता आणि आपत्कालीन संपर्क क्रमांक अद्ययावत करा.'
  }
};

export const LanguageProvider = ({ children }) => {
  const [language, setLanguage] = useState(() => {
    return localStorage.getItem('medikiosk_lang') || 'en';
  });

  useEffect(() => {
    localStorage.setItem('medikiosk_lang', language);
    if (typeof document !== 'undefined') {
      document.documentElement.lang = language;
      const dict = translations[language] || translations.en;
      document.title = `${dict.platform_name} — ${dict.hero_title}`;
    }
  }, [language]);

  const t = (key) => {
    const langDict = translations[language] || translations.en;
    return langDict[key] || translations.en[key] || key;
  };

  const tr = (enText, hiText, mrText) => {
    if (language === 'hi') return hiText || enText;
    if (language === 'mr') return mrText || enText;
    return enText;
  };

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t, tr }}>
      {children}
    </LanguageContext.Provider>
  );
};

export const useLanguage = () => useContext(LanguageContext);
