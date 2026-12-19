import os
import io
import re
import hashlib
import logging
import threading
from PIL import Image, ImageOps
import pypdf
from services.image_utils import open_image_safe

logger = logging.getLogger(__name__)

# Content-hash cache for extracted OCR text (sub-millisecond repeat/re-analysis)
_OCR_TEXT_CACHE = {}
_OCR_CACHE_LOCK = threading.Lock()
_MAX_OCR_CACHE_ENTRIES = 64

# Check if pytesseract or rapidocr can run (lazy load to keep worker RAM well within 512MB)
os.environ.setdefault('OMP_NUM_THREADS', '1')
os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
try:
    from rapidocr_onnxruntime import RapidOCR
    RAPID_OCR_AVAILABLE = True
    _rapid_ocr_engine = None
    _rapid_ocr_lock = threading.Lock()

    def get_rapid_ocr_engine():
        global _rapid_ocr_engine
        if _rapid_ocr_engine is None:
            with _rapid_ocr_lock:
                if _rapid_ocr_engine is None:
                    # Skip angle classifier while keeping RapidOCR default detector/recognizer for best speed+memory balance
                    _rapid_ocr_engine = RapidOCR(use_cls=False)
        return _rapid_ocr_engine

    def prewarm_ocr_engine():
        """Optional manual pre-warm; never run eagerly at import time on constrained containers."""
        def _warm():
            try:
                get_rapid_ocr_engine()
            except Exception:
                pass
        t = threading.Thread(target=_warm, daemon=True)
        t.start()
except Exception:
    RAPID_OCR_AVAILABLE = False
    def prewarm_ocr_engine():
        pass

try:
    import pytesseract
    PYTESSERACT_AVAILABLE = True
except Exception:
    PYTESSERACT_AVAILABLE = False

# Dictionary of standard medical parameters, normal ranges, units, associated organs, and multilingual explanations
MEDICAL_DICTIONARY = {
    # -------------------------------------------------------------
    # 1. Complete Blood Count (CBC) / Hematology
    # -------------------------------------------------------------
    'hemoglobin': {
        'aliases': [
            'hemoglobin', 'hb', 'hgb', 'haemoglobin', 'total hb', 's. hemoglobin',
            's.haemoglobin', 'total haemoglobin', 'totalhaemoglobin', 'totalhemoglobin',
            'hb%', 'haemoglobin (hb)', 'hemoglobin (hb)'
        ],
        'display_name': 'Hemoglobin (Hb)',
        'unit': 'g/dL',
        'low_ref': 12.0,
        'high_ref': 16.5,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'Protein in red blood cells that transports vital oxygen from your lungs to tissues across the body.',
        'meaning_hi': 'लाल रक्त कोशिकाओं में पाया जाने वाला प्रोटीन जो फेफड़ों से पूरे शरीर में ऑक्सीजन पहुंचाता है।',
        'meaning_mr': 'लाल रक्तपेशींमधील प्रथिन जे फुफ्फुसांमधून शरीरातील सर्व अवयवांना प्राणवायू (ऑक्सिजन) पुरवते.',
        'low_advice_en': 'Low value (anemia) causes fatigue, paleness, or breathlessness. Iron-rich foods (spinach, jaggery, beetroot) and vitamin C are recommended.',
        'low_advice_hi': 'कम स्तर (एनीमिया) से कमजोरी व सांस फूलना संभव है। हरी पत्तेदार सब्जियां, गुड़ और आयरनयुक्त आहार लें।',
        'low_advice_mr': 'कमी प्रमाणामुळे (ॲनिमिया/रक्तक्षय) थकवा व धाप लागते. आहारात गूळ, पालक, डाळिंब व लोहयुक्त घटकांचा समावेश करा.',
        'high_advice_en': 'Elevated levels may reflect dehydration, smoking, or living at higher altitudes.',
        'high_advice_hi': 'अधिक स्तर डिहाइड्रेशन (पानी की कमी) या धूम्रपान से संबंधित हो सकता है।',
        'high_advice_mr': 'जास्त प्रमाण शरीरातील पाण्याचे प्रमाण कमी असणे किंवा जास्त उंचीवर राहण्याशी संबंधित असू शकते.'
    },
    'rbc': {
        'aliases': ['rbc', 'red blood cell count', 'total rbc', 'erythrocyte count', 'rbc count'],
        'display_name': 'Red Blood Cell (RBC) Count',
        'unit': 'million/mcL',
        'low_ref': 4.2,
        'high_ref': 5.8,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'The total count of oxygen-carrying erythrocytes circulating in the bloodstream.',
        'meaning_hi': 'शरीर में ऑक्सीजन संचारित करने वाली लाल रक्त कोशिकाओं की कुल संख्या।',
        'meaning_mr': 'रक्तातील प्राणवायू वाहून नेणाऱ्या तांबड्या पेशींची एकूण संख्या.',
        'low_advice_en': 'Low RBCs suggest blood loss, nutritional anemia, or decreased marrow production.',
        'low_advice_hi': 'कम आरबीसी पोषण की कमी, खून की कमी या रक्तस्राव का संकेत है।',
        'low_advice_mr': 'कमी प्रमाण कुपोषण, व्हिटॅमिन बी१२ ची कमतरता किंवा अंतर्गत रक्तस्राव दर्शवू शकते.',
        'high_advice_en': 'High RBC count (polycythemia) warrants hydration and cardiovascular review.',
        'high_advice_hi': 'अधिक आरबीसी से खून गाढ़ा हो सकता है; पर्याप्त पानी पिएं।',
        'high_advice_mr': 'वाढलेले प्रमाण रक्त घट्ट होण्यास कारणीभूत ठरू शकते; भरपूर पाणी प्यावे.'
    },
    'wbc': {
        'aliases': [
            'wbc', 'white blood cells', 'total leukocyte count', 'tlc', 'white blood cell count',
            'leukocyte count', 'w.b.c.count', 'w.b.c.', 'wbccount', 'w.b.c', 'wbc.count', 'w.bccount',
            'totalleukocytecount', 'total leukocytes', 'total leucocyte count', 'wbc count',
            'total wbc count', 'total wbc', 'wbc total'
        ],
        'display_name': 'Total Leukocyte Count (WBC)',
        'unit': '/cu mm',
        'low_ref': 4000,
        'high_ref': 11000,
        'category': 'cbc',
        'associated_organ': 'lungs',
        'meaning_en': 'Immune defence cells that actively protect your body from infections and foreign pathogens.',
        'meaning_hi': 'रोग प्रतिरोधक कोशिकाएं जो शरीर को बैक्टीरिया और वायरस के संक्रमण से बचाती हैं।',
        'meaning_mr': 'रोगप्रतिकारक पेशी ज्या शरीराचे विषाणू व जिवाणूंच्या संसर्गापासून रक्षण करतात.',
        'low_advice_en': 'Low counts (leukopenia) may arise from viral infections or immunosuppressive conditions.',
        'low_advice_hi': 'कम स्तर वायरल संक्रमण या कमजोर प्रतिरक्षा का संकेत हो सकता है।',
        'low_advice_mr': 'कमी प्रमाणामुळे शरीराची संसर्गाशी लढण्याची प्रतिकारशक्ती तात्पुरती मंदावलेली असू शकते.',
        'high_advice_en': 'Elevated counts usually indicate active bacterial infection, acute inflammation, or physical stress.',
        'high_advice_hi': 'बढ़ा हुआ स्तर शरीर में किसी संक्रमण (इन्फेक्शन) या सूजन से लड़ने का संकेत देता है।',
        'high_advice_mr': 'वाढलेले प्रमाण शरीरात कसला तरी संसर्ग (इन्फेक्शन) किंवा सूज असल्याचे दर्शवते.'
    },
    'platelets': {
        'aliases': [
            'platelet count', 'platelets', 'plt', 'thrombocytes', 'total platelets',
            'plateletcount', 'totalplateletcount', 'platelets count', 'platelet'
        ],
        'display_name': 'Platelet Count',
        'unit': 'lakhs/cu mm',
        'low_ref': 1.5,
        'high_ref': 4.5,
        'category': 'cbc',
        'associated_organ': 'liver',
        'meaning_en': 'Essential cell fragments that clot blood at wound sites to halt bleeding.',
        'meaning_hi': 'रक्त कोशिकाएं जो चोट लगने पर खून का थक्का जमाकर रक्तस्राव को रोकती हैं।',
        'meaning_mr': 'रक्तातील पेशी घटक जे जखम झाल्यावर रक्त गोठवून रक्तस्राव थांबवण्याचे काम करतात.',
        'low_advice_en': 'Low platelets (thrombocytopenia, common in dengue/viral fevers) require monitoring for easy bruising.',
        'low_advice_hi': 'कम प्लेटलेट (डेंगू या वायरल बुखार में सामान्य) पर नजर रखनी चाहिए ताकि रक्तस्राव न हो।',
        'low_advice_mr': 'कमी प्लेटलेट्स (डेंग्यू किंवा व्हायरल तापात वारंवार दिसणारे) असल्यास अंतर्गत रक्तस्रावाचा धोका टाळण्यासाठी डॉक्टरी सल्ला आवश्यक.',
        'high_advice_en': 'High platelets can be reactive to systemic inflammation or iron deficiency.',
        'high_advice_hi': 'बढ़ा स्तर शरीर में किसी पुरानी सूजन या आयरन की कमी के कारण हो सकता है।',
        'high_advice_mr': 'जास्त प्रमाण शरीरातील जुनाट सूज किंवा लोहाच्या कमतरतेमुळे असू शकते.'
    },
    'pcv': {
        'aliases': ['pcv', 'hematocrit', 'hct', 'packed cell volume'],
        'display_name': 'Packed Cell Volume (Hematocrit)',
        'unit': '%',
        'low_ref': 36.0,
        'high_ref': 48.0,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'The percentage of blood volume occupied by red blood cells.',
        'meaning_hi': 'खून में लाल रक्त कोशिकाओं का प्रतिशत अनुपात।',
        'meaning_mr': 'रक्ताच्या एकूण घनतेमध्ये लाल रक्तपेशींचे शेकडा प्रमाण.',
        'low_advice_en': 'Low hematocrit correlates with anemia or chronic fluid overload.',
        'low_advice_hi': 'कम स्तर खून की कमी या अत्यधिक तरल प्रतिधारण का संकेत है।',
        'low_advice_mr': 'कमी प्रमाण ॲनिमियाचे लक्षण आहे; डॉक्टरी सल्ला घ्या.',
        'high_advice_en': 'High hematocrit is frequently seen in severe dehydration or hypoxia.',
        'high_advice_hi': 'अधिक स्तर पानी की कमी या श्वसन समस्याओं में देखा जाता है।',
        'high_advice_mr': 'जास्त प्रमाण शरीरातील निर्जलीकरण (डिहायड्रेशन) दर्शवते; पाणी जास्त प्यावे.'
    },
    'mcv': {
        'aliases': ['mcv', 'mean corpuscular volume'],
        'display_name': 'Mean Corpuscular Volume (MCV)',
        'unit': 'fL',
        'low_ref': 80.0,
        'high_ref': 100.0,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'Average physical size and volume of a single red blood cell.',
        'meaning_hi': 'लाल रक्त कोशिका के औसत आकार और आयतन का मापन।',
        'meaning_mr': 'एका लाल रक्तपेशीचा सरासरी आकार व घनफळ.',
        'low_advice_en': 'Low MCV indicates microcytic anemia, very characteristic of iron deficiency.',
        'low_advice_hi': 'कम एमसीवी आयरन की कमी से होने वाले एनीमिया का मुख्य लक्षण है।',
        'low_advice_mr': 'कमी प्रमाण हे लोहाच्या कमतरतेमुळे होणारे ॲनिमिया दर्शवते.',
        'high_advice_en': 'High MCV indicates macrocytic anemia, commonly related to Vitamin B12 or Folate deficiency.',
        'high_advice_hi': 'अधिक एमसीवी विटामिन बी12 या फोलिक एसिड की कमी से संबंधित होता है।',
        'high_advice_mr': 'जास्त प्रमाण व्हिटॅमिन बी१२ किंवा फॉलिक ॲसिडच्या कमतरतेशी संबंधित असते.'
    },
    'mch': {
        'aliases': ['mch', 'mean corpuscular hemoglobin'],
        'display_name': 'Mean Corpuscular Hemoglobin (MCH)',
        'unit': 'pg',
        'low_ref': 27.0,
        'high_ref': 33.0,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'Average amount of hemoglobin contained inside a single red blood cell.',
        'meaning_hi': 'प्रत्येक लाल रक्त कोशिका में मौजूद हीमोग्लोबिन की औसत मात्रा।',
        'meaning_mr': 'एका तांबड्या रक्तपेशीमध्ये असणारे सरासरी हिमोग्लोबिनचे प्रमाण.',
        'low_advice_en': 'Low MCH reflects hypochromic anemia (iron deficiency).',
        'low_advice_hi': 'कम एमसीएच आयरन की कमी को दर्शाता है।',
        'low_advice_mr': 'कमी प्रमाण शरीरातील लोहाच्या कमतरतेचे लक्षण आहे.',
        'high_advice_en': 'High MCH is frequently seen in macrocytic anemias.',
        'high_advice_hi': 'अधिक एमसीएच बी12 की कमी से संबंधित हो सकता है।',
        'high_advice_mr': 'जास्त प्रमाण बी१२ च्या कमतरतेशी संबंधित असू शकते.'
    },
    'esr': {
        'aliases': ['esr', 'erythrocyte sedimentation rate', 'sed rate', 'westergren esr'],
        'display_name': 'Erythrocyte Sedimentation Rate (ESR)',
        'unit': 'mm/hr',
        'low_ref': 0.0,
        'high_ref': 20.0,
        'category': 'cbc',
        'associated_organ': 'lungs',
        'meaning_en': 'Rate at which red blood cells settle, acting as a non-specific inflammatory gauge.',
        'meaning_hi': 'शरीर में सूजन, जोड़ों के दर्द या संक्रमण का आकलन करने वाला टेस्ट।',
        'meaning_mr': 'शरीरातील सूज, संसर्ग किंवा संधिवातासारख्या त्रासाचे प्रमाण दर्शवणारी चाचणी.',
        'low_advice_en': 'Normal baseline settling rate.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य निरोगी स्थिती.',
        'high_advice_en': 'Elevated ESR signals bodily inflammation, autoimmune response, or ongoing infection.',
        'high_advice_hi': 'बढ़ा स्तर शरीर में किसी छिपी सूजन, संक्रमण या गठिया का संकेत देता है।',
        'high_advice_mr': 'वाढलेला ईएसआर शरीरातील सूज, सांधेदुखी किंवा जुनाट संसर्ग दर्शवतो; डॉक्टरांशी संपर्क साधा.'
    },

    # -------------------------------------------------------------
    # 2. Metabolic & Pancreatic Glycemic Panel (Diabetes)
    # -------------------------------------------------------------
    'glucose_fasting': {
        'aliases': [
            'fasting blood sugar', 'fasting glucose', 'fbs', 'blood glucose fasting',
            'glucose fasting', 'fasting blood glucose', 'fastingbloodsugar', 'fastingglucose',
            'glucose fasting (plasma)', 'glucose fasting(plasma)', 'fbs (plasma)',
            'glucose (f)', 'glucose(f)', 'fasting plasma glucose', 'fastingplasmaglucose'
        ],
        'display_name': 'Fasting Blood Sugar (FBS)',
        'unit': 'mg/dL',
        'low_ref': 70.0,
        'high_ref': 100.0,
        'category': 'diabetes',
        'associated_organ': 'pancreas',
        'meaning_en': 'Blood glucose concentration measured after 8 to 10 hours of overnight fasting; regulated by pancreatic beta-cell insulin.',
        'meaning_hi': 'रात भर (8-10 घंटे) भूखे रहने के बाद खून में शर्करा का स्तर; पैंक्रियाज के इंसुलिन से नियंत्रित होता है।',
        'meaning_mr': '८ ते १० तास उपाशीपोटी घेतलेल्या रक्तातील साखरेचे प्रमाण; स्वादुपिंडातील इन्सुलिनद्वारे नियंत्रित केले जाते.',
        'low_advice_en': 'Hypoglycemia (<70 mg/dL) causes dizziness, shaking, sweating. Ingest simple fast carbohydrates immediately.',
        'low_advice_hi': 'लो शुगर से पसीना, चक्कर व कंपकंपी आ सकती है; तुरंत ग्लूकोज या मीठा पानी लें।',
        'low_advice_mr': 'साखर फार कमी झाल्यास थरथर, घाम व चक्कर येते; त्वरित गूळ किंवा साखर खावी.',
        'high_advice_en': '100-125 mg/dL indicates prediabetes; >=126 mg/dL indicates diabetes. Minimize refined sugar and carbohydrates.',
        'high_advice_hi': '100 से अधिक मान प्रीडायबिटीज और 126 से अधिक डायबिटीज की ओर इशारा करता है। मीठा कम करें।',
        'high_advice_mr': '१०० पेक्षा जास्त प्रमाण प्रीडायबेटिस तर १२६ पेक्षा जास्त असल्यास मधुमेह दर्शवते; भात, साखर कमी करा.'
    },
    'glucose_pp': {
        'aliases': [
            'post prandial blood sugar', 'ppbs', 'glucose pp', 'postprandial glucose',
            'pp blood sugar', 'post prandial glucose', '2hr pp glucose', 'postprandialbloodsugar',
            'postprandialglucose', 'glucose pp (plasma)', 'glucose pp(plasma)', 'ppbs (plasma)', 'pp glucose',
            'glucose (pp)', 'glucose(pp)', 'pp plasma glucose', 'ppbs(plasma)'
        ],
        'display_name': 'Postprandial Blood Sugar (PPBS)',
        'unit': 'mg/dL',
        'low_ref': 80.0,
        'high_ref': 140.0,
        'category': 'diabetes',
        'associated_organ': 'pancreas',
        'meaning_en': 'Blood glucose concentration measured exactly 2 hours after a standard meal; tests pancreatic insulin secretion capacity.',
        'meaning_hi': 'भोजन करने के ठीक 2 घंटे बाद खून में शुगर का स्तर; पैंक्रियाज की क्षमता दर्शाता है।',
        'meaning_mr': 'जेवणानंतर बरोबर २ तासांनी तपासलेले रक्तातील साखरेचे प्रमाण; स्वादुपिंडाची कार्यक्षमता दर्शवते.',
        'low_advice_en': 'Low post-meal sugar can result from delayed gastric emptying or medication overshoot.',
        'low_advice_hi': 'भोजन पश्चात कम शुगर दवाओं के असंतुलन से हो सकती है।',
        'low_advice_mr': 'कमी प्रमाण असल्यास डॉक्टरांच्या सल्ल्याने औषधांचे डोस तपासून घ्या.',
        'high_advice_en': 'Values > 140 mg/dL indicate impaired glucose tolerance; > 200 mg/dL confirms clinical diabetes.',
        'high_advice_hi': '140 से अधिक मान शुगर प्रोसेसिंग में गड़बड़ी दिखाता है; वॉक करें व आहार नियंत्रित रखें।',
        'high_advice_mr': '१४० पेक्षा जास्त प्रमाण मधुमेहाची लक्षणे दर्शवते; नियमित चालण्याचा व्यायाम करा.'
    },
    'glucose_random': {
        'aliases': [
            'random blood sugar', 'randombloodsugar', 'rbs', 'random glucose',
            'randomglucose', 'random blood glucose', 'randombloodglucose',
            'blood sugar random', 'bloodsugarrandom'
        ],
        'display_name': 'Random Blood Sugar (RBS)',
        'unit': 'mg/dL',
        'low_ref': 70.0,
        'high_ref': 140.0,
        'category': 'diabetes',
        'associated_organ': 'pancreas',
        'meaning_en': 'Blood glucose measured at any random time, offering a quick glycemic screen.',
        'meaning_hi': 'किसी भी समय ली गई रक्त शर्करा की तात्कालिक जांच।',
        'meaning_mr': 'दिवसाच्या कोणत्याही वेळी मोजलेली रक्तातील साखर.',
        'low_advice_en': 'Low random glucose (<70 mg/dL) requires quick carb intake.',
        'low_advice_hi': 'तुरंत मीठा पानी या ग्लूकोज लें।',
        'low_advice_mr': 'त्वरित साखर किंवा बिस्किटे खावीत.',
        'high_advice_en': 'Values > 200 mg/dL accompanied by excessive thirst or urination suggest clinical diabetes.',
        'high_advice_hi': '200 से अधिक स्तर पर डॉक्टर से मिलकर विस्तृत जांच कराएं।',
        'high_advice_mr': '२०० पेक्षा जास्त असल्यास डॉक्टरांचा तातडीने सल्ला घ्या.'
    },
    'hba1c': {
        'aliases': [
            'hba1c', 'glycated hemoglobin', 'glycosylated hemoglobin', 'a1c', 'glycohemoglobin',
            'glycosylatedhaemoglobin', 'glycosylatedhemoglobin', 'glycatedhaemoglobin', 'glycatedhemoglobin',
            'glycosylated haemoglobin', 'glycated haemoglobin', '%glycosylatedhaemoglobin', '%glycatedhemoglobin',
            '%glycosylatedhaemoglobinofblood', 'glycosylatedhaemoglobinofblood'
        ],
        'display_name': 'HbA1c (Glycated Hemoglobin)',
        'unit': '%',
        'low_ref': 4.0,
        'high_ref': 5.6,
        'category': 'diabetes',
        'associated_organ': 'pancreas',
        'meaning_en': 'Reflects your average blood sugar control over the previous 90 days (3 months); gold standard for diabetes monitoring.',
        'meaning_hi': 'पिछले 3 महीनों (90 दिनों) का औसत शुगर स्तर दर्शाने वाला सबसे सटीक टेस्ट।',
        'meaning_mr': 'गेल्या ३ महिन्यांतील रक्तातील साखरेची सरासरी पातळी अचूक मोजणारी चाचणी.',
        'low_advice_en': 'Values under 4.0% may occur in hemolytic conditions or frequent hypoglycemia.',
        'low_advice_hi': 'बहुत कम स्तर बार-बार लो शुगर होने का संकेत हो सकता है।',
        'low_advice_mr': 'खूप कमी प्रमाण वारंवार साखर कमी होणे किंवा रक्ताचे आजार दर्शवू शकते.',
        'high_advice_en': '5.7-6.4% indicates prediabetes; >=6.5% indicates diabetes. Structured lifestyle and diet modifications are essential.',
        'high_advice_hi': '5.7% से 6.4% प्रीडायबिटीज व 6.5% से ऊपर डायबिटीज है; डॉक्टर से परामर्श कर दवाएं शुरू करें।',
        'high_advice_mr': '५.७% ते ६.४% प्रीडायबेटिस तर ६.५% पेक्षा जास्त प्रमाण मधुमेह दर्शवते; तात्काळ डॉक्टरांना भेटा.'
    },

    # -------------------------------------------------------------
    # 3. Cardiovascular & Lipid Profile
    # -------------------------------------------------------------
    'cholesterol': {
        'aliases': ['total cholesterol', 'cholesterol', 'serum cholesterol', 's. cholesterol', 'totalcholesterol', 'serumcholesterol', 's.cholesterol'],
        'display_name': 'Total Cholesterol',
        'unit': 'mg/dL',
        'low_ref': 125.0,
        'high_ref': 200.0,
        'category': 'lipids',
        'associated_organ': 'heart',
        'meaning_en': 'Total circulating lipids in blood necessary for cell membranes and steroid hormone synthesis.',
        'meaning_hi': 'खून में मौजूद कुल वसा; अधिक होने पर दिल की धमनियों में रुकावट पैदा कर सकती है।',
        'meaning_mr': 'रक्तातील चरबीयुक्त घटक; जास्त वाढल्यास हृदयाच्या रक्तवाहिन्यांमध्ये अडथळा निर्माण होतो.',
        'low_advice_en': 'Unusually low cholesterol may link to malabsorption or hyperthyroidism.',
        'low_advice_hi': 'अत्यधिक कम स्तर कुपोषण से संबंधित हो सकता है।',
        'low_advice_mr': 'फार कमी प्रमाण कुपोषण किंवा थायरॉईडच्या त्रासाशी संबंधित असू शकते.',
        'high_advice_en': 'Elevated cholesterol (>200 mg/dL) accelerates arterial plaque buildup. Limit saturated fats, trans fats, and deep-fried snacks.',
        'high_advice_hi': 'बढ़ा स्तर दिल के दौरे का खतरा बढ़ाता है; तेल-घी कम करें और रोज 30 मिनट तेज चलें।',
        'high_advice_mr': 'वाढलेले कोलेस्ट्रॉल हृदयविकाराचा धोका वाढवते; तळलेले पदार्थ वर्ज्य करा व नियमित व्यायाम करा.'
    },
    'triglycerides': {
        'aliases': ['triglycerides', 'tg', 'serum triglycerides', 's. triglycerides', 's.triglycerides', 'serumtriglycerides', 'total triglycerides'],
        'display_name': 'Triglycerides',
        'unit': 'mg/dL',
        'low_ref': 50.0,
        'high_ref': 150.0,
        'category': 'lipids',
        'associated_organ': 'heart',
        'meaning_en': 'Fat stored in the body converted from unused dietary calories.',
        'meaning_hi': 'अतिरिक्त कैलोरी से बनने वाली वसा जो नसों में जम सकती है।',
        'meaning_mr': 'आहारातील अतिरिक्त कॅलरीजमुळे शरीरात साठवली जाणारी चरबी.',
        'low_advice_en': 'Low triglycerides are typically benign and associated with low-fat diets.',
        'low_advice_hi': 'कम स्तर सुरक्षित है।',
        'low_advice_mr': 'कमी प्रमाण सुरक्षित मानले जाते.',
        'high_advice_en': 'High triglycerides (>150 mg/dL) increase cardiovascular and pancreatic risk. Reduce sugar, alcohol, and refined carbohydrates.',
        'high_advice_hi': '150 से अधिक मान दिल व पैनक्रियाज के लिए हानिकारक है; शराब व मीठे से बचें।',
        'high_advice_mr': '१५० पेक्षा जास्त प्रमाण हृदय व स्वादुपिंडासाठी धोकादायक ठरते; गोड पदार्थ व मद्यपान टाळा.'
    },
    'hdl': {
        'aliases': ['hdl', 'hdl cholesterol', 'good cholesterol', 'high density lipoprotein', 'hdlcholesterol', 'hdl-c', 'hdlc', 's.hdl', 'serum hdl'],
        'display_name': 'HDL ("Good") Cholesterol',
        'unit': 'mg/dL',
        'low_ref': 40.0,
        'high_ref': 60.0,
        'category': 'lipids',
        'associated_organ': 'heart',
        'meaning_en': 'Protective lipoprotein that shuttles cholesterol away from arteries back to the liver for excretion.',
        'meaning_hi': 'अच्छा कोलेस्ट्रॉल जो नसों से वसा को हटाकर दिल की रक्षा करता है।',
        'meaning_mr': 'चांगले कोलेस्ट्रॉल जे रक्तवाहिन्यांमधील चरबी यकृताकडे पाठवून हृदयविकारापासून संरक्षण करते.',
        'low_advice_en': 'Low HDL (<40 mg/dL) raises heart disease risk. Boost it with aerobic exercise, nuts (almonds, walnuts), and olive oil.',
        'low_advice_hi': 'कम एचडीएल हृदय के लिए ठीक नहीं है; कसरत करें और बादाम-अखरोट खाएं।',
        'low_advice_mr': 'कमी प्रमाण हृदयविकाराचा धोका वाढवते; दररोज चालणे व सुकामेवा खाणे फायदेशीर ठरते.',
        'high_advice_en': 'Values >= 60 mg/dL offer strong cardioprotective benefit.',
        'high_advice_hi': '60 से अधिक मान दिल के लिए बहुत उत्तम और सुरक्षात्मक है।',
        'high_advice_mr': '६० पेक्षा जास्त प्रमाण हृदयासाठी अत्यंत सुरक्षित व उत्तम मानले जाते.'
    },
    'ldl': {
        'aliases': ['ldl', 'ldl cholesterol', 'bad cholesterol', 'low density lipoprotein', 'ldlcholesterol', 'ldl-c', 'ldlc', 's.ldl', 'serum ldl'],
        'display_name': 'LDL ("Bad") Cholesterol',
        'unit': 'mg/dL',
        'low_ref': 60.0,
        'high_ref': 100.0,
        'category': 'lipids',
        'associated_organ': 'heart',
        'meaning_en': 'Lipoprotein that deposits excess cholesterol onto artery walls, leading to atheroma plaques.',
        'meaning_hi': 'खराब कोलेस्ट्रॉल जो खून की नलियों में जमकर रुकावट बनाता है।',
        'meaning_mr': 'घातक कोलेस्ट्रॉल जे रक्तवाहिन्यांच्या आतील भिंतीवर साठून अडथळे निर्माण करते.',
        'low_advice_en': 'Low LDL is generally optimal for cardiovascular health.',
        'low_advice_hi': 'कम एलडीएल दिल के स्वास्थ्य के लिए सबसे बेहतर है।',
        'low_advice_mr': 'कमी एलडीएल हृदयाच्या आरोग्यासाठी उत्तम असते.',
        'high_advice_en': 'High LDL (>100 mg/dL, especially >130) is the prime cause of coronary artery disease. Clinician review advised.',
        'high_advice_hi': 'बढ़ा हुआ एलडीएल दिल के ब्लॉकेज का कारण बनता है; तुरंत डॉक्टर से परामर्श लें।',
        'high_advice_mr': 'वाढलेले एलडीएल रक्तवाहिन्या ब्लॉक करू शकते; तात्काळ डॉक्टरांचा सल्ला घेऊन उपचार सुरू करा.'
    },
    'vldl': {
        'aliases': ['vldl', 'vldl cholesterol', 'vldl-c', 'vldlc', 'very low density lipoprotein', 'vldlcholesterol'],
        'display_name': 'VLDL Cholesterol',
        'unit': 'mg/dL',
        'low_ref': 5.0,
        'high_ref': 30.0,
        'category': 'lipids',
        'associated_organ': 'heart',
        'meaning_en': 'Very low-density lipoprotein synthesized by liver to transport triglycerides throughout the body.',
        'meaning_hi': 'वेरी लो-डेंसिटी लिपोप्रोटीन जो यकृत द्वारा ट्राइग्लिसराइड्स को शरीर में संचारित करने के लिए बनता है।',
        'meaning_mr': 'यकृताद्वारे तयार होणारे अति-कमी घनतेचे लिपोप्रोटीन जे शरीरात ट्रायग्लिसराइड्सचे वहन करते.',
        'low_advice_en': 'Low values are generally favorable for cardiovascular wellness.',
        'low_advice_hi': 'कम स्तर हृदय के लिए अच्छा माना जाता है।',
        'low_advice_mr': 'कमी प्रमाण हृदयाच्या आरोग्यासाठी उत्तम मानले जाते.',
        'high_advice_en': 'Elevated VLDL is strongly associated with high triglycerides and elevated cardiovascular atheroma risk. Reduce refined carbs and sugars.',
        'high_advice_hi': 'बढ़ा वीएलडीएल हृदय रोगों और ट्राइग्लिसराइड्स के खतरे को बढ़ाता है; मीठा व तला भोजन कम करें।',
        'high_advice_mr': 'वाढलेले वीएलडीएल हृदयविकाराचा संभाव्य धोका वाढवते; गोड व तेलकट पदार्थ टाळा.'
    },
    'homocysteine': {
        'aliases': ['homocysteine', 'serum homocysteine', 'homocystine', 'homocystine test', 'serum homocystine', 'serumhomocystine'],
        'display_name': 'Serum Homocysteine',
        'unit': 'umol/L',
        'low_ref': 4.0,
        'high_ref': 15.0,
        'category': 'cardiac',
        'associated_organ': 'heart',
        'meaning_en': 'Amino acid biomarker; elevated levels inflame arterial linings and accelerate arterial clot/plaque formation.',
        'meaning_hi': 'रक्त में पाया जाने वाला अमीनो एसिड; बढ़ा स्तर धमनियों में सूजन और थक्के (क्लॉट) का खतरा पैदा करता है।',
        'meaning_mr': 'रक्तातील अमिनो ॲसिड; वाढल्यास रक्तवाहिन्यांमध्ये सूज येऊन हृदयविकार व रक्ताच्या गुठळ्या होण्याचा धोका वाढतो.',
        'low_advice_en': 'Desirable normal arterial vascular status.',
        'low_advice_hi': 'सामान्य और सुरक्षित स्थिति।',
        'low_advice_mr': 'सामान्य व सुरक्षित स्थिती.',
        'high_advice_en': 'Hyperhomocysteinemia indicates vascular inflammation and deficiency of Vitamin B12 or Folic Acid. Folic acid and B-complex supplementation recommended.',
        'high_advice_hi': 'बढ़ा होमोसिस्टीन फोलिक एसिड या विटामिन बी12 की कमी दिखाता है; हरी सब्जियां खाएं व डॉक्टर से मिलें।',
        'high_advice_mr': 'वाढलेले होमोसिस्टीन व्हिटॅमिन बी१२ किंवा फॉलिक ॲसिडच्या कमतरतेमुळे असू शकते; आहारात पालेभाज्या वाढवा व सल्ला घ्या.'
    },
    'troponin': {
        'aliases': ['troponin', 'troponin i', 'troponin t', 'cardiac troponin', 'trop i', 'trop t'],
        'display_name': 'Cardiac Troponin',
        'unit': 'ng/mL',
        'low_ref': 0.0,
        'high_ref': 0.04,
        'category': 'cardiac',
        'associated_organ': 'heart',
        'meaning_en': 'Specific cardiac contractile protein released into circulation during myocardial damage or heart attack.',
        'meaning_hi': 'हार्ट अटैक या दिल की मांसपेशियों में चोट लगने पर खून में मिलने वाला अत्यंत महत्वपूर्ण प्रोटीन।',
        'meaning_mr': 'हार्ट अटॅक किंवा हृदयाच्या स्नायूंना इजा झाल्यास रक्तात आढळणारे अत्यंत संवेदनशील प्रथिन.',
        'low_advice_en': 'Normal baseline indicates no active myocardial cell death.',
        'low_advice_hi': 'सामान्य स्वस्थ स्थिति, दिल को कोई तात्कालिक नुकसान नहीं है।',
        'low_advice_mr': 'सामान्य सुरक्षित स्थिती, हृदयाच्या स्नायूंना कोणताही तात्काळ धोका नाही.',
        'high_advice_en': 'CRITICAL ALERT: Elevated cardiac troponin indicates myocardial infarction / heart muscle injury. Seek immediate emergency cardiology care!',
        'high_advice_hi': 'गंभीर चेतावनी: बढ़ा हुआ ट्रोपोनिन हार्ट अटैक का संकेत हो सकता है; तुरंत नजदीकी अस्पताल के इमरजेंसी में जाएं!',
        'high_advice_mr': 'तातडीची चेतावणी: वाढलेले ट्रोपोनिन हे हृदयविकाराचा झटका (हार्ट अटॅक) दर्शवते; त्वरित आपत्कालीन वैद्यकीय मदत घ्या!'
    },
    'crp': {
        'aliases': ['crp', 'c-reactive protein', 'c reactive protein', 'hs crp', 'hs-crp'],
        'display_name': 'C-Reactive Protein (CRP)',
        'unit': 'mg/L',
        'low_ref': 0.0,
        'high_ref': 6.0,
        'category': 'cardiac',
        'associated_organ': 'heart',
        'meaning_en': 'Acute-phase reactant synthesized by the liver in response to systemic inflammation and arterial stress.',
        'meaning_hi': 'शरीर में सूजन, संक्रमण या हृदय रोगों के खतरे का सटीक मापदंड।',
        'meaning_mr': 'शरीरातील तीव्र सूज, संसर्ग किंवा हृदयविकाराचा संभाव्य धोका दर्शवणारा घटक.',
        'low_advice_en': 'Desirable baseline level reflecting low systemic inflammation.',
        'low_advice_hi': 'सामान्य स्थिति, शरीर में कोई गंभीर सूजन नहीं है।',
        'low_advice_mr': 'सामान्य सुरक्षित स्थिती, शरीरात कसलीही तीव्र सूज नाही.',
        'high_advice_en': 'Elevated CRP signals active bacterial infection, autoimmune flare, or heightened vascular risk. Immediate physician evaluation advised.',
        'high_advice_hi': 'बढ़ा स्तर गंभीर संक्रमण या दिल पर दबाव दिखाता है; तुरंत डॉक्टर को दिखाएं।',
        'high_advice_mr': 'वाढलेले प्रमाण शरीरात तीव्र संसर्ग किंवा हृदयावर ताण दर्शवते; त्वरित वैद्यकीय तपासणी करा.'
    },

    # -------------------------------------------------------------
    # 4. Kidney Function Test (KFT / RFT)
    # -------------------------------------------------------------
    'creatinine': {
        'aliases': ['creatinine', 'serum creatinine', 's. creatinine', 's.creatinine', 'serumcreatinine'],
        'display_name': 'Serum Creatinine',
        'unit': 'mg/dL',
        'low_ref': 0.6,
        'high_ref': 1.2,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Muscle metabolic waste byproduct filtered out exclusively by healthy renal glomeruli.',
        'meaning_hi': 'मांसपेशियों के टूटने से बनने वाला अपशिष्ट, जिसे स्वस्थ गुर्दे (किडनी) खून से छानते हैं।',
        'meaning_mr': 'स्नायूंच्या झिजेमुळे तयार होणारा टाकाऊ घटक, जो निरोगी मूत्रपिंड (किडनी) रक्तावाटे गाळून बाहेर टाकतात.',
        'low_advice_en': 'Low values are usually benign and linked to low muscle mass or low protein diets.',
        'low_advice_hi': 'कम स्तर आमतौर पर कम मांसपेशियों या कम प्रोटीन वाले आहार से जुड़ा होता है।',
        'low_advice_mr': 'कमी प्रमाण हे स्नायूंची ताकद कमी असणे किंवा कमी प्रथिनांच्या आहाराशी संबंधित असते.',
        'high_advice_en': 'Elevated creatinine indicates impaired renal filtration. Hydrate well, avoid nephrotoxic NSAIDs, and consult a nephrologist.',
        'high_advice_hi': 'बढ़ा स्तर किडनी पर दबाव या कार्यक्षमता कम होने का संकेत है; पानी पिएं व डॉक्टर से मिलें।',
        'high_advice_mr': 'वाढलेले प्रमाण हे किडनीचे कार्य मंदावल्याचे लक्षण आहे; पेनकिलर गोळ्या टाळा व डॉक्टरांना भेटा.'
    },
    'blood_urea': {
        'aliases': ['blood urea', 'urea', 'serum urea', 's. urea', 's.urea', 'bloodurea', 'serumurea'],
        'display_name': 'Blood Urea',
        'unit': 'mg/dL',
        'low_ref': 15.0,
        'high_ref': 40.0,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Nitrogen waste produced in liver from protein breakdown, eliminated through kidneys.',
        'meaning_hi': 'प्रोटीन के पचने से बनने वाला यूरिया जिसे गुर्दे मूत्र के जरिए बाहर निकालते हैं।',
        'meaning_mr': 'प्रथिनांच्या पचनानंतर तयार होणारा युरिया जो निरोगी किडन्या लघवीवाटे बाहेर टाकतात.',
        'low_advice_en': 'Low urea may be seen in low-protein diets or severe liver disorders.',
        'low_advice_hi': 'कम स्तर कम प्रोटीन वाले भोजन या यकृत की कमजोरी में देखा जाता है।',
        'low_advice_mr': 'कमी प्रमाण आहारातील कमी प्रोटीन किंवा यकृताच्या विकाराशी संबंधित असू शकते.',
        'high_advice_en': 'Elevated urea indicates dehydration, high-protein intake, or compromised renal clearance.',
        'high_advice_hi': 'बढ़ा यूरिया पानी की कमी या किडनी की समस्या दर्शाता है; पर्याप्त पानी पिएं।',
        'high_advice_mr': 'वाढलेले प्रमाण शरीरातील पाण्याचे प्रमाण कमी असणे किंवा किडनीचा विकार दर्शवते; भरपूर पाणी प्या.'
    },
    'bun': {
        'aliases': ['bun', 'blood urea nitrogen', 'urea nitrogen', 'bloodureanitrogen', 'ureanitrogen'],
        'display_name': 'Blood Urea Nitrogen (BUN)',
        'unit': 'mg/dL',
        'low_ref': 7.0,
        'high_ref': 20.0,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Direct measurement of nitrogen within circulating urea, sensitive indicator of renal hydration and perfusion.',
        'meaning_hi': 'खून में यूरिया नाइट्रोजन का प्रत्यक्ष मापन, किडनी के स्वास्थ्य और पानी की मात्रा का सूचक।',
        'meaning_mr': 'रक्तातील युरिया नायट्रोजनची पातळी, मूत्रपिंडाच्या कार्यक्षमतेचा अचूक मापदंड.',
        'low_advice_en': 'Low BUN can occur in malnutrition or overhydration.',
        'low_advice_hi': 'कम स्तर कुपोषण या अत्यधिक पानी पीने से हो सकता है।',
        'low_advice_mr': 'कमी प्रमाण अपुरे पोषण दर्शवू शकते.',
        'high_advice_en': 'Elevated BUN suggests decreased renal filtration, congestive heart failure, or dehydration.',
        'high_advice_hi': 'बढ़ा स्तर किडनी की कमजोरी या पानी की कमी दिखाता है; डॉक्टर से मिलें।',
        'high_advice_mr': 'वाढलेले प्रमाण किडनीवर ताण दर्शवते; डॉक्टरांचा सल्ला घ्या.'
    },
    'uric_acid': {
        'aliases': ['uric acid', 'serum uric acid', 's. uric acid', 's.uric acid', 'serumuricacid', 'uricacid'],
        'display_name': 'Serum Uric Acid',
        'unit': 'mg/dL',
        'low_ref': 3.5,
        'high_ref': 7.2,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Product of purine breakdown; crystallization causes severe joint pain (Gout) or kidney stones.',
        'meaning_hi': 'प्यूरीन के टूटने से बनने वाला एसिड; बढ़ने पर जोड़ों में दर्द (गठिया/गाउट) व पथरी हो सकती है।',
        'meaning_mr': 'प्युरिन घटकांमुळे तयार होणारे ॲसिड; जास्त वाढल्यास पायाच्या बोटांमध्ये सांधेदुखी (गाऊट) व मुतखडा होतो.',
        'low_advice_en': 'Low values are uncommon and usually insignificant clinically.',
        'low_advice_hi': 'कम स्तर आमतौर पर कोई चिंता की बात नहीं है।',
        'low_advice_mr': 'कमी प्रमाण सामान्यतः काळजीचे कारण नसते.',
        'high_advice_en': 'High uric acid (>7.2 mg/dL) precipitates gouty arthritis. Limit red meat, seafood, legumes, and beer. Drink 3L of water daily.',
        'high_advice_hi': 'अधिक यूरिक एसिड से जोड़ों में तेज दर्द होता है; दालें, मांस कम करें और खूब पानी पिएं।',
        'high_advice_mr': 'वाढलेले युरिक ॲसिड सांधेदुखी व मुतखडा करते; मांसाहार व मद्यपान टाळा, दररोज ३ लिटर पाणी प्या.'
    },

    # -------------------------------------------------------------
    # 5. Liver Function Test (LFT)
    # -------------------------------------------------------------
    'sgpt': {
        'aliases': ['sgpt', 'alt', 'alanine aminotransferase', 'sgpt / alt', 'alt (sgpt)', 'sgpt(alt)'],
        'display_name': 'SGPT / ALT (Liver Enzyme)',
        'unit': 'U/L',
        'low_ref': 7.0,
        'high_ref': 50.0,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Enzyme primarily localized in liver parenchymal cells; leaks into bloodstream during hepatic irritation.',
        'meaning_hi': 'लिवर कोशिकाओं में मौजूद एंजाइम; लिवर पर सूजन या दबाव आने पर रक्त में बढ़ जाता है।',
        'meaning_mr': 'यकृताच्या (लिव्हरच्या) पेशींमध्ये असणारे महत्त्वाचे एन्झाईम; यकृताला सूज किंवा ताण आल्यास रक्तात वाढते.',
        'low_advice_en': 'Normal baseline enzyme level.',
        'low_advice_hi': 'सामान्य स्वस्थ स्थिति।',
        'low_advice_mr': 'सामान्य निरोगी स्थिती.',
        'high_advice_en': 'Elevated ALT signals fatty liver (steatosis), viral hepatitis, or medication toxicity. Avoid alcohol and greasy foods.',
        'high_advice_hi': 'बढ़ा स्तर फैटी लिवर, हेपेटाइटिस या दवाओं का दुष्प्रभाव दिखाता है; तेल-मसाले से बचें।',
        'high_advice_mr': 'वाढलेले प्रमाण फॅटी लिव्हर किंवा कावीळ दर्शवते; मद्यपान व तेलकट जेवण पूर्णपणे बंद करा.'
    },
    'sgot': {
        'aliases': ['sgot', 'ast', 'aspartate aminotransferase', 'sgot / ast', 'ast (sgot)', 'sgot(ast)'],
        'display_name': 'SGOT / AST (Liver & Heart Enzyme)',
        'unit': 'U/L',
        'low_ref': 8.0,
        'high_ref': 45.0,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Enzyme found in liver, heart muscle, and skeletal muscle cells.',
        'meaning_hi': 'लिवर, हृदय और मांसपेशियों में पाया जाने वाला एंजाइम।',
        'meaning_mr': 'यकृत, हृदय आणि स्नायूंमध्ये असणारे एन्झाईम.',
        'low_advice_en': 'Normal baseline enzyme level.',
        'low_advice_hi': 'सामान्य स्वस्थ स्थिति।',
        'low_advice_mr': 'सामान्य निरोगी स्थिती.',
        'high_advice_en': 'Elevated AST occurs in liver inflammation, strenuous muscle exercise, or myocardial strain.',
        'high_advice_hi': 'बढ़ा एएसटी लिवर या मांसपेशियों पर खिंचाव का संकेत दे सकता है।',
        'high_advice_mr': 'वाढलेले प्रमाण यकृत किंवा हृदयावरील ताण दर्शवू शकते; डॉक्टरांचा सल्ला घ्या.'
    },
    'bilirubin_total': {
        'aliases': ['bilirubin total', 'total bilirubin', 's. bilirubin', 'serum bilirubin', 'bilirubin (total)'],
        'display_name': 'Bilirubin Total',
        'unit': 'mg/dL',
        'low_ref': 0.2,
        'high_ref': 1.2,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Yellow pigment produced during the normal breakdown of aging red blood cells.',
        'meaning_hi': 'रक्त कोशिकाओं के टूटने से बनने वाला पीला रंगद्रव्य; बढ़ने पर पीलिया (जॉन्डिस) होता है।',
        'meaning_mr': 'रक्तपेशी नष्ट झाल्यावर तयार होणारे पिवळे रंगद्रव्य; जास्त वाढल्यास कावीळ (जॉन्डिस) होते.',
        'low_advice_en': 'Normal physiological clearance.',
        'low_advice_hi': 'सामान्य स्वस्थ स्थिति।',
        'low_advice_mr': 'सामान्य निरोगी स्थिती.',
        'high_advice_en': 'High bilirubin (>1.2 mg/dL) causes jaundice with yellow eyes, dark urine, and pale stools. Prompt clinical evaluation needed.',
        'high_advice_hi': 'अधिक स्तर से आंखें पीली पड़ सकती हैं (पीलिया); तुरंत डॉक्टर से मिलकर जांच कराएं।',
        'high_advice_mr': 'वाढलेले प्रमाण डोळे पिवळे होणे व कावीळ दर्शवते; त्वरित तज्ज्ञ डॉक्टरांकडून तपासणी करून घ्या.'
    },
    'bilirubin_direct': {
        'aliases': ['bilirubin direct', 'direct bilirubin', 'conjugated bilirubin'],
        'display_name': 'Bilirubin Direct',
        'unit': 'mg/dL',
        'low_ref': 0.0,
        'high_ref': 0.3,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Conjugated bilirubin processed by hepatic hepatocytes, ready for bile secretion.',
        'meaning_hi': 'लिवर द्वारा संसाधित बिलीरुबिन जो पित्त में जाने के लिए तैयार होता है।',
        'meaning_mr': 'यकृताने प्रक्रिया केलेले बिलीरुबिन.',
        'low_advice_en': 'Normal baseline value.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य सुरक्षित स्थिती.',
        'high_advice_en': 'High direct bilirubin indicates biliary duct obstruction (gallstones) or acute hepatitis.',
        'high_advice_hi': 'पित्त नली में रुकावट या हेपेटाइटिस का संकेत है; डॉक्टर से मिलें।',
        'high_advice_mr': 'पित्ताशयातील खडे किंवा कावीळ दर्शवते; त्वरित तपासणी करा.'
    },
    'total_protein': {
        'aliases': ['total protein', 'serum total protein', 'protein total'],
        'display_name': 'Total Protein',
        'unit': 'g/dL',
        'low_ref': 6.0,
        'high_ref': 8.3,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Measures albumin and globulin proteins synthesized mainly by the liver.',
        'meaning_hi': 'खून में कुल प्रोटीन की मात्रा, जो पोषण और लिवर की कार्यप्रणाली को दर्शाती है।',
        'meaning_mr': 'रक्तातील एकूण प्रथिनांचे प्रमाण, जे यकृताचे आरोग्य दर्शवते.',
        'low_advice_en': 'Low protein suggests liver failure, nephrotic protein loss, or severe malnutrition.',
        'low_advice_hi': 'कम प्रोटीन पोषण की कमी या लिवर-किडनी की कमजोरी दिखाता है।',
        'low_advice_mr': 'कमी प्रमाण कुपोषण किंवा यकृताचे विकार दर्शवते.',
        'high_advice_en': 'High protein may reflect dehydration or chronic inflammatory states.',
        'high_advice_hi': 'शरीर में पानी की कमी या पुरानी सूजन का संकेत हो सकता है।',
        'high_advice_mr': 'पाणी कमी पडल्यास किंवा जुनाट सूज असल्यास वाढू शकते.'
    },
    'albumin': {
        'aliases': ['albumin', 'serum albumin', 's. albumin'],
        'display_name': 'Serum Albumin',
        'unit': 'g/dL',
        'low_ref': 3.5,
        'high_ref': 5.5,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Major blood protein that maintains oncotic vascular pressure and transports hormones and nutrients.',
        'meaning_hi': 'खून का मुख्य प्रोटीन जो नसों में तरल पदार्थ का संतुलन बनाए रखता है।',
        'meaning_mr': 'रक्तातील मुख्य प्रथिन जे शरीरातील पाण्याचा समतोल राखते.',
        'low_advice_en': 'Hypoalbuminemia leads to leg/ankle swelling (edema) and ascites; consult a hepatologist.',
        'low_advice_hi': 'कम एल्ब्यूमिन से पैरों में सूजन (एडिमा) आ सकती है; डॉक्टर को दिखाएं।',
        'low_advice_mr': 'कमी प्रमाणामुळे पायावर सूज येते; डॉक्टरांचा सल्ला घ्या.'
    },

    # -------------------------------------------------------------
    # 6. Skeletal System & Bone Health (Bones & Joints)
    # -------------------------------------------------------------
    'calcium': {
        'aliases': ['calcium', 'serum calcium', 's. calcium', 'total calcium', 's.calcium', 'ca', 'serumcalcium', 'totalcalcium'],
        'display_name': 'Serum Calcium',
        'unit': 'mg/dL',
        'low_ref': 8.5,
        'high_ref': 10.5,
        'category': 'bones',
        'associated_organ': 'bones',
        'meaning_en': 'Most abundant mineral in human body; 99% resides in the skeletal matrix providing structural rigidity to bones and teeth.',
        'meaning_hi': 'मानव शरीर का सबसे मुख्य खनिज; 99% हड्डियों और दांतों में जमा होकर उन्हें ठोस मजबूती प्रदान करता है।',
        'meaning_mr': 'शरीरातील अत्यंत महत्त्वाचे खनिज; ९९% हाडे व दातांमध्ये साठवून त्यांना मजबूत बनवते.',
        'low_advice_en': 'Hypocalcemia (<8.5 mg/dL) causes muscle cramps, bone aches, and heightened risk of osteoporosis/fractures. Take dairy products, sesame seeds, and calcium + D3 supplements.',
        'low_advice_hi': 'कम कैल्शियम से हड्डियों में कमजोरी, जोड़ों में दर्द और फ्रैक्चर का खतरा रहता है; दूध, दही, पनीर व सप्लीमेंट लें।',
        'low_advice_mr': 'कमी कॅल्शियममुळे हाडे ठिसूळ होतात, सांधेदुखी व हाडे मोडण्याचा (फ्रॅक्चर) धोका वाढतो; आहारात दूध, नाचणी, खसखस व कॅल्शियम गोळ्या घ्या.',
        'high_advice_en': 'Hypercalcemia (>10.5 mg/dL) can lead to kidney stones, bone pain, and abdominal distress. Consult an endocrinologist.',
        'high_advice_hi': 'अधिक कैल्शियम से पथरी व हड्डियों में दर्द हो सकता है; डॉक्टर से परामर्श लें।',
        'high_advice_mr': 'जास्त कॅल्शियममुळे मुतखडा (किडनी स्टोन) होण्याचा धोका असतो; डॉक्टरांचा सल्ला घ्या.'
    },
    'alkaline_phosphatase': {
        'aliases': ['alkaline phosphatase', 'alp', 'alk phos', 'serum alp', 'alkalinephosphatase', 'serumalp'],
        'display_name': 'Alkaline Phosphatase (ALP - Bone & Liver)',
        'unit': 'U/L',
        'low_ref': 44.0,
        'high_ref': 147.0,
        'category': 'bones',
        'associated_organ': 'bones',
        'meaning_en': 'Enzyme concentrated in osteoblasts (bone-forming cells) and hepatic bile ducts; primary biomarker for bone turnover and skeletal healing.',
        'meaning_hi': 'हड्डियों के निर्माण वाली कोशिकाओं (ऑस्टियोब्लास्ट) और लिवर में पाया जाने वाला एंजाइम; हड्डियों के स्वास्थ्य का मुख्य सूचक।',
        'meaning_mr': 'हाडांच्या पुनर्निर्मिती पेशींमध्ये व यकृतात असणारे महत्त्वाचे एन्झाईम; हाडांचे विकार व वाढ तपासण्यासाठी महत्त्वाचे.',
        'low_advice_en': 'Low ALP is rare and may link to zinc, magnesium deficiency, or hypothyroidism.',
        'low_advice_hi': 'कम स्तर जिंक या मैग्नीशियम की कमी से हो सकता है।',
        'low_advice_mr': 'कमी प्रमाण शरीरात झिंक किंवा खनिजांची कमतरता दर्शवू शकते.',
        'high_advice_en': 'Elevated ALP signals accelerated bone remodeling, healing fractures, Paget disease, rickets, or bile duct blockage. Orthopedic evaluation recommended.',
        'high_advice_hi': 'बढ़ा स्तर हड्डियों की कमजोरी, फ्रैक्चर हीलिंग या पित्त नली की समस्या का संकेत है; हड्डी रोग विशेषज्ञ (ऑर्थोपेडिक) को दिखाएं।',
        'high_advice_mr': 'वाढलेले प्रमाण हाडांची झीज, ऑस्टिओपोरोसिस किंवा फ्रॅक्चर हीलिंग दर्शवते; त्वरित अस्थिरोग तज्ज्ञांना (ऑर्थोपेडिक) भेटा.'
    },
    'vitamin_d': {
        'aliases': ['vitamin d', 'vit d', '25-hydroxy vitamin d', '25 oh vitamin d', 'vitamin d3', '25-oh vit d', 'vit d3', 'vitamind', 'vitamind3', '25-oh-vit-d'],
        'display_name': 'Vitamin D3 (25-OH) - Bone Mineralizer',
        'unit': 'ng/mL',
        'low_ref': 30.0,
        'high_ref': 100.0,
        'category': 'bones',
        'associated_organ': 'bones',
        'meaning_en': 'Essential pro-hormone required for intestinal calcium absorption and bone mineralization; deficiency leads to osteomalacia and osteoporosis.',
        'meaning_hi': 'धूप से मिलने वाला विटामिन जो हड्डियों में कैल्शियम सोखकर उन्हें मजबूत बनाता है; कमी से हड्डियां कमजोर हो जाती हैं।',
        'meaning_mr': 'हाडांमध्ये कॅल्शियम शोषून घेऊन हाडे मजबूत बनवणारे अत्यावश्यक जीवनसत्त्व; कमतरतेमुळे हाडे ठिसूळ होतात.',
        'low_advice_en': 'Deficiency (<20 ng/mL) leads to severe bone demineralization, joint stiffness, and spontaneous fracture risk. Safe sun exposure and weekly 60,000 IU D3 supplementation recommended.',
        'low_advice_hi': 'कम विटामिन डी से हड्डियों व जोड़ों में तेज दर्द, कमजोरी होती है; सुबह की धूप लें व साप्ताहिक 60,000 IU सप्लीमेंट लें।',
        'low_advice_mr': 'कमतरतेमुळे हाडे दुखणे, सांधे आखडणे व हाडे मोडण्याची भीती असते; सकाळचे कोवळे ऊन घ्या व डॉक्टरांच्या सल्ल्याने डी३ गोळ्या घ्या.',
        'high_advice_en': 'Values > 100 ng/mL risk hypercalcemia; reduce high-dose supplements.',
        'high_advice_hi': 'अधिक स्तर से बचें; अत्यधिक सप्लीमेंट न लें।',
        'high_advice_mr': 'खूप जास्त प्रमाण असल्यास अतिरिक्त औषधांचा डोस डॉक्टरांकडून कमी करून घ्या.'
    },
    'phosphorus': {
        'aliases': ['phosphorus', 'serum phosphorus', 'inorganic phosphorus', 'phosphate'],
        'display_name': 'Serum Phosphorus (Bone Mineral)',
        'unit': 'mg/dL',
        'low_ref': 2.5,
        'high_ref': 4.5,
        'category': 'bones',
        'associated_organ': 'bones',
        'meaning_en': 'Works intimately with calcium to build the hydroxyapatite crystalline matrix of healthy skeleton.',
        'meaning_hi': 'कैल्शियम के साथ मिलकर हड्डियों के ढांचे का निर्माण करने वाला अनिवार्य खनिज।',
        'meaning_mr': 'कॅल्शियम सोबत मिळून मानवी हाडांची रचना घडवणारे महत्त्वाचे खनिज.',
        'low_advice_en': 'Low phosphorus weakens skeletal structural strength.',
        'low_advice_hi': 'कम स्तर से हड्डियां कमजोर हो सकती हैं।',
        'low_advice_mr': 'कमी प्रमाण हाडांची मजबुती कमी करते.',
        'high_advice_en': 'High phosphorus typically indicates chronic kidney dysfunction or hypoparathyroidism.',
        'high_advice_hi': 'अधिक स्तर किडनी की समस्या की ओर संकेत करता है।',
        'high_advice_mr': 'जास्त प्रमाण मूत्रपिंडाच्या विकाराशी संबंधित असू शकते.'
    },

    # -------------------------------------------------------------
    # 7. Thyroid & Neurological Panel
    # -------------------------------------------------------------
    'tsh': {
        'aliases': ['tsh', 'thyroid stimulating hormone', 'serum tsh', 's. tsh', 's.tsh'],
        'display_name': 'TSH (Thyroid Stimulating Hormone)',
        'unit': 'uIU/mL',
        'low_ref': 0.45,
        'high_ref': 4.5,
        'category': 'thyroid',
        'associated_organ': 'brain',
        'meaning_en': 'Pituitary hormone directing the thyroid gland how much thyroxine metabolic hormone to release.',
        'meaning_hi': 'मस्तिष्क की ग्रंथि द्वारा छोड़ा जाने वाला हार्मोन जो थायरॉयड ग्रंथि को नियंत्रित करता है।',
        'meaning_mr': 'मेंदूतील ग्रंथीद्वारे सोडले जाणारे संप्रेरक जे थायरॉईड ग्रंथीच्या चयापचय कार्याचे नियंत्रण करते.',
        'low_advice_en': 'Low TSH indicates Hyperthyroidism (overactive thyroid), causing rapid pulse, anxiety, and weight loss.',
        'low_advice_hi': 'कम टीएसएच हाइपरथायरॉयडिज्म (वजन घटना, धड़कन तेज होना) का संकेत है।',
        'low_advice_mr': 'कमी टीएसएच म्हणजे थायरॉईड ग्रंथी अतिसक्रिय असणे (वजन झपाट्याने घटणे, छातीत धडधडणे).',
        'high_advice_en': 'High TSH indicates Hypothyroidism (underactive thyroid), causing fatigue, sluggish metabolism, cold sensitivity, and weight gain.',
        'high_advice_hi': 'बढ़ा टीएसएच हाइपोथायरॉयडिज्म (थकान, वजन बढ़ना, सुस्ती) दर्शाता है; थायरोक्सिन जांच कराएं।',
        'high_advice_mr': 'वाढलेले टीएसएच म्हणजे थायरॉईड ग्रंथीचे कार्य मंदावणे (थकवा, वजन वाढणे, सुस्ती); गोळ्या सुरू करणे गरजेचे.'
    },
    't3': {
        'aliases': ['t3', 'total t3', 'free t3', 'ft3', 'triiodothyronine'],
        'display_name': 'Triiodothyronine (T3 / Free T3)',
        'unit': 'ng/dL',
        'low_ref': 80.0,
        'high_ref': 200.0,
        'category': 'thyroid',
        'associated_organ': 'brain',
        'meaning_en': 'Active thyroid hormone regulating body temperature, heart rate, and cellular metabolism.',
        'meaning_hi': 'सक्रिय थायरॉयड हार्मोन जो शरीर की ऊर्जा, हृदय गति और चयापचय को नियंत्रित करता है।',
        'meaning_mr': 'शरीराची ऊर्जा, हृदयाची गती व चयापचय नियंत्रित करणारे सक्रिय थायरॉईड संप्रेरक.',
        'low_advice_en': 'Low T3 indicates sluggish thyroid function (hypothyroidism) or non-thyroidal illness.',
        'low_advice_hi': 'कम T3 स्तर मंद थायरॉयड या कमजोरी का संकेत हो सकता है।',
        'low_advice_mr': 'कमी T3 प्रमाण मंद थायरॉईड कार्य दर्शवू शकते; डॉक्टरांचा सल्ला घ्या.',
        'high_advice_en': 'Elevated T3 indicates hyperthyroidism; monitor pulse rate and consult an endocrinologist.',
        'high_advice_hi': 'बढ़ा T3 स्तर हाइपरथायरॉयडिज्म दर्शाता है; डॉक्टर से परामर्श लें।',
        'high_advice_mr': 'वाढलेले T3 प्रमाण अतिसक्रिय थायरॉईड (Hyperthyroidism) दर्शवते.'
    },
    't4': {
        'aliases': ['t4', 'total t4', 'free t4', 'ft4', 'thyroxine'],
        'display_name': 'Thyroxine (T4 / Free T4)',
        'unit': 'mcg/dL',
        'low_ref': 4.5,
        'high_ref': 12.0,
        'category': 'thyroid',
        'associated_organ': 'brain',
        'meaning_en': 'Primary circulating hormone secreted by the thyroid gland.',
        'meaning_hi': 'थायरॉयड ग्रंथि द्वारा स्रावित मुख्य हार्मोन।',
        'meaning_mr': 'थायरॉईड ग्रंथीतून स्रवणारे प्रमुख चयापचय संप्रेरक.',
        'low_advice_en': 'Low T4 indicates hypothyroidism; requires thyroid hormone evaluation.',
        'low_advice_hi': 'कम T4 हाइपोथायरॉयडिज्म का संकेत है; डॉक्टर से सलाह लें।',
        'low_advice_mr': 'कमी T4 म्हणजे हायपोथायरॉईडीझम; डॉक्टरी तपासणी गरजेची.',
        'high_advice_en': 'High T4 suggests hyperthyroidism or excess thyroid dose.',
        'high_advice_hi': 'बढ़ा T4 हाइपरथायरॉयडिज्म या दवा की अधिक खुराक दिखाता है।',
        'high_advice_mr': 'वाढलेले T4 अतिसक्रिय थायरॉईड दर्शवते.'
    },
    'sodium': {
        'aliases': ['sodium', 'serum sodium', 's. sodium', 's.sodium', 'na+', 'serum na'],
        'display_name': 'Serum Sodium (Na+)',
        'unit': 'mmol/L',
        'low_ref': 135.0,
        'high_ref': 145.0,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Vital electrolyte maintaining fluid balance, blood pressure, and nerve-muscle signaling.',
        'meaning_hi': 'प्रमुख इलेक्ट्रोलाइट जो शरीर में पानी, रक्तचाप और नसों के संकेतों को संतुलित रखता है।',
        'meaning_mr': 'शरीरातील पाणी, रक्तदाब आणि मज्जातंतूंचे कार्य संतुलित ठेवणारे महत्त्वाचे क्षार.',
        'low_advice_en': 'Hyponatremia (<135) can cause dizziness, confusion, weakness, or seizures if severe.',
        'low_advice_hi': 'कम सोडियम से चक्कर, कमजोरी या भ्रम हो सकता है; तुरंत डॉक्टर को दिखाएं।',
        'low_advice_mr': 'कमी सोडियममुळे चक्कर, थकवा किंवा गोंधळ होऊ शकतो; त्वरित डॉक्टरी सल्ला घ्या.',
        'high_advice_en': 'Hypernatremia (>145) typically indicates dehydration and fluid deficit.',
        'high_advice_hi': 'अधिक सोडियम पानी की कमी (डिहाइड्रेशन) दर्शाता है; पर्याप्त तरल पदार्थ लें।',
        'high_advice_mr': 'वाढलेले सोडियम शरीरातील पाण्याची कमतरता दर्शवते.'
    },
    'potassium': {
        'aliases': ['potassium', 'serum potassium', 's. potassium', 's.potassium', 'k+', 'serum k'],
        'display_name': 'Serum Potassium (K+)',
        'unit': 'mmol/L',
        'low_ref': 3.5,
        'high_ref': 5.1,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Critical electrolyte governing heart rhythm regularity and muscular contraction.',
        'meaning_hi': 'दिल की धड़कन की लय और मांसपेशियों के संकुचन को नियंत्रित करने वाला मुख्य खनिज।',
        'meaning_mr': 'हृदयाचे ठोके व स्नायूंचे आकुंचन सुरळीत ठेवणारे महत्त्वाचे क्षार.',
        'low_advice_en': 'Hypokalemia (<3.5) causes muscle cramps, fatigue, and palpitations.',
        'low_advice_hi': 'कम पोटैशियम से मांसपेशियों में ऐंठन और कमजोरी हो सकती है।',
        'low_advice_mr': 'कमी पोटॅशियममुळे स्नायूंमध्ये गोळे येणे व अशक्तपणा जाणवतो.',
        'high_advice_en': 'Hyperkalemia (>5.1) risks dangerous cardiac arrhythmias; urgent kidney and ECG evaluation needed.',
        'high_advice_hi': 'बढ़ा पोटैशियम दिल की धड़कन पर असर डाल सकता है; तुरंत किडनी व ईसीजी जांच कराएं।',
        'high_advice_mr': 'वाढलेले पोटॅशियम हृदयाच्या ठोक्यांसाठी धोकादायक ठरू शकते; त्वरित तपासणी करा.'
    },
    'chloride': {
        'aliases': ['chloride', 'serum chloride', 's. chloride', 'cl-'],
        'display_name': 'Serum Chloride (Cl-)',
        'unit': 'mmol/L',
        'low_ref': 96.0,
        'high_ref': 107.0,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Electrolyte working with sodium to maintain acid-base and hydration equilibrium.',
        'meaning_hi': 'सोडियम के साथ मिलकर शरीर के एसिड-बेस संतुलन को बनाए रखने वाला इलेक्ट्रोलाइट।',
        'meaning_mr': 'शरीरातील आम्ल-अल्क संतुलन आणि पाण्याची पातळी राखणारे क्षार.',
        'low_advice_en': 'Low chloride may appear after prolonged vomiting or diuretic use.',
        'low_advice_hi': 'कम स्तर उल्टी या कुछ दवाओं के कारण हो सकता है।',
        'low_advice_mr': 'कमी प्रमाण उलट्या किंवा औषधांच्या परिणामामुळे होऊ शकते.',
        'high_advice_en': 'Elevated chloride may reflect dehydration or renal tubular acidosis.',
        'high_advice_hi': 'अधिक स्तर पानी की कमी या किडनी दबाव से जुड़ सकता है।',
        'high_advice_mr': 'वाढलेले प्रमाण पाण्याची कमतरता किंवा किडनीवरील ताण दर्शवू शकते.'
    },
    'egfr': {
        'aliases': ['egfr', 'estimated gfr', 'gfr', 'glomerular filtration rate'],
        'display_name': 'Estimated GFR (eGFR)',
        'unit': 'mL/min/1.73m2',
        'low_ref': 60.0,
        'high_ref': 140.0,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Direct estimate of how efficiently kidney nephrons filter metabolic toxins.',
        'meaning_hi': 'यह मापता है कि आपकी किडनी प्रति मिनट कितना रक्त साफ (फिल्टर) कर रही है।',
        'meaning_mr': 'मूत्रपिंड (किडनी) प्रति मिनिट किती कार्यक्षमतेने रक्त शुद्ध करतात याचा अचूक मापदंड.',
        'low_advice_en': 'Reduced eGFR (<60) suggests impaired renal filtration; consult a nephrologist and review medications.',
        'low_advice_hi': 'कम eGFR (<60) किडनी की कार्यक्षमता में कमी दर्शाता है; नेफ्रोलॉजिस्ट से मिलें।',
        'low_advice_mr': 'कमी eGFR (<६०) किडनीची कार्यक्षमता कमी झाल्याचे दर्शवते; नेफ्रोलॉजिस्टचा सल्ला घ्या.',
        'high_advice_en': 'Healthy kidney filtration rate.',
        'high_advice_hi': 'सामान्य और स्वस्थ किडनी फिल्ट्रेशन।',
        'high_advice_mr': 'किडनीची कार्यक्षमता उत्तम आहे.'
    },
    'neutrophils': {
        'aliases': ['neutrophils', 'neutrophil', 'polymorphs', 'segmented neutrophils'],
        'display_name': 'Neutrophils (%)',
        'unit': '%',
        'low_ref': 40.0,
        'high_ref': 75.0,
        'category': 'cbc',
        'associated_organ': 'lungs',
        'meaning_en': 'Primary front-line white blood cells that fight bacterial infections.',
        'meaning_hi': 'श्वेत रक्त कोशिकाओं का प्रकार जो जीवाणु (बैक्टीरियल) संक्रमण से लड़ता है।',
        'meaning_mr': 'जिवाणूंच्या (बॅक्टेरिया) संसर्गाशी लढणाऱ्या मुख्य पांढऱ्या रक्तपेशी.',
        'low_advice_en': 'Low neutrophils (neutropenia) may appear in viral infections.',
        'low_advice_hi': 'कम न्यूट्रोफिल्स वायरल बुखार में देखे जा सकते हैं।',
        'low_advice_mr': 'कमी प्रमाण व्हायरल संसर्गात दिसू शकते.',
        'high_advice_en': 'Elevated neutrophils commonly indicate acute bacterial infection or inflammation.',
        'high_advice_hi': 'बढ़े न्यूट्रोफिल्स सक्रिय बैक्टीरियल संक्रमण या सूजन का संकेत हैं।',
        'high_advice_mr': 'वाढलेले न्यूट्रोफिल्स जिवाणू संसर्ग किंवा शरीरातील सूज दर्शवतात.'
    },
    'lymphocytes': {
        'aliases': ['lymphocytes', 'lymphocyte'],
        'display_name': 'Lymphocytes (%)',
        'unit': '%',
        'low_ref': 20.0,
        'high_ref': 45.0,
        'category': 'cbc',
        'associated_organ': 'lungs',
        'meaning_en': 'Adaptive immune white cells targeting viral infections and producing antibodies.',
        'meaning_hi': 'वायरल संक्रमण से लड़ने और एंटीबॉडी बनाने वाली प्रतिरक्षा कोशिकाएं।',
        'meaning_mr': 'विषाणूजन्य संसर्गाशी लढणाऱ्या व अँटीबॉडीज तयार करणाऱ्या पांढऱ्या पेशी.',
        'low_advice_en': 'Low lymphocytes can occur during acute stress or bacterial infections.',
        'low_advice_hi': 'कम लिम्फोसाइट्स तनाव या संक्रमण से हो सकते हैं।',
        'low_advice_mr': 'कमी प्रमाण ताण किंवा तीव्र संसर्गात दिसू शकते.',
        'high_advice_en': 'Elevated lymphocytes typically indicate a viral illness or immune activation.',
        'high_advice_hi': 'बढ़े लिम्फोसाइट्स आमतौर पर वायरल संक्रमण दर्शाते हैं।',
        'high_advice_mr': 'वाढलेले लिम्फोसाइट्स व्हायरल संसर्ग दर्शवतात.'
    },
    'eosinophils': {
        'aliases': ['eosinophils', 'eosinophil'],
        'display_name': 'Eosinophils (%)',
        'unit': '%',
        'low_ref': 0.0,
        'high_ref': 6.0,
        'category': 'cbc',
        'associated_organ': 'lungs',
        'meaning_en': 'Immune cells associated with allergic reactions, asthma, and parasitic defense.',
        'meaning_hi': 'एलर्जी, अस्थमा और परजीवी संक्रमण में सक्रिय होने वाली रक्त कोशिकाएं।',
        'meaning_mr': 'ॲलर्जी, दमा किंवा कृमी संसर्गाशी संबंधित पांढऱ्या पेशी.',
        'low_advice_en': 'Normal baseline count.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य स्थिती.',
        'high_advice_en': 'Eosinophilia (>6%) commonly reflects allergy, airway hypersensitivity, or parasitic exposure.',
        'high_advice_hi': 'बढ़ा इओसिनोफिल एलर्जी या श्वसन संवेदनशीलता का संकेत है।',
        'high_advice_mr': 'वाढलेले इओसिनोफिल्स ॲलर्जी किंवा श्वसन त्रासाचे लक्षण असू शकते.'
    },
    'rdw': {
        'aliases': ['rdw', 'rdw-cv', 'rdw cv', 'red cell distribution width'],
        'display_name': 'RDW-CV (Red Cell Width)',
        'unit': '%',
        'low_ref': 11.5,
        'high_ref': 14.5,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'Measures variation in red blood cell size; early marker of nutritional anemia.',
        'meaning_hi': 'लाल रक्त कोशिकाओं के आकार में भिन्नता को मापता है; आयरन की कमी का शुरुआती संकेत।',
        'meaning_mr': 'लाल रक्तपेशींच्या आकारातील फरक मोजतो; रक्तक्षयाचा सुरुवातीचा निर्देशांक.',
        'low_advice_en': 'Uniform red cell size within healthy limits.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य स्थिती.',
        'high_advice_en': 'Elevated RDW suggests iron, B12, or folate deficiency anemia.',
        'high_advice_hi': 'बढ़ा RDW आयरन या विटामिन B12 की कमी से एनीमिया दर्शा सकता है।',
        'high_advice_mr': 'वाढलेले RDW लोह किंवा व्हिटॅमिन B12 च्या कमतरतेचे लक्षण असू शकते.'
    },
    'mchc': {
        'aliases': ['mchc', 'mean corpuscular hemoglobin concentration'],
        'display_name': 'MCHC',
        'unit': 'g/dL',
        'low_ref': 31.5,
        'high_ref': 36.0,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'Average hemoglobin concentration inside each red blood cell.',
        'meaning_hi': 'प्रत्येक लाल रक्त कोशिका के अंदर हीमोग्लोबिन की सांद्रता।',
        'meaning_mr': 'प्रत्येक लाल रक्तपेशीतील हिमोग्लोबिनची सरासरी घनता.',
        'low_advice_en': 'Low MCHC (hypochromia) often points to iron-deficiency anemia.',
        'low_advice_hi': 'कम MCHC आयरन की कमी वाले एनीमिया का संकेत हो सकता है।',
        'low_advice_mr': 'कमी MCHC लोहाच्या कमतरतेमुळे होणारा रक्तक्षय दर्शवतो.',
        'high_advice_en': 'High MCHC requires hematology correlation.',
        'high_advice_hi': 'अधिक MCHC पर डॉक्टर से परामर्श लें।',
        'high_advice_mr': 'जास्त प्रमाण असल्यास डॉक्टरांचा सल्ला घ्या.'
    },
    'ggt': {
        'aliases': ['ggt', 'ggtp', 'gamma gt', 'gamma glutamyl transferase'],
        'display_name': 'GGT (Gamma-Glutamyl Transferase)',
        'unit': 'U/L',
        'low_ref': 5.0,
        'high_ref': 55.0,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Sensitive liver & bile-duct enzyme reflecting hepatic metabolic stress.',
        'meaning_hi': 'लिवर और पित्त नली के दबाव या फैटी लिवर का संवेदनशील सूचक।',
        'meaning_mr': 'यकृत व पित्ताशयावरील ताण दाखवणारे संवेदनशील एन्झाईम.',
        'low_advice_en': 'Normal baseline biliary enzyme.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य स्थिती.',
        'high_advice_en': 'Elevated GGT points to biliary congestion, fatty liver, or medication/alcohol strain.',
        'high_advice_hi': 'बढ़ा GGT फैटी लिवर या पित्त नली की सूजन दिखाता है।',
        'high_advice_mr': 'वाढलेले GGT फॅटी लिव्हर किंवा पित्ताशयाचा ताण दर्शवते.'
    },
    'amylase': {
        'aliases': ['amylase', 'serum amylase', 's. amylase'],
        'display_name': 'Serum Amylase',
        'unit': 'U/L',
        'low_ref': 25.0,
        'high_ref': 115.0,
        'category': 'diabetes',
        'associated_organ': 'pancreas',
        'meaning_en': 'Digestive enzyme secreted primarily by the pancreas.',
        'meaning_hi': 'अग्न्याशय (पैंक्रियाज) द्वारा स्रावित पाचन एंजाइम।',
        'meaning_mr': 'स्वादुपिंडातून (पॅन्क्रियाज) स्रवणारे पाचक एन्झाईम.',
        'low_advice_en': 'Low values are rarely significant.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य स्थिती.',
        'high_advice_en': 'Markedly elevated amylase signals possible pancreatic inflammation (pancreatitis); seek gastroenterology review.',
        'high_advice_hi': 'बढ़ा एमाइलेज पैंक्रियाटाइटिस (अग्न्याशय की सूजन) का संकेत हो सकता है; तुरंत डॉक्टर को दिखाएं।',
        'high_advice_mr': 'वाढलेले अमायलेस स्वादुपिंडाची सूज (Pancreatitis) दर्शवू शकते; त्वरित तपासणी करा.'
    },
    'lipase': {
        'aliases': ['lipase', 'serum lipase', 's. lipase'],
        'display_name': 'Serum Lipase',
        'unit': 'U/L',
        'low_ref': 10.0,
        'high_ref': 60.0,
        'category': 'diabetes',
        'associated_organ': 'pancreas',
        'meaning_en': 'Highly specific pancreatic enzyme responsible for fat digestion.',
        'meaning_hi': 'वसा पचाने वाला विशिष्ट अग्न्याशय (पैंक्रियाज) एंजाइम।',
        'meaning_mr': 'चरबी पचवणारे स्वादुपिंडाचे विशेष एन्झाईम.',
        'low_advice_en': 'Normal pancreatic enzyme range.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य स्थिती.',
        'high_advice_en': 'Elevated lipase (>3x upper limit) strongly suggests acute pancreatitis; urgent evaluation advised.',
        'high_advice_hi': 'बढ़ा लाइपेज पैंक्रियाज की सूजन दर्शाता है; तत्काल चिकित्सा परामर्श लें।',
        'high_advice_mr': 'वाढलेले लायपेस स्वादुपिंडाच्या आजाराचे मुख्य लक्षण आहे; तातडीने डॉक्टरांना भेटा.'
    },
    'ferritin': {
        'aliases': ['ferritin', 'serum ferritin', 's. ferritin'],
        'display_name': 'Serum Ferritin (Iron Stores)',
        'unit': 'ng/mL',
        'low_ref': 15.0,
        'high_ref': 250.0,
        'category': 'cbc',
        'associated_organ': 'heart',
        'meaning_en': 'Reflects total stored body iron reserves.',
        'meaning_hi': 'शरीर में संचित आयरन (लौह तत्व) का मुख्य भंडार।',
        'meaning_mr': 'शरीरातील साठवलेल्या लोहाचे (Iron Stores) अचूक प्रमाण.',
        'low_advice_en': 'Low ferritin confirms depleted iron stores before full anemia develops.',
        'low_advice_hi': 'कम फेरिटिन शरीर में आयरन की कमी को दर्शाता है; आयरन युक्त आहार लें।',
        'low_advice_mr': 'कमी फेरिटिन शरीरातील लोहाची कमतरता दर्शवतो.',
        'high_advice_en': 'Elevated ferritin may reflect acute inflammation or iron overload.',
        'high_advice_hi': 'अधिक फेरिटिन सूजन या अतिरिक्त आयरन का संकेत हो सकता है।',
        'high_advice_mr': 'वाढलेले फेरिटिन सूज किंवा अतिरिक्त लोह दर्शवू शकते.'
    },
    'd_dimer': {
        'aliases': ['d-dimer', 'd dimer', 'ddimer'],
        'display_name': 'D-Dimer',
        'unit': 'mcg/mL',
        'low_ref': 0.0,
        'high_ref': 0.5,
        'category': 'heart',
        'associated_organ': 'heart',
        'meaning_en': 'Clot breakdown marker elevated during venous thrombosis, pulmonary embolism, or severe inflammation.',
        'meaning_hi': 'खून के थक्के टूटने का सूचक; बढ़ने पर थक्के या सूजन की जांच आवश्यक है।',
        'meaning_mr': 'रक्ताच्या गुठळ्या विरघळण्याचा निर्देशांक; वाढल्यास त्वरित डॉक्टरी तपासणी आवश्यक.',
        'low_advice_en': 'Normal negative clot rule-out range.',
        'low_advice_hi': 'सामान्य सुरक्षित स्थिति।',
        'low_advice_mr': 'सामान्य सुरक्षित स्थिती.',
        'high_advice_en': 'Elevated D-Dimer requires urgent medical correlation to exclude thrombosis or embolism.',
        'high_advice_hi': 'बढ़ा डी-डाइमर रक्त के थक्के के जोखिम को जांचने हेतु डॉक्टर सलाह मांगता है।',
        'high_advice_mr': 'वाढलेले D-Dimer रक्ताची गुठळी तपासण्यासाठी तातडीची डॉक्टरी तपासणी सूचित करते.'
    },
    'inr': {
        'aliases': ['inr', 'pt inr', 'pt/inr', 'prothrombin inr'],
        'display_name': 'Prothrombin Time INR',
        'unit': 'ratio',
        'low_ref': 0.8,
        'high_ref': 1.2,
        'category': 'liver',
        'associated_organ': 'liver',
        'meaning_en': 'Standardized measure of blood clotting speed synthesized by the liver.',
        'meaning_hi': 'खून जमने की गति का मापक, जो लिवर की कार्यप्रणाली व दवाओं से जुड़ा है।',
        'meaning_mr': 'रक्त गोठण्याच्या वेगाचा प्रमाणित मापदंड.',
        'low_advice_en': 'Normal baseline coagulation.',
        'low_advice_hi': 'सामान्य स्थिति।',
        'low_advice_mr': 'सामान्य स्थिती.',
        'high_advice_en': 'Prolonged INR increases bleeding tendency unless on prescribed anticoagulant therapy.',
        'high_advice_hi': 'अधिक INR से रक्तस्राव का जोखिम बढ़ता है; अपने डॉक्टर से सलाह लें।',
        'high_advice_mr': 'वाढलेले INR रक्तस्रावाची शक्यता वाढवते; डॉक्टरांचा सल्ला घ्या.'
    },
    'ckmb': {
        'aliases': ['ck-mb', 'ck mb', 'ckmb', 'creatine kinase mb'],
        'display_name': 'CK-MB (Cardiac Isoenzyme)',
        'unit': 'U/L',
        'low_ref': 0.0,
        'high_ref': 25.0,
        'category': 'heart',
        'associated_organ': 'heart',
        'meaning_en': 'Cardiac muscle enzyme released during acute heart muscle stress.',
        'meaning_hi': 'हृदय की मांसपेशियों पर तनाव आने पर रक्त में निकलने वाला एंजाइम।',
        'meaning_mr': 'हृदयाच्या स्नायूंवर ताण आल्यास रक्तात वाढणारे एन्झाईम.',
        'low_advice_en': 'Normal cardiac muscle range.',
        'low_advice_hi': 'सामान्य हृदय स्थिति।',
        'low_advice_mr': 'सामान्य स्थिती.',
        'high_advice_en': 'Elevated CK-MB suggests myocardial stress; immediate ECG and cardiology check advised.',
        'high_advice_hi': 'बढ़ा CK-MB हृदय पर तनाव दर्शाता है; तुरंत ECG व कार्डियोलॉजिस्ट से मिलें।',
        'high_advice_mr': 'वाढलेले CK-MB हृदयावरील ताण दर्शवते; त्वरित ECG व कार्डिओलॉजिस्टकडे जा.'
    },
    'vitamin_b12': {
        'aliases': ['vitamin b12', 'vit b12', 'cyanocobalamin', 'b12', 'serum b12', 'vit. b12', 'vitaminb12', 'serumb12'],
        'display_name': 'Vitamin B12 (Cobalamin)',
        'unit': 'pg/mL',
        'low_ref': 211.0,
        'high_ref': 911.0,
        'category': 'vitamins',
        'associated_organ': 'brain',
        'meaning_en': 'Crucial micronutrient needed for nerve myelin insulation, brain cognition, and red blood cell formation.',
        'meaning_hi': 'नसों के स्वास्थ्य, मस्तिष्क की कार्यक्षमता और खून बनने के लिए अत्यंत जरूरी विटामिन।',
        'meaning_mr': 'मज्जातंतूंचे आरोग्य, मेंदूची कार्यक्षमता आणि लाल रक्तपेशींच्या निर्मितीसाठी आवश्यक जीवनसत्त्व.',
        'low_advice_en': 'Deficiency causes nerve tingling, numbness in hands/feet, memory lapses, and fatigue. Common in pure vegetarians; supplementation restores levels.',
        'low_advice_hi': 'कमी से हाथ-पैरों में झनझनाहट, सुन्नपन और कमजोरी आती है; दूध, पनीर या सप्लीमेंट लें।',
        'low_advice_mr': 'कमतरतेमुळे हात-पायांना मुंग्या येणे, विसरभोळेपणा व थकवा येतो; दुग्धजन्य पदार्थ व बी१२ औषध घेणे गरजेचे.',
        'high_advice_en': 'Elevated levels are generally safe and cleared through renal filtration.',
        'high_advice_hi': 'अधिक स्तर आमतौर पर सुरक्षित होता है।',
        'high_advice_mr': 'जास्त प्रमाण सामान्यतः सुरक्षित मानले जाते.'
    },
    'monocytes': {
        'aliases': ['monocytes', 'monocyte', 'monocytes %', 'monocyte count'],
        'display_name': 'Monocytes (%)',
        'unit': '%',
        'low_ref': 2.0,
        'high_ref': 12.0,
        'category': 'cbc',
        'associated_organ': 'lungs',
        'meaning_en': 'Immune scavenger white blood cells active against chronic inflammation and viral recovery.',
        'meaning_hi': 'संक्रमण और सूजन से लड़ने वाली श्वेत रक्त कोशिकाएं।',
        'meaning_mr': 'संसर्ग व जुनाट सूज यांच्याशी लढणाऱ्या पांढऱ्या रक्तपेशी.',
        'low_advice_en': 'Low monocytes alone rarely require treatment.',
        'low_advice_hi': 'अकेले कम मान से सामान्यतः चिंता की बात नहीं होती।',
        'low_advice_mr': 'केवळ थोडे कमी प्रमाण सहसा चिंतेचे नसते.',
        'high_advice_en': 'Elevated monocytes can occur after viral recovery or persistent inflammation.',
        'high_advice_hi': 'बढ़ा स्तर संक्रमण या सूजन के बाद ठीक होने के चरण को दर्शाता है।',
        'high_advice_mr': 'वाढलेले मोनोसाइट्स संसर्ग किंवा सूज आल्याचे दर्शवू शकतात.'
    },
    'basophils': {
        'aliases': ['basophils', 'basophil', 'basophils %'],
        'display_name': 'Basophils (%)',
        'unit': '%',
        'low_ref': 0.0,
        'high_ref': 1.5,
        'category': 'cbc',
        'associated_organ': 'lungs',
        'meaning_en': 'White blood cells involved in allergic histamine responses and airway sensitivity.',
        'meaning_hi': 'एलर्जी प्रतिक्रिया में सक्रिय होने वाली श्वेत रक्त कोशिकाएं।',
        'meaning_mr': 'ॲलर्जीशी संबंधित पांढऱ्या रक्तपेशी.',
        'low_advice_en': 'Normal baseline immune level.',
        'low_advice_hi': 'सामान्य सुरक्षित स्थिति।',
        'low_advice_mr': 'सामान्य सुरक्षित स्थिती.',
        'high_advice_en': 'Mildly elevated basophils commonly associate with seasonal allergies.',
        'high_advice_hi': 'बढ़ा स्तर एलर्जी या साइनस की संवेदनशीलता से जुड़ा हो सकता है।',
        'high_advice_mr': 'वाढलेले बेसोफिल्स ॲलर्जी किंवा दमा दर्शवू शकतात.'
    },
    'tc_hdl_ratio': {
        'aliases': ['tc/hdl ratio', 'tc/hdlcratio', 'tc / hdl ratio', 'cholesterol/hdl ratio', 'total cholesterol/hdl', 'chol/hdl ratio'],
        'display_name': 'Total Cholesterol / HDL Ratio',
        'unit': 'Ratio',
        'low_ref': 0.0,
        'high_ref': 5.0,
        'category': 'lipids',
        'associated_organ': 'heart',
        'meaning_en': 'Cardiac risk ratio comparing total cholesterol against protective HDL cholesterol.',
        'meaning_hi': 'हृदय स्वास्थ्य सूचकांक जो कुल कोलेस्ट्रॉल और अच्छे HDL के अनुपात को दर्शाता है।',
        'meaning_mr': 'एकूण कोलेस्टेरॉल व चांगले HDL यांचे हृदय-संरक्षण गुणोत्तर.',
        'low_advice_en': 'Healthy cardiovascular lipid balance.',
        'low_advice_hi': 'हृदय के लिए स्वस्थ लिपिड संतुलन।',
        'low_advice_mr': 'हृदयासाठी उत्तम व सुरक्षित कोलेस्टेरॉल संतुलन.',
        'high_advice_en': 'Ratio above 5.0 indicates elevated cardiovascular atherogenic risk; improve HDL via aerobic exercise and fiber.',
        'high_advice_hi': '5.0 से अधिक अनुपात हृदय जोखिम बढ़ाता है; नियमित व्यायाम व कम वसा वाला आहार लें।',
        'high_advice_mr': '५.० पेक्षा जास्त गुणोत्तर हृदयविकाराचा धोका वाढवते; नियमित चालणे व तळलेले पदार्थ टाळणे फायदेशीर.'
    },
    'ldl_hdl_ratio': {
        'aliases': ['ldl/hdl ratio', 'ldlc/hdlcratio', 'ldl / hdl ratio', 'ldl/hdlc'],
        'display_name': 'LDL / HDL Cholesterol Ratio',
        'unit': 'Ratio',
        'low_ref': 0.0,
        'high_ref': 3.5,
        'category': 'lipids',
        'associated_organ': 'heart',
        'meaning_en': 'Atherogenic balance ratio comparing artery-clogging LDL to protective HDL.',
        'meaning_hi': 'खराब LDL और अच्छे HDL कोलेस्ट्रॉल का अनुपात।',
        'meaning_mr': 'वाईट LDL आणि चांगल्या HDL कोलेस्टेरॉलचे प्रमाण.',
        'low_advice_en': 'Healthy arterial lipid balance.',
        'low_advice_hi': 'सामान्य व स्वस्थ अनुपात।',
        'low_advice_mr': 'हृदयासाठी सुरक्षित व सामान्य प्रमाण.',
        'high_advice_en': 'Elevated ratio >3.5 suggests higher arterial plaque risk; schedule physician lipid review.',
        'high_advice_hi': 'बढ़ा अनुपात धमनियों में वसा जमाव का जोखिम दिखाता है; डॉक्टर से परामर्श लें।',
        'high_advice_mr': 'वाढलेले गुणोत्तर रक्तवाहिन्यांवरील ताण दर्शवते; डॉक्टरांचा सल्ला घ्या.'
    },
    'urine_ph': {
        'aliases': ['urine ph', 'reaction ph', 'ph (urine)', 'p.h.'],
        'display_name': 'Urine pH (Reaction)',
        'unit': 'pH',
        'low_ref': 4.5,
        'high_ref': 8.0,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Measures urine acidity or alkalinity controlled by kidney acid-base regulation.',
        'meaning_hi': 'मूत्र की अम्लीयता या क्षारीयता को मापता है जो किडनी के संतुलन को दर्शाता है।',
        'meaning_mr': 'लघवीतील आम्लता व अल्कधर्मी समतोल मोजतो.',
        'low_advice_en': 'Acidic urine (<4.5) may occur in dehydration or high-protein metabolic stress.',
        'low_advice_hi': 'अम्लीय पेशाब पानी की कमी से जुड़ा हो सकता है।',
        'low_advice_mr': 'कमी pH पाण्याच्या कमतरतेमुळे होऊ शकतो.',
        'high_advice_en': 'Alkaline urine (>8.0) can occur with urinary tract infection; clinical correlation advised.',
        'high_advice_hi': 'क्षारीय पेशाब (>8.0) मूत्र संक्रमण का संकेत हो सकता है; डॉक्टर से मिलें।',
        'high_advice_mr': 'वाढलेला pH लघवीतील संसर्ग दर्शवू शकतो.'
    },
    'urine_specific_gravity': {
        'aliases': ['specific gravity', 'urine specific gravity', 'sp. gravity', 'sp gravity'],
        'display_name': 'Urine Specific Gravity',
        'unit': 'ratio',
        'low_ref': 1.005,
        'high_ref': 1.030,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'Indicates urine concentration and how effectively kidneys conserve or excrete water.',
        'meaning_hi': 'किडनी द्वारा पानी को संतुलित करने और मूत्र की सघनता को दर्शाता है।',
        'meaning_mr': 'लघवीची घनता आणि मूत्रपिंडाचे जलसंतुलन दर्शवतो.',
        'low_advice_en': 'Very dilute urine may reflect excess fluid intake or reduced concentrating ability.',
        'low_advice_hi': 'अत्यधिक पतला पेशाब अधिक पानी पीने से हो सकता है।',
        'low_advice_mr': 'कमी घनता जास्त पाणी पिण्यामुळे असू शकते.',
        'high_advice_en': 'High specific gravity (>1.030) commonly reflects dehydration or glycosuria.',
        'high_advice_hi': 'अधिक मान शरीर में पानी की कमी (डिहाइड्रेशन) दर्शाता है; पर्याप्त पानी पिएं।',
        'high_advice_mr': 'वाढलेली घनता पाण्याची कमतरता दर्शवते; पुरेसे पाणी प्या.'
    },
    'urine_pus_cells': {
        'aliases': ['pus cells', 'urine pus cells', 'leucocytes urine', 'wbc urine', 'pus cell'],
        'display_name': 'Urine Pus Cells (WBC / HPF)',
        'unit': '/HPF',
        'low_ref': 0.0,
        'high_ref': 5.0,
        'category': 'kidney',
        'associated_organ': 'kidneys',
        'meaning_en': 'White blood cells observed per high-power microscopy field in urine sediment.',
        'meaning_hi': 'पेशाब की जांच में श्वेत रक्त कोशिकाएं; बढ़ने पर यूरिन इन्फेक्शन (UTI) हो सकता है।',
        'meaning_mr': 'लघवीतील पांढऱ्या पेशींचे प्रमाण; वाढल्यास मूत्रमार्ग संसर्ग (UTI) असू शकतो.',
        'low_advice_en': 'No significant urinary tract inflammation.',
        'low_advice_hi': 'सामान्य सुरक्षित स्थिति।',
        'low_advice_mr': 'सामान्य सुरक्षित स्थिती.',
        'high_advice_en': 'Elevated pus cells (>5 /HPF) suggest Urinary Tract Infection (UTI); hydrate well and consult a doctor for urine culture.',
        'high_advice_hi': 'बढ़े पस सेल्स (>5 /HPF) यूरिन इन्फेक्शन (UTI) का संकेत हैं; डॉक्टर से मिलें।',
        'high_advice_mr': 'वाढलेल्या पस सेल्स लघवीचा संसर्ग (UTI) दर्शवतात; डॉक्टरांचा सल्ला घ्या.'
    }
}


def group_ocr_boxes_into_lines(ocr_result):
    """
    Groups RapidOCR bounding boxes into coherent horizontal lines.
    Reconstructs table rows (Test Name + Observed Result + Units + Reference Range)
    from 2D coordinate boxes so columnar lab reports are properly assembled.
    """
    if not ocr_result:
        return []

    items = []
    for item in ocr_result:
        if not item or len(item) < 2:
            continue
        box = item[0]
        text = str(item[1]).strip()
        if not text:
            continue
        try:
            ys = [p[1] for p in box]
            xs = [p[0] for p in box]
            ymin, ymax = min(ys), max(ys)
            xmin, xmax = min(xs), max(xs)
            ymid = (ymin + ymax) / 2.0
            height = max(ymax - ymin, 1.0)
            items.append({
                'text': text,
                'ymin': ymin,
                'ymax': ymax,
                'ymid': ymid,
                'xmin': xmin,
                'xmax': xmax,
                'height': height
            })
        except Exception:
            items.append({'text': text, 'ymin': 0, 'ymax': 0, 'ymid': 0, 'xmin': 0, 'xmax': 0, 'height': 10})

    if not items:
        return []

    # Sort items top-to-bottom by vertical midpoint
    items.sort(key=lambda it: it['ymid'])

    # Cluster into horizontal row lines
    lines = []
    current_line = [items[0]]
    current_ymid = items[0]['ymid']
    current_h = items[0]['height']

    for it in items[1:]:
        tolerance = max(current_h, it['height']) * 0.65
        if abs(it['ymid'] - current_ymid) <= tolerance:
            current_line.append(it)
            current_ymid = sum(x['ymid'] for x in current_line) / len(current_line)
            current_h = max(x['height'] for x in current_line)
        else:
            current_line.sort(key=lambda x: x['xmin'])
            lines.append("  ".join(x['text'] for x in current_line))
            current_line = [it]
            current_ymid = it['ymid']
            current_h = it['height']

    if current_line:
        current_line.sort(key=lambda x: x['xmin'])
        lines.append("  ".join(x['text'] for x in current_line))

    return lines


def optimize_image_for_fast_ocr(img_input, max_dimension=1350):
    """
    Downscales oversized camera scans (e.g. 4000x3000px) to optimal OCR resolution (max 1350px).
    Uses safe image decoding + thumbnailing + EXIF orientation normalization so large mobile
    camera photos preserve readability without spiking server memory.
    """
    try:
        img, _decode_meta = open_image_safe(img_input)

        try:
            exif = img.getexif()
            orientation = exif.get(274, 1) if exif else 1
        except Exception:
            orientation = 1

        w, h = img.size
        if max(w, h) > max_dimension:
            img.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)

        if img.mode not in ('RGB', 'L'):
            img = img.convert('RGB')

        if orientation == 3:
            img = img.rotate(180, expand=True)
        elif orientation == 6:
            img = img.rotate(270, expand=True)
        elif orientation == 8:
            img = img.rotate(90, expand=True)
        elif orientation in (2, 4, 5, 7):
            img = ImageOps.exif_transpose(img)

        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=92)
        return buf.getvalue()
    except Exception:
        if isinstance(img_input, bytes):
            return img_input
        return None


def _compute_file_hash(file_path):
    try:
        h = hashlib.sha256()
        with open(file_path, 'rb') as f:
            while chunk := f.read(65536):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def extract_clinical_metadata(raw_text):
    """Extracts non-PII diagnostic document metadata (lab/hospital name, exam date, age/gender)."""
    meta = {
        'laboratory_or_hospital': None,
        'examination_date': None,
        'patient_age': None,
        'patient_gender': None,
    }
    if not raw_text:
        return meta

    lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
    known_labs = [
        'dr lal pathlabs', 'drlalpathlabs', 'thyrocare', 'metropolis', 'srl diagnostics',
        'agilus', 'apollo diagnostics', 'hyderabad diagnostics', 'eva clinical laboratory',
        'suburban diagnostics', 'tata 1mg', 'redcliffe', 'orange health'
    ]
    low_full = raw_text.lower()
    for lab in known_labs:
        if lab in low_full:
            meta['laboratory_or_hospital'] = 'Dr Lal PathLabs' if 'lal' in lab else lab.title()
            break
    if not meta['laboratory_or_hospital']:
        for ln in lines[:6]:
            if any(k in ln.lower() for k in ['lab', 'laboratory', 'diagnostic', 'hospital', 'clinic', 'medical centre', 'scan']):
                meta['laboratory_or_hospital'] = ln[:80]
                break

    date_m = re.search(
        r'(?:collected|reported|reg\.?\s*date|date)\s*[:\-]?\s*(\d{1,2}[/\-]\d{1,2}[/\-]\d{2,4}|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{1,2},?\s+\d{4})',
        raw_text,
        flags=re.IGNORECASE,
    )
    if date_m:
        meta['examination_date'] = date_m.group(1).strip()

    age_m = re.search(r'(?:age\s*/?\s*sex|age)\s*[:\-]?\s*(\d{1,3})\s*(?:yrs?|years?)', raw_text, flags=re.IGNORECASE)
    if age_m:
        meta['patient_age'] = f"{age_m.group(1)} years"

    gen_m = re.search(r'\b(female|male)\b', raw_text, flags=re.IGNORECASE)
    if gen_m:
        meta['patient_gender'] = gen_m.group(1).capitalize()

    return meta


def _ocr_image_bytes_or_path(target_input):
    """Runs RapidOCR with coordinate-row grouping, returning extracted lines string."""
    if not RAPID_OCR_AVAILABLE:
        return ""
    try:
        ocr = get_rapid_ocr_engine()
        res, _ = ocr(target_input)
        if res:
            table_rows = group_ocr_boxes_into_lines(res)
            if table_rows:
                return "\n".join(table_rows)
            raw_lines = [item[1] for item in res if len(item) > 1 and item[1]]
            return "\n".join(raw_lines)
    except Exception:
        return ""
    return ""


def extract_text_from_file_detailed(file_path):
    """
    Extracts text and page diagnostics from PDF or image files:
      - Detects password-protected / encrypted and corrupted PDFs explicitly
      - Decodes and validates JPG, JPEG, PNG, WEBP, BMP, TIFF images while preserving orientation
      - Processes every page of multi-page PDFs in strict order (per-page digital OR OCR)
      - Caches raw OCR text only by exact SHA-256 of file bytes (never diagnoses)
    """
    ext = (file_path.lower().rsplit('.', 1)[-1] if '.' in file_path else '')
    current_format = ext.upper() if ext else 'UNKNOWN'
    file_hash = _compute_file_hash(file_path)
    if file_hash:
        with _OCR_CACHE_LOCK:
            cached = _OCR_TEXT_CACHE.get(file_hash)
            if cached is not None and isinstance(cached, dict):
                out = dict(cached)
                out['file_format'] = current_format
                return out

    result = {
        'text': '',
        'error': False,
        'error_code': None,
        'message': '',
        'file_format': current_format,
        'page_count': 1,
        'pages_processed': 0,
        'digital_pages': [],
        'ocr_pages': [],
    }

    if ext == 'pdf':
        try:
            reader = pypdf.PdfReader(file_path)
            if getattr(reader, 'is_encrypted', False):
                dec_res = 0
                try:
                    dec_res = reader.decrypt('')
                except Exception:
                    dec_res = 0
                if not dec_res:
                    return {
                        **result,
                        'error': True,
                        'error_code': 'PDF_ENCRYPTED',
                        'message': 'This PDF is password-protected and cannot be read. Please remove the password lock or upload page images.',
                    }

            num_pages = len(reader.pages)
            if num_pages == 0:
                return {
                    **result,
                    'error': True,
                    'error_code': 'CORRUPTED_PDF',
                    'message': 'This PDF contains zero readable pages and appears empty or corrupted.',
                }

            result['page_count'] = num_pages
            page_chunks = []
            for page_idx, page in enumerate(reader.pages, start=1):
                page_digital = ""
                try:
                    page_digital = (page.extract_text() or "").strip()
                except Exception:
                    page_digital = ""

                alnum_count = sum(1 for c in page_digital if c.isalnum())
                if alnum_count >= 40:
                    page_chunks.append(f"[Page {page_idx}]\n{page_digital}")
                    result['digital_pages'].append(page_idx)
                    result['pages_processed'] += 1
                    continue

                # Page has little/no digital text: run OCR across embedded images on this page
                page_ocr_parts = []
                try:
                    page_images = list(page.images)
                except Exception:
                    page_images = []

                for img_file in page_images:
                    opt_data = optimize_image_for_fast_ocr(img_file.data, max_dimension=1600)
                    target = opt_data if opt_data else img_file.data
                    ocr_txt = _ocr_image_bytes_or_path(target)
                    if not ocr_txt.strip() and PYTESSERACT_AVAILABLE:
                        try:
                            from PIL import ImageOps
                            pdf_img, _ = open_image_safe(img_file.data)
                            gray = ImageOps.autocontrast(pdf_img.convert('L'))
                            ocr_txt = pytesseract.image_to_string(gray)
                        except Exception:
                            ocr_txt = ""
                    if ocr_txt and ocr_txt.strip():
                        page_ocr_parts.append(ocr_txt.strip())

                if page_ocr_parts:
                    page_chunks.append(f"[Page {page_idx}]\n" + "\n".join(page_ocr_parts))
                    result['ocr_pages'].append(page_idx)
                    result['pages_processed'] += 1
                elif page_digital:
                    page_chunks.append(f"[Page {page_idx}]\n{page_digital}")
                    result['digital_pages'].append(page_idx)
                    result['pages_processed'] += 1

            result['text'] = "\n\n".join(page_chunks).strip()
        except Exception as exc:
            msg_low = str(exc).lower()
            is_enc = 'encrypt' in msg_low or 'password' in msg_low or 'decrypt' in msg_low
            return {
                **result,
                'error': True,
                'error_code': 'PDF_ENCRYPTED' if is_enc else 'CORRUPTED_PDF',
                'message': (
                    'This PDF is password-protected and cannot be read. Please remove the password and retry.'
                    if is_enc
                    else f'This PDF file appears corrupted or unreadable ({str(exc)[:120]}).'
                ),
            }

    elif ext in ['png', 'jpg', 'jpeg', 'webp', 'bmp', 'tiff', 'tif']:
        # Validate image readability before OCR while safely recovering minor JPEG/PNG trailing-EOI truncation
        try:
            decoded_img, decode_meta = open_image_safe(file_path)
            result['image_decode'] = decode_meta
            if decode_meta.get('recovered_truncated'):
                logger.warning(
                    "[ReportUpload] stage=image_validation_decode | ext=%s | size=%s | decoder=%s | warning=%s",
                    ext,
                    os.path.getsize(file_path) if os.path.exists(file_path) else 0,
                    decode_meta.get('decoder'),
                    decode_meta.get('warning'),
                )
        except Exception as exc:
            return {
                **result,
                'error': True,
                'error_code': 'CORRUPTED_IMAGE',
                'processing_stage': 'image_validation_decode',
                'message': f'This {ext.upper()} image appears corrupted or unreadable ({str(exc)[:100]}). Please re-save or choose another file.',
            }

        extracted_text = ""
        if RAPID_OCR_AVAILABLE:
            opt_data = optimize_image_for_fast_ocr(decoded_img, max_dimension=1600)
            target = opt_data if opt_data else file_path
            extracted_text = _ocr_image_bytes_or_path(target)

        if not extracted_text.strip() and PYTESSERACT_AVAILABLE:
            try:
                from PIL import ImageOps
                img = ImageOps.exif_transpose(decoded_img)
                gray = ImageOps.autocontrast(img.convert('L'))
                extracted_text = pytesseract.image_to_string(gray)
            except Exception:
                extracted_text = ""

        result['text'] = extracted_text.strip()
        result['pages_processed'] = 1
        result['ocr_pages'] = [1]

    if file_hash and not result['error'] and result['text']:
        with _OCR_CACHE_LOCK:
            if len(_OCR_TEXT_CACHE) >= _MAX_OCR_CACHE_ENTRIES:
                _OCR_TEXT_CACHE.pop(next(iter(_OCR_TEXT_CACHE)))
            _OCR_TEXT_CACHE[file_hash] = dict(result)
    return result


def extract_text_from_file(file_path):
    """Backward-compatible wrapper returning plain extracted text string."""
    detail = extract_text_from_file_detailed(file_path)
    if detail.get('error'):
        return f"Error reading file: {detail.get('message', 'Unreadable file')}"
    return detail.get('text', '')


_LAB_UNIT_PATTERN = (
    r'(?:mg/dl|g/dl|gms%|gm%|gm/100\s*ml|gm/dl|u/l|iu/l|u/ml|iu/ml|ng/ml|pg/ml|ng/dl|ug/ml|mcg/dl|ug/dl|uiu/ml|miu/l|miu/ml|uu/ml|'
    r'mmol/l|umol/l|µmol/l|pmol/l|nmol/l|mg/l|meq/l|lakhs?/cu\s*mm|cells/cumm|cells/ul|/cu\s*mm|/cumm|/ul|'
    r'x?10\^[39]/(?:ul|µl|cumm|mm3|l)|x?10\*[39]/(?:ul|µl|cumm|mm3|l)|th/mm3|thou/ul|thou/mm3|mill/mm3|k/mm3|k/ul|k/cumm|'
    r'mill/cumm|million/mcl|ml/min(?:/1\.73\s*m2)?|/hpf|mm/hr|ratio|fl|pg|seconds|sec|%)'
)

_CLINICAL_DOCUMENT_CUES = (
    'patient', 'laboratory', 'pathology', 'pathlabs', 'biochemistry', 'haematology', 'hematology',
    'serum', 'plasma', 'blood', 'urine', 'hemoglobin', 'haemoglobin', 'glucose', 'creatinine',
    'cholesterol', 'triglycerides', 'thyroid', 'tsh', 'bilirubin', 'sgpt', 'sgot', 'platelet',
    'leukocyte', 'bio.ref', 'ref. interval', 'reference range', 'test name', 'observed'
)

_GUIDELINE_NOISE_PHRASES = (
    'risk classification', 'borderline high', 'clinical significance', 'standardisation',
    'desirable <', 'very good control', 'modratediabetic control', 'poordiabetic control',
    'estimated mean blood', 'normal value:(reference for guideline)',
    'according to ada', 'impaired fasting', 'impaired glucose tolerance', 'diabetes mellitus',
    'pre-diabetes', 'very low glucose', 'very high glucose', 'the reference values for'
)


def _extract_line_status_label(line_text):
    """
    Extracts an explicit status flag printed on a lab report row (HIGH, LOW, NORMAL, ABNORMAL,
    BORDERLINE, CRITICAL, POSITIVE/REACTIVE, [H]/[L]/[N]/[A], ↑/↓).
    Ignores table-header phrases like 'Normal Range' or units like 'g/dL' / 'U/L'.
    Returns (canonical_status, raw_label) or (None, None).
    """
    if not line_text:
        return None, None

    cleaned = line_text
    # Remove column headers, reference-legend phrases, & biomarker-name words so they never masquerade as a row's result label
    header_patterns = [
        r'\bnormal\s+range\b',
        r'\bnormal\s+value[s]?\b',
        r'\bbiological\s+ref(?:erence)?(?:\s+interval|\s+range)?\b',
        r'\breference\s+(?:range|interval|values?)\b',
        r'\bref\.?\s*(?:range|interval)\b',
        r'\bnormal\s+limits?\b',
        r'\(\s*normal\s*[:=\-][^)]*\)',
        r'\b(?:normal|desirable|optimal|reference|ref)\s*[:=\-]\s*(?:<=|>=|<|>|≤|≥|upto|up\s*to|\d)',
        r'\b(?:normal|desirable|optimal)\s+(?:upto|up\s*to|<=|>=|<|>|≤|≥|is|are|below|above|under|between)\b',
        r'\b(?:low|high|moderate|borderline|desirable|optimal)\s+risk\b',
        r'\b(?:low|borderline|high|desirable|optimal)\s*[:=]\s*(?:<=|>=|<|>|≤|≥)?\s*\d+(?:\.\d+)?\s*(?:[-–—~]|to)\s*\d+',
        r'\b(?:borderline\s+high|desirable)\s*[:=]?\s*(?:<|<=|>|>=)?\s*\d+',
        r'\bstatus\s*:\s*final\b',
        r'\breport\s+status\b',
        r'\bc[- ]?reactive\s+protein\b',
        r'\bhigh[- ]?sensitivity\b',
        r'\bhigh[- ]?density\s+lipoprotein\b',
        r'\blow[- ]?density\s+lipoprotein\b',
        r'\bvery[- ]?low[- ]?density\b',
        r'\bnormal\s+saline\b',
        r'\breport\s+note\s*:',
    ]
    for hpat in header_patterns:
        cleaned = re.sub(hpat, ' ', cleaned, flags=re.IGNORECASE)

    # Strip known laboratory units & abbreviations containing H/L/N/A before checking 1-letter flags
    scrubbed_units = re.sub(_LAB_UNIT_PATTERN, ' ', cleaned, flags=re.IGNORECASE)
    scrubbed_units = re.sub(r'\b(?:25-?oh|hba1c|hdlc?|ldlc?|vldl|mchc?|tsh|lh|fsh|hb|alt|ast|crp|hs-?crp)\b', ' ', scrubbed_units, flags=re.IGNORECASE)

    # Check explicit multi-char / word labels in Clinical Priority order
    label_specs = [
        ('High', r'\b(?:critically?\s+high|critical\s+high|very\s+high|borderline\s+high|high|elevated|raised)\b'),
        ('Low', r'\b(?:critically?\s+low|critical\s+low|very\s+low|borderline\s+low|low|decreased|reduced|deficient|insufficient)\b'),
        ('Abnormal', r'\b(?:abnormal|out\s+of\s+range|deranged|flagged|trace|present)\b'),
        ('High', r'(?:\(\s*h\s*\)|\[\s*h\s*\]|↑)'),
        ('Low', r'(?:\(\s*l\s*\)|\[\s*l\s*\]|↓)'),
        ('Abnormal', r'(?:\(\s*a\s*\)|\[\s*a\s*\])'),
        ('Normal', r'\b(?:within\s+normal\s+limits|within\s+reference(?:\s+range)?|normal|negative|non[- ]?reactive|absent|nil)\b'),
        ('Normal', r'(?:\(\s*n\s*\)|\[\s*n\s*\])'),
        ('Abnormal', r'\b(?:positive|reactive)\b'),
    ]
    for canonical, pat in label_specs:
        src = scrubbed_units if r'\s*h\s*' in pat or r'\s*l\s*' in pat or r'\s*a\s*' in pat or r'\s*n\s*' in pat else cleaned
        m = re.search(pat, src, flags=re.IGNORECASE)
        if m:
            return canonical, m.group(0).strip()

    # Check standalone uppercase single-letter tabular status flag ONLY (e.g., "142  H  mg/dL" or "68 mg/dL L")
    single_m = re.search(r'(?:^|[\s|])([HLA])(?=$|[\s.,;:|])', scrubbed_units)
    if single_m:
        letter = single_m.group(1)
        letter_map = {'H': ('High', 'H'), 'L': ('Low', 'L'), 'A': ('Abnormal', 'A')}
        if letter in letter_map:
            return letter_map[letter]

    return None, None


def _extract_printed_unit(text_segment):
    """Extracts the printed unit from a lab row preserving original casing when present."""
    if not text_segment:
        return ''
    m = re.search(_LAB_UNIT_PATTERN, text_segment, flags=re.IGNORECASE)
    if not m:
        return ''
    raw_u = m.group(0).strip()
    # Clean spacing inconsistencies from OCR like '/cu mm'
    canon_map = {
        'mg/dl': 'mg/dL', 'g/dl': 'g/dL', 'u/l': 'U/L', 'iu/l': 'IU/L',
        'ng/ml': 'ng/mL', 'pg/ml': 'pg/mL', 'mcg/dl': 'mcg/dL', 'ug/dl': 'ug/dL',
        'uiu/ml': 'uIU/mL', 'miu/l': 'mIU/L', 'mmol/l': 'mmol/L', 'umol/l': 'umol/L',
        'mg/l': 'mg/L', 'meq/l': 'mEq/L', 'fl': 'fL', 'pg': 'pg', 'ratio': 'Ratio',
    }
    return canon_map.get(raw_u.lower(), raw_u)


def _extract_line_reference_details(line_text):
    """
    Extracts printed biological reference bounds from a lab row without inventing unprinted bounds.
    Supports:
      - Two-sided ranges: '70.00 - 100.00', '4,000 - 11,000', '0.45 to 4.50'
      - Upper-only bounds: '< 200', '<= 5.7', 'Up to 40', 'Desirable < 200'
      - Lower-only bounds: '> 40', '>= 60'
    Returns (low_ref, high_ref, explicit_unit, ref_display).
    """
    if not line_text:
        return None, None, None, None
    line_lower = line_text.lower()
    explicit_unit = _extract_printed_unit(line_text) or None

    # Ignore 25-OH / calendar dates like 2026-12-01, 05/09/2026, or age/year ranges like 2025-2026
    cleaned = re.sub(r'\b20\d{2}[-/]\d{1,2}(?:[-/]\d{1,2})?\b', ' ', line_lower)
    cleaned = re.sub(r'\b\d{1,2}[-/]\d{1,2}[-/](?:19|20)\d{2}\b', ' ', cleaned)
    cleaned = re.sub(r'\b25-?oh\b', ' ', cleaned)

    num_pat = r'(?:[0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]+(?:[.,][0-9]+)?)'
    rng_match = re.search(rf'({num_pat})\s*(?:[-–—~]|to)\s*({num_pat})', cleaned)
    if rng_match:
        try:
            lo_raw = rng_match.group(1).replace(',', '')
            hi_raw = rng_match.group(2).replace(',', '')
            lo = float(lo_raw)
            hi = float(hi_raw)
            # Ignore calendar year spans (e.g. 2024 - 2026) when no unit is present
            if 0 <= lo < hi and not (lo >= 1900 and hi >= 1900 and not explicit_unit):
                return lo, hi, explicit_unit, f"{lo:g} - {hi:g}"
        except ValueError:
            pass

    upper_match = re.search(rf'(?:ref(?:erence)?|normal|desirable|optimal|upto|up\s*to)?\s*(?:<|<=|≤)\s*({num_pat})', cleaned)
    if not upper_match:
        upper_match = re.search(rf'(?:upto|up\s*to)\s*[:=]?\s*({num_pat})', cleaned)
    if upper_match:
        try:
            hi = float(upper_match.group(1).replace(',', ''))
            if hi > 0:
                op = '<=' if ('<=' in upper_match.group(0) or '≤' in upper_match.group(0)) else '<'
                return None, hi, explicit_unit, f"{op} {hi:g}"
        except ValueError:
            pass

    lower_match = re.search(rf'(?:ref(?:erence)?|normal|desirable|optimal)?\s*(?:>|>=|≥)\s*({num_pat})', cleaned)
    if lower_match:
        try:
            lo = float(lower_match.group(1).replace(',', ''))
            if lo >= 0:
                op = '>=' if ('>=' in lower_match.group(0) or '≥' in lower_match.group(0)) else '>'
                return lo, None, explicit_unit, f"{op} {lo:g}"
        except ValueError:
            pass

    return None, None, explicit_unit, None


def _extract_line_reference_bounds(line_lower):
    """Backward-compatible wrapper returning (low_ref, high_ref, explicit_unit)."""
    lo, hi, unit, _disp = _extract_line_reference_details(line_lower)
    return lo, hi, unit


def _extract_unreadable_value_token(after_alias_raw):
    """
    Detects masked, missing, pending, or illegible result tokens on a lab row
    (e.g. '***', '---', '???', 'N/A', 'Pending', 'Illegible', 'Unclear', '1O.x').
    Returns a clean string token if detected, else None.
    """
    if not after_alias_raw:
        return None
    stripped = after_alias_raw.strip()
    if not stripped:
        return None

    # Strip known leading separators / noise
    stripped = re.sub(r'^(?:of\s*blood|level|value|result|status)?\s*[:=–\-\s]+', '', stripped, flags=re.IGNORECASE).strip()
    if not stripped:
        return None

    explicit_pat = re.match(
        r'^(\*{2,}|-{2,}|_{2,}|\?{1,}|\[(?:unreadable|illegible|unclear|pending|blurred|missing)[^\]]*\]|'
        r'n/?a\b|pending\b|await(?:ing)?\b|unreadable\b|illegible\b|unclear\b|not\s+(?:clear|done|available|reported)\b|'
        r'qns\b|hemoly[sz]ed\b|clotted\b)',
        stripped,
        flags=re.IGNORECASE,
    )
    if explicit_pat:
        return explicit_pat.group(1).strip()

    # Garbled mixed digit/letter OCR token right where a result number belongs (e.g. "I2.O?", "1O.x", "7#2")
    first_tok = stripped.split()[0] if stripped.split() else ''
    if re.search(r'\d', first_tok) and re.search(r'[?#@*!]|[A-Za-z]', first_tok):
        # Ignore valid units attached cleanly to a number like "10.5g/dL"
        if not re.match(rf'^[0-9.,]+{_LAB_UNIT_PATTERN}$', first_tok, flags=re.IGNORECASE):
            if re.search(r'[?#@*!]', first_tok) or re.match(r'^(?:[OIl]\d|\d+[OIl]|[^0-9.,\s]*\d[^0-9.,\s]*)$', first_tok):
                return first_tok

    return None


def _normalize_si_unit(param_key, val, line_lower):
    """Converts common SI units on new lab reports to MEDICAL_DICTIONARY standard units."""
    if val is None or not line_lower:
        return val
    if param_key in ('glucose_fasting', 'glucose_pp', 'glucose_random') and 'mmol/l' in line_lower and val < 45:
        return round(val * 18.018, 1)
    if param_key in ('cholesterol', 'hdl', 'ldl', 'vldl', 'triglycerides') and 'mmol/l' in line_lower and val < 25:
        return round(val * 38.67, 1)
    if param_key == 'creatinine' and ('umol/l' in line_lower or 'µmol/l' in line_lower) and val > 15:
        return round(val / 88.4, 2)
    if param_key in ('bilirubin_total', 'bilirubin_direct') and ('umol/l' in line_lower or 'µmol/l' in line_lower) and val > 5:
        return round(val / 17.1, 2)
    if param_key == 'platelets':
        if val > 1000:
            return round(val / 100000.0, 2)
        if any(u in line_lower for u in ['10^3', '10^9', 'k/ul', 'k/cumm', 'thousand', 'x10^3', '10*3']) and val >= 15:
            return round(val / 100.0, 2)
    if param_key == 'wbc' and any(u in line_lower for u in ['10^3', '10^9', 'k/ul', 'x10^3', '10*3']) and val < 100:
        return round(val * 1000.0, 0)
    return val


def _infer_organ_for_custom_test(test_name):
    """Dynamically classifies any unlisted biomarker/test name into organ & category."""
    low = (test_name or '').lower()
    if any(k in low for k in ['kidney', 'renal', 'egfr', 'gfr', 'sodium', 'potassium', 'chloride', 'electrolyte', 'urea', 'creatinine', 'urine', 'microalbumin', 'cystatin']):
        return 'kidneys', 'kidney'
    if any(k in low for k in ['liver', 'hepatic', 'ggt', 'ggtp', 'sgpt', 'sgot', 'alt', 'ast', 'bilirubin', 'albumin', 'globulin', 'ammonia']):
        return 'liver', 'liver'
    if any(k in low for k in ['amylase', 'lipase', 'pancrea', 'glucose', 'sugar', 'hba1c', 'insulin', 'c-peptide']):
        return 'pancreas', 'diabetes'
    if any(k in low for k in ['thyroid', 'tsh', 't3', 't4', 'cortisol', 'prolactin', 'b12', 'folate', 'homocysteine', 'nerve', 'neuro', 'brain']):
        return 'brain', 'thyroid'
    if any(k in low for k in ['calcium', 'phosphor', 'vitamin d', 'vit d', 'bone', 'alkaline', 'alp', 'uric', 'rheumatoid', 'ra factor', 'aso', 'cpk', 'hla']):
        return 'bones', 'bones'
    if any(k in low for k in ['troponin', 'ck-mb', 'ckmb', 'bnp', 'pro-bnp', 'd-dimer', 'ddimer', 'lipid', 'cholesterol', 'hdl', 'ldl', 'apolipoprotein', 'cardiac', 'heart']):
        return 'heart', 'heart'
    if any(k in low for k in ['crp', 'esr', 'procalcitonin', 'wbc', 'neutrophil', 'lymphocyte', 'eosinophil', 'ige', 'tb', 'sputum', 'oxygen', 'spo2', 'abg']):
        return 'lungs', 'cbc'
    return 'heart', 'general'


def _evaluate_biomarker_status(
    val,
    low_ref,
    high_ref,
    *,
    explicit_status=None,
    raw_label=None,
    raw_unreadable=None,
    ref_display=None,
):
    """
    Determines clinical status with strict evidence fidelity:
      1. Preserve explicit labels printed on the original report (HIGH/LOW/NORMAL/ABNORMAL).
      2. Only compare against reference bounds when reference bounds exist.
      3. Never invent missing reference ranges or Normal/Abnormal labels; flag missing or
         unreadable data as 'Verification Needed'.
    """
    if low_ref is not None and high_ref is not None:
        ref_str = ref_display or f"{low_ref:g} - {high_ref:g}"
    elif high_ref is not None:
        ref_str = ref_display or f"< {high_ref:g}"
    elif low_ref is not None:
        ref_str = ref_display or f"> {low_ref:g}"
    else:
        ref_str = 'Not Provided'

    if explicit_status in ('High', 'Low', 'Normal', 'Abnormal', 'Positive', 'Reactive'):
        status = explicit_status
        label_source = 'report_printed'
        needs_verification = val is None
        verification_reason = (
            f"Numeric value unreadable ('{raw_unreadable}'); preserved printed report label '{raw_label or status}'."
            if val is None else None
        )
    elif val is None:
        status = 'Verification Needed'
        label_source = 'unreadable_value'
        needs_verification = True
        verification_reason = (
            f"Result value could not be reliably read ('{raw_unreadable}'). Verify against original report."
            if raw_unreadable else
            "Result value could not be read from the report. Verify manually."
        )
    elif low_ref is not None or high_ref is not None:
        label_source = 'reference_range_comparison'
        needs_verification = False
        verification_reason = None
        if low_ref is not None and val < low_ref:
            status = 'Low'
        elif high_ref is not None and val > high_ref:
            status = 'High'
        else:
            status = 'Normal'
    else:
        status = 'Verification Needed'
        label_source = 'missing_reference'
        needs_verification = True
        verification_reason = "Reference range and status label were not printed for this test; manual check advised."

    flag = (
        'normal' if status == 'Normal'
        else ('low' if status == 'Low'
              else ('uncertain' if status == 'Verification Needed' else 'high'))
    )
    return {
        'status': status,
        'flag': flag,
        'reference_range': ref_str,
        'report_label': raw_label,
        'label_source': label_source,
        'needs_verification': needs_verification,
        'verification_reason': verification_reason,
    }


_COMMON_DYNAMIC_TEST_MEANINGS = {
    'ferritin': (
        'Measures the body’s stored iron reserve inside cells.',
        'यह शरीर में संचित आयरन (लौह तत्व) के भंडार को मापता है।',
        'हे शरीरातील साठवलेल्या लोहाच्या (आयर्न) प्रमाणाचे मोजमाप करते.',
    ),
    'iron': (
        'Measures circulating iron in serum available for hemoglobin synthesis.',
        'रक्त में उपलब्ध आयरन की मात्रा को दर्शाता है जो हीमोग्लोबिन बनाने के लिए आवश्यक है।',
        'रक्तातील हिमोग्लोबिन निर्मितीसाठी उपलब्ध लोहाचे प्रमाण दाखवते.',
    ),
    'tibc': (
        'Measures total blood capacity to bind and transport iron via transferrin.',
        'रक्त में आयरन को बांधने और ले जाने की क्षमता (ट्रांसफ़रिन) को मापता है।',
        'रक्तातील लोह वाहून नेण्याची क्षमता (ट्रान्सफरिन) दर्शवते.',
    ),
    'cortisol': (
        'Adrenal steroid hormone regulating stress response, blood pressure, and morning energy.',
        'अधिवृक्क ग्रंथि से निकलने वाला हार्मोन जो तनाव, रक्तचाप और चयापचय को नियंत्रित करता है।',
        'ताणतणाव, रक्तदाब आणि चयापचय नियंत्रित करणारे महत्त्वाचे हार्मोन.',
    ),
    'folate': (
        'Essential B-vitamin required for red blood cell formation, DNA synthesis, and nerve health.',
        'लाल रक्त कोशिकाओं और डीएनए निर्माण के लिए आवश्यक विटामिन B9 (फोलेट)।',
        'लाल रक्तपेशी आणि डीएनए तयार करण्यासाठी आवश्यक असलेले जीवनसत्त्व (व्हिटॅमिन B9).',
    ),
    'magnesium': (
        'Essential electrolyte supporting nerve conduction, muscle relaxation, and cardiac rhythm.',
        'नसों, मांसपेशियों और हृदय की लय के लिए आवश्यक प्रमुख खनिज (मैग्नीशियम)।',
        'स्नायू, मज्जातंतू आणि हृदयाच्या नियमित ठोक्यांसाठी आवश्यक खनिज.',
    ),
    'zinc': (
        'Trace mineral critical for immune defense, wound healing, and enzymatic activity.',
        'रोग प्रतिरोधक क्षमता और घाव भरने के लिए आवश्यक सूक्ष्म खनिज (जिंक)।',
        'रोगप्रतिकारक शक्ती आणि जखमा भरण्यासाठी आवश्यक सूक्ष्म खनिज.',
    ),
    'psa': (
        'Prostate-specific antigen enzyme screened for benign prostate enlargement or inflammation.',
        'प्रोस्टेट ग्रंथि के स्वास्थ्य, सूजन या वृद्धि की जांच के लिए परीक्षण।',
        'प्रोस्टेट ग्रंथीच्या आरोग्याची व सूज/वाढीची तपासणी.',
    ),
    'prolactin': (
        'Pituitary hormone involved in reproductive regulation and endocrine balance.',
        'पिट्यूटरी ग्रंथि द्वारा निर्मित हार्मोन जो प्रजनन और हार्मोन संतुलन से जुड़ा है।',
        'प्रजनन व हार्मोनल संतुलनाशी संबंधित पिट्यूटरी ग्रंथीचे हार्मोन.',
    ),
    'widal': (
        'Serological screening test checking antibodies associated with typhoid fever.',
        'टाइफाइड बुखार से जुड़े एंटीबॉडी की जांच करने वाला परीक्षण।',
        'टायफॉईड तापाशी संबंधित अँटीबॉडी तपासणारी चाचणी.',
    ),
    'dengue': (
        'Rapid antigen/antibody test screening for dengue viral infection.',
        'डेंगू वायरल संक्रमण की पहचान के लिए की जाने वाली जांच।',
        'डेंग्यू विषाणूच्या संसर्गाची तपासणी करणारी चाचणी.',
    ),
    'malaria': (
        'Parasite antigen/smear screening for malaria infection.',
        'मलेरिया परजीवी संक्रमण की पहचान के लिए जांच।',
        'मलेरिया परजीवी संसर्गाची तपासणी.',
    ),
    'albumin': (
        'Evaluates protein concentration; excess urine albumin can indicate kidney filtration stress.',
        'प्रोटीन के स्तर को दर्शाता है; मूत्र में एल्ब्यूमिन बढ़ना किडनी पर दबाव का संकेत हो सकता है।',
        'प्रथिनांचे प्रमाण दाखवते; लघवीमध्ये अल्ब्युमिन आढळल्यास मूत्रपिंडाच्या गाळण प्रक्रियेची तपासणी आवश्यक असते.',
    ),
    'pus': (
        'Microscopic white cell count in urine/fluid used to check for urinary or local infection.',
        'संक्रमण (विशेषकर मूत्र मार्ग संक्रमण/UTI) की जांच के लिए श्वेत कोशिकाओं की संख्या।',
        'संसर्गाची (विशेषतः मूत्रमार्ग संसर्ग/UTI) तपासणी करण्यासाठी पांढऱ्या पेशींची मोजणी.',
    ),
}


def _resolve_dynamic_meaning(display_name):
    low = (display_name or '').lower()
    for kw, msgs in _COMMON_DYNAMIC_TEST_MEANINGS.items():
        if kw in low:
            return {'en': msgs[0], 'hi': msgs[1], 'mr': msgs[2]}
    return {
        'en': f'Measures {display_name} levels reported in your laboratory investigation panel.',
        'hi': f'यह आपकी लैब जांच में {display_name} के स्तर को मापता है।',
        'mr': f'ही तपासणी तुमच्या अहवालातील {display_name} चे प्रमाण मोजते.',
    }


def _build_dynamic_param_entry(
    key,
    display_name,
    val,
    unit,
    low_ref,
    high_ref,
    category,
    organ,
    explicit_status=None,
    raw_label=None,
    ref_display=None,
    raw_unreadable=None,
    force_ref_comparison=False,
):
    """Builds a uniform multilingual biomarker dictionary entry without inventing missing fields."""
    eval_res = _evaluate_biomarker_status(
        val,
        low_ref,
        high_ref,
        explicit_status=explicit_status,
        raw_label=raw_label,
        raw_unreadable=raw_unreadable,
        ref_display=ref_display,
    )
    status = eval_res['status']
    ref_str = eval_res['reference_range']
    unit_disp = unit or ''
    val_txt = f"{val:g} {unit_disp}".strip() if val is not None else (raw_unreadable or 'Unreadable')

    if status == 'Normal':
        if eval_res['label_source'] == 'report_printed' and ref_str != 'Not Provided':
            advice_en = f"{display_name} is {val_txt}, which lies within the report's reference range ({ref_str}) and is explicitly marked NORMAL."
        elif eval_res['label_source'] == 'report_printed':
            advice_en = f"{display_name} is {val_txt} and is explicitly marked NORMAL on the original report."
        else:
            advice_en = f"{display_name} is {val_txt}, which is safely inside the report reference interval ({ref_str})."
        advice_hi = f"{display_name} ({val_txt}) रिपोर्ट की सामान्य सीमा ({ref_str}) के भीतर सुरक्षित है।"
        advice_mr = f"{display_name} ({val_txt}) अहवालातील सामान्य मर्यादेत ({ref_str}) सुरक्षित आहे."
    elif status == 'Low':
        if ref_str != 'Not Provided':
            advice_en = f"{display_name} ({val_txt}) is below the expected reference threshold ({ref_str}); flagged LOW. Clinical correlation recommended."
        else:
            advice_en = f"{display_name} ({val_txt}) is explicitly flagged LOW on the original report; clinical review recommended."
        advice_hi = f"{display_name} ({val_txt}) सामान्य सीमा ({ref_str}) से कम (LOW) है; डॉक्टर से परामर्श लें।"
        advice_mr = f"{display_name} ({val_txt}) संदर्भ मर्यादेपेक्षा ({ref_str}) कमी (LOW) आहे; डॉक्टरांचा सल्ला घ्या."
    elif status == 'High':
        if ref_str != 'Not Provided':
            advice_en = f"{display_name} ({val_txt}) exceeds the report upper limit ({ref_str}); flagged HIGH. Physician evaluation advised."
        else:
            advice_en = f"{display_name} ({val_txt}) is explicitly flagged HIGH on the original report; physician correlation advised."
        advice_hi = f"{display_name} ({val_txt}) सामान्य सीमा ({ref_str}) से अधिक (HIGH) है; डॉक्टर से परामर्श लें।"
        advice_mr = f"{display_name} ({val_txt}) संदर्भ मर्यादेपेक्षा ({ref_str}) जास्त (HIGH) आहे; डॉक्टरांचा सल्ला घ्या."
    elif status in ('Abnormal', 'Positive', 'Reactive'):
        label_note = raw_label or status.upper()
        if ref_str != 'Not Provided':
            advice_en = f"{display_name} ({val_txt}) is marked {label_note} on the report (Ref: {ref_str}); clinical review recommended."
        else:
            advice_en = f"{display_name} ({val_txt}) is marked {label_note} on the original report; discuss this finding with your doctor."
        advice_hi = f"{display_name} ({val_txt}) रिपोर्ट में {label_note} (असामान्य) चिह्नित है; डॉक्टर से परामर्श लें।"
        advice_mr = f"{display_name} ({val_txt}) मूळ अहवालात {label_note} (असामान्य) दर्शवले आहे; डॉक्टरांचा सल्ला घ्या."
    else:
        advice_en = eval_res['verification_reason'] or f"{display_name} ({val_txt}) requires manual verification against the original report."
        advice_hi = f"{display_name} का मान या संदर्भ सीमा स्पष्ट नहीं है; कृपया मूल रिपोर्ट देखकर सत्यापित करें।"
        advice_mr = f"{display_name} चे मूल्य किंवा संदर्भ मर्यादा अस्पष्ट आहे; कृपया मूळ अहवालावरून खात्री करा."

    meaning_dict = _resolve_dynamic_meaning(display_name)
    return {
        'key': key,
        'name': display_name,
        'value': val,
        'normalized_value': val,
        'raw_value': raw_unreadable if val is None else (f"{val:g}" if isinstance(val, float) else str(val)),
        'unit': unit_disp,
        'category': category,
        'associated_organ': organ,
        'low_ref': low_ref,
        'high_ref': high_ref,
        'reference_range': ref_str,
        'status': status,
        'flag': eval_res['flag'],
        'report_label': eval_res['report_label'],
        'label_source': eval_res['label_source'],
        'needs_verification': eval_res['needs_verification'],
        'verification_reason': eval_res['verification_reason'],
        'meaning': meaning_dict,
        'guidance': {
            'en': advice_en,
            'hi': advice_hi,
            'mr': advice_mr
        }
    }


def parse_medical_report_text(raw_text, manual_data=None):
    """
    Parses extracted text or direct manual inputs for key clinical parameters.
    Employs multi-strategy scanning (direct manual + custom fields, table columns,
    inline reference-range override, SI unit adaptation, and universal dynamic fallback
    extraction for unlisted parameters).
    """
    detected_parameters = []
    if not raw_text and not manual_data:
        return detected_parameters, {}

    # Normalize fullwidth colons, semicolons, and dashes commonly found in OCR outputs
    normalized_text = raw_text.replace('：', ':').replace(';', ':').replace('–', '-').replace('—', '-') if raw_text else ""
    text_lower = normalized_text.lower()
    lines = [line.strip() for line in normalized_text.splitlines() if line.strip()]
    matched_line_indices = set()

    # Strategy 1: Check direct structured manual_data + custom_parameters if provided
    direct_values = {}
    custom_manual_items = []
    known_normalized_keys = set()
    for mk, minfo in MEDICAL_DICTIONARY.items():
        known_normalized_keys.add(mk.lower())
        for al in minfo.get('aliases', []):
            known_normalized_keys.add(al.replace(' ', '_').replace('.', '').lower())

    if isinstance(manual_data, dict):
        if isinstance(manual_data.get('custom_parameters'), list):
            for cp in manual_data['custom_parameters']:
                if isinstance(cp, dict) and cp.get('name') and str(cp.get('value', '')).strip() != '':
                    custom_manual_items.append(cp)
        for k, v in manual_data.items():
            if k == 'custom_parameters':
                continue
            if isinstance(v, dict) and str(v.get('value', '')).strip() != '':
                custom_manual_items.append({'name': k, **v})
            elif v is not None and str(v).strip() != '':
                try:
                    num_v = float(str(v).replace(',', '').strip())
                    kl = k.lower().strip()
                    direct_values[kl] = num_v
                    clean_kl = kl.replace(' ', '_').replace('.', '')
                    if kl not in known_normalized_keys and clean_kl not in known_normalized_keys:
                        custom_manual_items.append({'name': k, 'value': num_v})
                except ValueError:
                    pass

    # Processing priority: compound/specific tests evaluated before generic tests
    param_priority_order = [
        'hba1c', 'glucose_pp', 'glucose_fasting', 'glucose_random',
        'vitamin_d', 'vitamin_b12', 'ferritin', 'alkaline_phosphatase', 'calcium', 'phosphorus',
        'egfr', 'creatinine', 'blood_urea', 'bun', 'uric_acid', 'sodium', 'potassium', 'chloride',
        'ggt', 'sgpt', 'sgot', 'bilirubin_direct', 'bilirubin_total', 'total_protein', 'albumin', 'inr',
        'amylase', 'lipase', 'd_dimer', 'ckmb',
        'homocysteine', 'vldl', 'tc_hdl_ratio', 'ldl_hdl_ratio', 'cholesterol', 'triglycerides', 'ldl', 'hdl', 'troponin', 'crp',
        'hemoglobin', 'rbc', 'wbc', 'platelets', 'pcv', 'mcv', 'mch', 'mchc', 'rdw', 'esr',
        'neutrophils', 'lymphocytes', 'eosinophils', 'monocytes', 'basophils', 'tsh', 't3', 't4'
    ]

    ordered_keys = [k for k in param_priority_order if k in MEDICAL_DICTIONARY]
    for k in MEDICAL_DICTIONARY:
        if k not in ordered_keys:
            ordered_keys.append(k)

    has_clinical_context = any(cue in text_lower for cue in _CLINICAL_DOCUMENT_CUES)

    for param_key in ordered_keys:
        info = MEDICAL_DICTIONARY[param_key]
        found = False
        from_manual_direct = False
        detected_val = None
        norm_val = None
        raw_unreadable = None
        line_low_ref = None
        line_high_ref = None
        line_ref_display = None
        line_unit = ''
        line_explicit_status = None
        line_raw_label = None

        # Check if direct value was supplied
        if param_key in direct_values:
            detected_val = direct_values[param_key]
            norm_val = detected_val
            found = True
            from_manual_direct = True

        # Check aliases in direct_values
        if not found:
            for alias in info['aliases']:
                clean_alias = alias.replace(' ', '_').replace('.', '').lower()
                if clean_alias in direct_values:
                    detected_val = direct_values[clean_alias]
                    norm_val = detected_val
                    found = True
                    from_manual_direct = True
                    break

        # Strategy 2: Line-by-line scanning with reference-range isolation, label preservation & unreadable handling
        if not found and lines:
            sorted_aliases = sorted(info['aliases'], key=len, reverse=True)

            for i, line in enumerate(lines):
                l_lower = line.lower().lstrip('%').strip()

                # Ignore guideline interpretation tables (risk classifications, desirable, etc.)
                if any(h in l_lower for h in _GUIDELINE_NOISE_PHRASES):
                    continue

                # Guardrails to prevent cross-parameter contamination
                if param_key == 'hemoglobin' and any(x in l_lower for x in ['hba1c', 'a1c', 'glycated', 'glycosylated']):
                    continue
                if param_key == 'glucose_fasting' and any(x in l_lower for x in ['post prandial', 'ppbs', 'postprandial', 'pp glucose', '2 hr', '2 hrs', '2 hours', 'random']):
                    continue
                if param_key == 'glucose_random' and any(x in l_lower for x in ['fasting', 'post prandial', 'postprandial', 'ppbs', 'hba1c']):
                    continue
                if param_key == 'bilirubin_total' and any(x in l_lower for x in ['direct', 'conjugated', 'indirect']):
                    continue
                if param_key in ('cholesterol', 'hdl', 'ldl', 'vldl', 'triglycerides') and any(r in l_lower for r in ['ratio', 'tc/hdl', 'ldl/hdl', 'ldlc/hdlc', 'non-hdl', 'non hdl']):
                    continue
                if param_key == 'ldl' and 'vldl' in l_lower:
                    continue
                if param_key == 'cholesterol' and any(x in l_lower for x in ['hdl', 'ldl', 'vldl']):
                    continue
                if param_key in ('t3', 't4') and 'tsh' in l_lower and param_key not in l_lower:
                    continue

                l_compact = re.sub(r'\s+', '', l_lower)
                l_alnum = re.sub(r'[^a-z0-9]+', '', l_lower)
                matched_alias = None
                for alias in sorted_aliases:
                    if len(alias) <= 3:
                        if re.search(rf'\b{re.escape(alias)}\b', l_lower):
                            matched_alias = alias
                            break
                    else:
                        alias_clean = re.sub(r'[^a-z0-9]+', '', alias)
                        if alias in l_lower or alias.replace(' ', '') in l_compact or (len(alias_clean) >= 5 and alias_clean in l_alnum):
                            matched_alias = alias
                            break

                if matched_alias:
                    # Preserve explicit printed status label & reference bounds BEFORE scrubbing
                    exp_stat, exp_raw_lbl = _extract_line_status_label(line)
                    extracted_lo, extracted_hi, printed_unit, printed_ref_disp = _extract_line_reference_details(line)

                    # 1. Strip out reference range strings so bounds are never mistaken for result values
                    scrubbed = re.sub(
                        r'\(?\s*(?:ref|reference|normal|biological|standard|bio\.?\s*ref\.?)?\s*'
                        r'(?:range|interval|limits|values?)?[:.]?\s*'
                        r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:[.,][0-9]+)?\s*[-–—~to/]+\s*'
                        r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:[.,][0-9]+)?\s*'
                        r'(?:mg/dl|g/dl|gms%|gm%|u/l|iu/l|ng/ml|pg/ml|mcg/dl|%|mmol/l|umol/l|cells/cumm|/cumm)?\s*\)?',
                        ' ',
                        l_lower,
                    )
                    scrubbed = re.sub(r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:[.,][0-9]+)?\s*[-–—~to/]+\s*(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:[.,][0-9]+)?', ' ', scrubbed)
                    scrubbed = re.sub(
                        r'\(?\s*(?:ref|reference|normal|desirable|optimal)?\.?\s*(?:<=|>=|<|>|≤|≥|upto|up\s*to)\s*[:=]?\s*'
                        r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:[.,][0-9]+)?\s*'
                        r'(?:mg/dl|g/dl|u/l|iu/l|ng/ml|pg/ml|%|umol/l|mmol/l|mg/l|ml/min)?\s*\)?',
                        ' ',
                        scrubbed,
                    )

                    # 2. Scrub parenthetical qualifiers that contain numbers like (25-OH), (2 hrs), (Method: ...)
                    scrubbed = re.sub(r'\(\s*(?:25-?oh|25-?hydroxy|25\(oh\)d)\s*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\(\s*2\s*(?:hrs?|hours?)(?:\s*after\s*meal)?\s*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\(\s*glycated\s*hb\s*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\(\s*total\s*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\(\s*plasma\s*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\(\s*serum\s*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\(\s*haematology\s*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\(\s*method[^)]*\)', ' ', scrubbed)
                    scrubbed = re.sub(r'\b25-?oh\b', ' ', scrubbed)
                    scrubbed = re.sub(r'\b2\s*(?:hrs?|hours?)\b', ' ', scrubbed)
                    scrubbed = re.sub(r'\b10\^[39]\b', ' ', scrubbed)

                    # 3. Look for result value or explicit unreadable marker after the alias position
                    alias_flex_pat = r'[\s._\-]*'.join(re.escape(ch) for ch in re.sub(r'[^a-z0-9]', '', matched_alias))
                    alias_m = re.search(alias_flex_pat, scrubbed) if alias_flex_pat else None
                    if alias_m:
                        after_alias_raw = scrubbed[alias_m.end():]
                    else:
                        alias_pos = scrubbed.find(matched_alias)
                        after_alias_raw = scrubbed[alias_pos + len(matched_alias):] if alias_pos >= 0 else scrubbed

                    # Guard Vitamin D2/D3 and Vitamin B12 subtype digits so "3" or "12" is never parsed as result value
                    if param_key in ('vitamin_d', 'vitamin_b12'):
                        after_alias_raw = re.sub(r'^(?:25-?oh|3|2|12)\b\s*', '', after_alias_raw)

                    unreadable_tok = _extract_unreadable_value_token(after_alias_raw)

                    # Remove leading label/prefix words before matching numeric result, WITHOUT discarding exp_stat
                    after_alias = re.sub(r'^(?:of\s*blood|level|value|plasma|serum|count|test|result)?\s*[:=–\-*.\s]+', '', after_alias_raw)
                    after_alias = re.sub(r'^(?:high|low|normal|abnormal|critical|borderline|elevated|decreased|[hla])\b\s*', '', after_alias)
                    after_alias = re.sub(r'^[.:=–\-*\s]+', '', after_alias)

                    num_match = None if unreadable_tok else re.search(r'([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]+(?:[\.,][0-9]+)?)', after_alias)

                    # Check next 1-2 lines if method subtitle sits between test name and result value
                    combined_line = line
                    combined_line_lower = l_lower
                    matched_line_offset = 0
                    if not num_match and not unreadable_tok and i + 1 < len(lines):
                        for offset in (1, 2):
                            if i + offset >= len(lines):
                                break
                            cand_raw = lines[i + offset]
                            cand_low = cand_raw.lower()
                            if re.match(r'^[a-z][a-z\s()/.-]{3,}[:=]', cand_low):
                                break
                            # Allow stepping past a pure method/specimen line like "(SLS Method)" on offset==1
                            if offset == 1 and not re.search(r'\d', cand_low) and ':' not in cand_low and (cand_low.startswith('(') or any(kw in cand_low for kw in ('method', 'specimen', 'sample', 'serum', 'plasma', 'edta', 'clia', 'elisa', 'photometry', 'calculated'))):
                                continue
                            combined_line = f"{line} {cand_raw}"
                            combined_line_lower = f"{l_lower} {cand_low}"
                            if not exp_stat:
                                exp_stat, exp_raw_lbl = _extract_line_status_label(cand_raw)
                            if extracted_lo is None and extracted_hi is None:
                                extracted_lo, extracted_hi, next_u, printed_ref_disp = _extract_line_reference_details(cand_raw)
                                if not printed_unit and next_u:
                                    printed_unit = next_u
                            cand_scrubbed = re.sub(r'\(?\s*(?:ref|reference|normal|biological)?\.?\s*(?:range|interval)?[:.]?\s*\d+(?:[\.,]\d+)?\s*[-–—~to/]+\s*\d+(?:[\.,]\d+)?\s*\)?', ' ', cand_low)
                            cand_scrubbed = re.sub(r'\b\d+(?:[\.,]\d+)?\s*[-–—~to/]+\s*\d+(?:[\.,]\d+)?\b', ' ', cand_scrubbed)
                            cand_scrubbed = re.sub(r'[<>=≤≥]\s*\d+(?:[\.,]\d+)?', ' ', cand_scrubbed)
                            cand_scrubbed = re.sub(r'\(\s*(?:25-?oh|2\s*hrs?|plasma)\s*\)', ' ', cand_scrubbed)
                            unreadable_tok = _extract_unreadable_value_token(cand_scrubbed)
                            if not unreadable_tok:
                                num_match = re.search(r'^\s*[:=–\-*\s]*([0-9]{1,3}(?:,[0-9]{3})+(?:\.[0-9]+)?|[0-9]+(?:[\.,][0-9]+)?)', cand_scrubbed)
                            if num_match or unreadable_tok:
                                matched_line_offset = offset
                            break

                    if num_match and num_match.group(1):
                        raw_num = num_match.group(1).strip()
                        if ',' in raw_num and '.' not in raw_num:
                            parts = raw_num.split(',')
                            if len(parts) == 2 and len(parts[1]) != 3:
                                raw_num = f"{parts[0]}.{parts[1]}"
                            else:
                                raw_num = raw_num.replace(',', '')
                        else:
                            raw_num = raw_num.replace(',', '')

                        try:
                            raw_val = float(raw_num)
                            allow_zero = info['low_ref'] == 0.0
                            if (raw_val > 0) or (allow_zero and raw_val >= 0):
                                detected_val = raw_val
                                norm_val = _normalize_si_unit(param_key, raw_val, combined_line_lower)
                                line_low_ref = extracted_lo
                                line_high_ref = extracted_hi
                                line_ref_display = printed_ref_disp
                                line_unit = printed_unit or ''
                                line_explicit_status = exp_stat
                                line_raw_label = exp_raw_lbl
                                matched_line_indices.add(i)
                                if matched_line_offset:
                                    matched_line_indices.add(i + matched_line_offset)
                                found = True
                                break
                        except ValueError:
                            pass
                    elif unreadable_tok:
                        raw_unreadable = unreadable_tok
                        line_low_ref = extracted_lo
                        line_high_ref = extracted_hi
                        line_ref_display = printed_ref_disp
                        line_unit = printed_unit or ''
                        line_explicit_status = exp_stat
                        line_raw_label = exp_raw_lbl
                        matched_line_indices.add(i)
                        found = True
                        break

        # Strategy 3: Global regex fallback if line-by-line missed
        if not found and text_lower:
            sorted_aliases = sorted(info['aliases'], key=len, reverse=True)
            for alias in sorted_aliases:
                if len(alias) <= 3:
                    alias_pat = rf'\b{re.escape(alias)}\b'
                else:
                    alias_pat = re.escape(alias)
                pattern = rf'{alias_pat}[^\n]{{0,50}}?([0-9]{{1,3}}(?:,[0-9]{{3}})*(?:\.[0-9]+)?|[0-9]+(?:\.[0-9]+)?)'
                match = re.search(pattern, text_lower)
                if match:
                    line_start = text_lower.rfind('\n', 0, match.start()) + 1
                    line_end = text_lower.find('\n', match.end())
                    if line_end == -1:
                        line_end = len(text_lower)
                    full_snippet = normalized_text[line_start:line_end]
                    match_snippet = full_snippet.lower()
                    if any(h in match_snippet for h in _GUIDELINE_NOISE_PHRASES):
                        continue
                    if param_key == 'hemoglobin' and any(x in match_snippet for x in ['hba1c', 'a1c', 'glycated', 'glycosylated']):
                        continue
                    if param_key == 'glucose_fasting' and any(x in match_snippet for x in ['post prandial', 'ppbs', 'postprandial', 'pp glucose', '2 hr', '2 hrs', 'random']):
                        continue
                    if param_key == 'glucose_random' and any(x in match_snippet for x in ['fasting', 'post prandial', 'postprandial', 'ppbs']):
                        continue
                    if param_key == 'bilirubin_total' and any(x in match_snippet for x in ['direct', 'conjugated', 'indirect']):
                        continue
                    if param_key in ('cholesterol', 'hdl', 'ldl', 'vldl', 'triglycerides') and any(r in match_snippet for r in ['ratio', 'tc/hdl', 'ldl/hdl', 'ldlc/hdlc']):
                        continue
                    if param_key == 'ldl' and 'vldl' in match_snippet:
                        continue
                    if param_key == 'cholesterol' and any(x in match_snippet for x in ['hdl', 'ldl', 'vldl']):
                        continue
                    raw_num = match.group(1).replace(',', '')
                    try:
                        raw_val = float(raw_num)
                        if param_key == 'vitamin_d' and raw_val == 3.0:
                            continue
                        if param_key == 'glucose_pp' and raw_val == 2.0:
                            continue
                        allow_zero = info['low_ref'] == 0.0
                        if (raw_val > 0) or (allow_zero and raw_val >= 0):
                            detected_val = raw_val
                            norm_val = _normalize_si_unit(param_key, raw_val, match_snippet)
                            line_explicit_status, line_raw_label = _extract_line_status_label(full_snippet)
                            line_low_ref, line_high_ref, u_hint, line_ref_display = _extract_line_reference_details(full_snippet)
                            line_unit = u_hint or ''
                            found = True
                            break
                    except ValueError:
                        continue

        if found:
            if from_manual_direct:
                active_low = info['low_ref']
                active_high = info['high_ref']
                active_unit = info['unit']
                active_ref_disp = f"{active_low:g} - {active_high:g}"
            else:
                active_low = line_low_ref
                active_high = line_high_ref
                active_unit = line_unit  # Preserve printed unit; never invent unprinted unit
                active_ref_disp = line_ref_display

            eval_res = _evaluate_biomarker_status(
                detected_val,
                active_low,
                active_high,
                explicit_status=line_explicit_status,
                raw_label=line_raw_label,
                raw_unreadable=raw_unreadable,
                ref_display=active_ref_disp,
            )
            status = eval_res['status']
            flag = eval_res['flag']
            ref_str = eval_res['reference_range']

            if status == 'Low':
                if ref_str != 'Not Provided':
                    advice_en = f"{info['display_name']} is {detected_val if detected_val is not None else raw_unreadable} {active_unit} (marked LOW; reference: {ref_str}). Consult a clinician."
                else:
                    advice_en = f"{info['display_name']} is marked LOW on the report ({detected_val if detected_val is not None else raw_unreadable} {active_unit}). Consult a clinician."
                advice_hi = info.get('low_advice_hi', f"सामान्य सीमा ({ref_str}) से कम।")
                advice_mr = info.get('low_advice_mr', f"संदर्भ मर्यादेपेक्षा ({ref_str}) कमी.")
                if from_manual_direct or active_low is not None:
                    advice_en = f"{info.get('low_advice_en', '')} (Extracted: {detected_val if detected_val is not None else raw_unreadable} {active_unit}, Ref: {ref_str}).".strip()
            elif status == 'High':
                if from_manual_direct or active_high is not None:
                    advice_en = f"{info.get('high_advice_en', '')} (Extracted: {detected_val if detected_val is not None else raw_unreadable} {active_unit}, Ref: {ref_str}).".strip()
                else:
                    advice_en = f"{info['display_name']} is marked HIGH on the report ({detected_val if detected_val is not None else raw_unreadable} {active_unit}). Consult a clinician."
                advice_hi = info.get('high_advice_hi', f"सामान्य सीमा ({ref_str}) से अधिक।")
                advice_mr = info.get('high_advice_mr', f"संदर्भ मर्यादेपेक्षा ({ref_str}) जास्त.")
            elif status in ('Abnormal', 'Positive', 'Reactive'):
                lbl_txt = line_raw_label or status.upper()
                val_txt = f"{detected_val} {active_unit}".strip() if detected_val is not None else (raw_unreadable or 'Unreadable')
                advice_en = f"{info['display_name']} ({val_txt}) is marked {lbl_txt} on the report" + (f" (Ref: {ref_str})." if ref_str != 'Not Provided' else '.')
                advice_hi = f"{info['display_name']} रिपोर्ट में {lbl_txt} (असामान्य) चिह्नित है; डॉक्टर से परामर्श लें।"
                advice_mr = f"{info['display_name']} अहवालात {lbl_txt} (असामान्य) नमूद आहे; डॉक्टरांचा सल्ला घ्या."
            elif status == 'Normal':
                val_txt = f"{detected_val:g} {active_unit}".strip() if detected_val is not None else (raw_unreadable or 'Normal')
                if eval_res['label_source'] == 'report_printed' and ref_str != 'Not Provided':
                    advice_en = f"{info['display_name']} is {val_txt}, lying within your report's reference range ({ref_str}) and marked {line_raw_label or 'NORMAL'}."
                elif eval_res['label_source'] == 'report_printed':
                    advice_en = f"{info['display_name']} is {val_txt} and is marked {line_raw_label or 'NORMAL'} on the original report."
                else:
                    advice_en = f"{info['display_name']} is {val_txt}, which sits safely inside the report reference interval ({ref_str})."
                advice_hi = f"{info['display_name']} ({val_txt}) रिपोर्ट की सामान्य सीमा ({ref_str}) के भीतर सुरक्षित है।"
                advice_mr = f"{info['display_name']} ({val_txt}) अहवालानुसार सामान्य मर्यादेत ({ref_str}) सुरक्षित आहे."
            else:
                advice_en = eval_res['verification_reason'] or 'Manual verification against the original report is recommended.'
                advice_hi = 'इस जांच का मान या संदर्भ सीमा स्पष्ट नहीं है; कृपया मूल रिपोर्ट से सत्यापित करें।'
                advice_mr = 'या चाचणीचे मूल्य किंवा संदर्भ मर्यादा स्पष्ट नाही; कृपया मूळ अहवालावरून खात्री करा.'

            detected_parameters.append({
                'key': param_key,
                'name': info['display_name'],
                'value': detected_val,
                'normalized_value': norm_val,
                'raw_value': raw_unreadable if detected_val is None else (f"{detected_val:g}" if isinstance(detected_val, float) else str(detected_val)),
                'unit': active_unit,
                'category': info.get('category', 'general'),
                'associated_organ': info.get('associated_organ', 'heart'),
                'low_ref': active_low,
                'high_ref': active_high,
                'reference_range': ref_str,
                'status': status,
                'flag': flag,
                'report_label': eval_res['report_label'],
                'label_source': eval_res['label_source'],
                'needs_verification': eval_res['needs_verification'],
                'verification_reason': eval_res['verification_reason'],
                'meaning': {
                    'en': info['meaning_en'],
                    'hi': info['meaning_hi'],
                    'mr': info['meaning_mr']
                },
                'guidance': {
                    'en': advice_en,
                    'hi': advice_hi if isinstance(advice_hi, str) else advice_hi[0],
                    'mr': advice_mr
                }
            })

    # Strategy 4: Dynamic custom manual items passed directly in manual_data
    seen_custom_names = set()
    seen_custom_alnum = set()

    def _register_seen_name(nm):
        nl = (nm or '').strip().lower()
        if not nl:
            return
        seen_custom_names.add(nl)
        base = re.sub(r'\([^)]*\)', '', nl).strip()
        if base:
            seen_custom_names.add(base)
        for cand in (nl, base):
            al = re.sub(r'[^a-z0-9]+', '', cand)
            if al:
                seen_custom_alnum.add(al)

    for p in detected_parameters:
        _register_seen_name(p.get('name'))
        pk = p.get('key')
        if pk:
            _register_seen_name(pk)
        if pk in MEDICAL_DICTIONARY:
            for al in MEDICAL_DICTIONARY[pk].get('aliases', []):
                _register_seen_name(al)

    for cp in custom_manual_items:
        cname = str(cp.get('name', '')).strip()
        cname_alnum = re.sub(r'[^a-z0-9]+', '', re.sub(r'\([^)]*\)', '', cname.lower()))
        if not cname or cname.lower() in seen_custom_names or cname_alnum in seen_custom_alnum:
            continue
        try:
            cval = float(str(cp.get('value')).replace(',', '').strip())
        except Exception:
            continue
        cunit = str(cp.get('unit', '')).strip()
        try:
            clo = float(cp['low_ref']) if str(cp.get('low_ref', '')).strip() != '' else None
        except Exception:
            clo = None
        try:
            chi = float(cp['high_ref']) if str(cp.get('high_ref', '')).strip() != '' else None
        except Exception:
            chi = None
        organ, cat = _infer_organ_for_custom_test(cname)
        ckey = re.sub(r'[^a-z0-9]+', '_', cname.lower()).strip('_') or 'custom_biomarker'
        detected_parameters.append(
            _build_dynamic_param_entry(ckey, cname, cval, cunit, clo, chi, cat, organ)
        )
        _register_seen_name(cname)

    # Strategy 5: Universal Dynamic Row Extractor for unlisted lab rows in pasted/OCR text
    SKIP_META_WORDS = (
        'patient', 'name', 'age', 'sex', 'gender', 'date', 'sample', 'collected', 'received',
        'reported', 'reponed', 'printed', 'printdate', 'page', 'phone', 'mobile', 'tel', 'email',
        'address', 'uhid', 'mrn', 'lab no', 'reg.no', 'reg no', 'regno', 'reg.date', 'reg date',
        'patientid', 'ref by', 'ref.by', 'referred', 'dr.', 'doctor', 'hospital', 'clinic',
        'laboratory', 'test name', 'investigation', 'observed', 'biological', 'reference',
        'method', 'opd', 'ipd', 'pin', 'barcode', 'reg ', 'impression', 'finding', 'comment',
        'note', 'heart rate', 'pr interval', 'qrs duration', 'qt/', 'qtc', 'according to',
        'guideline', 'interpretation', 'risk classification', 'clinical significance', 'status',
        'shop no', 'road', 'cin:', 'desirable', 'borderline', 'very high', 'near optimal',
        'optimal', 'pre-diabetes', 'prediabetes', 'impaired', 'hyperhomocysteinemia',
        'mild ', 'moderate ', 'severe ', 'insufficiency', 'deficiency', 'sufficiency', 'toxicity',
        'differential', 'diferential',
        # Non-medical academic, software, hardware, and billing terms
        'academic', 'semester', 'chapter', 'figure', 'fig.', 'table', 'version', 'module',
        'phase', 'college', 'institute', 'university', 'department', 'project', 'roll no',
        'seat no', 'prn', 'ram', 'rom', 'cpu', 'gpu', 'ssd', 'hdd', 'port', 'http', 'https',
        'isbn', 'issn', 'serial', 'invoice', 'receipt', 'amount', 'discount', 'price', 'gst',
        'subtotal', 'copyright', 'license', 'abstract', 'introduction', 'conclusion',
        'methodology', 'architecture', 'references', 'b.tech', 'b.e.', 'm.tech',
        'localhost', 'qsearch', 'watchlist', 'profile power', 'github', 'vercel', 'render', 'eng in'
    )
    SKIP_LABEL_EXACT = {
        'normal', 'high', 'low', 'abnormal', 'borderline', 'desirable', 'optimal', 'diabetes',
        'pre-diabetes', 'prediabetes', 'male', 'female', 'yrs', 'years', 'reg', 'reg.no', 'age', 'sex',
        'ram', 'rom', 'cpu', 'gpu', 'ssd', 'hdd', 'step', 'part', 'unit', 'item', 'code', 'year',
        'localhost', 'qsearch', 'watchlist', 'communication'
    }
    NON_MEDICAL_UNITS = {
        'gb', 'mb', 'kb', 'tb', 'ghz', 'mhz', 'hz', 'px', 'dpi', 'fps', 'rs', 'inr', 'usd',
        'yrs', 'year', 'years', 'ver', 'v', 'sec', 'mins', 'min', 'hrs', 'hr', 'km', 'cm', 'mm',
        'mg', 'tab', 'tabs', 'tablet', 'tablets', 'cap', 'caps', 'capsule', 'capsules', 'days', 'weeks', 'months'
    }
    PROSE_WORDS = {'is', 'was', 'were', 'are', 'has', 'have', 'had', 'the', 'this', 'that', 'with', 'from', 'into', 'than', 'about', 'after', 'before', 'during'}
    for i, line in enumerate(lines):
        if i in matched_line_indices:
            continue
        l_lower = line.lower().strip()
        if len(l_lower) < 5 or any(w in l_lower for w in SKIP_META_WORDS):
            continue

        row_m = re.match(
            r'^([A-Za-z][A-Za-z0-9\s\-\.\(\)/+]{2,45}?)\s*(?:[:=]|\s+)\s*'
            r'(?:(?:HIGH|LOW|NORMAL|ABNORMAL|CRITICAL|BORDERLINE|\[?[HLA]\]?)\s+)?'
            r'([0-9]+(?:\.[0-9]+)?|\*{2,}|-{2,}|_{2,}|\?{1,}|N/?A|Pending|Unreadable|Illegible|Unclear|[OIl0-9]+[?#@*!]+[A-Za-z0-9?#@*!]*|'
            r'Positive|Reactive|Negative|Non[- ]?Reactive|Present|Absent|Trace|Nil|\+{1,4})'
            r'(?!\s*[-–/]\s*[0-9])\s*([A-Za-z%/^0-9\.\*]{0,18})?(.*)$',
            line.strip(),
            flags=re.IGNORECASE,
        )
        if not row_m:
            continue

        raw_name = row_m.group(1).strip(' :-.\t')
        raw_name_lower = raw_name.lower()
        raw_name_base = re.sub(r'\([^)]*\)', '', raw_name_lower).strip()
        raw_name_alnum = re.sub(r'[^a-z0-9]+', '', raw_name_base or raw_name_lower)
        name_words = raw_name_lower.split()
        has_explicit_delim = bool(re.search(r'[:=]|\s{2,}|\t', line.strip()[:len(row_m.group(1)) + 4]))
        if not has_explicit_delim and any(pw in PROSE_WORDS for pw in name_words):
            continue
        if (
            not raw_name
            or len(raw_name) < 2
            or raw_name_lower in seen_custom_names
            or raw_name_base in seen_custom_names
            or (raw_name_alnum and raw_name_alnum in seen_custom_alnum)
            or raw_name_lower in SKIP_LABEL_EXACT
            or re.search(r'\d+\s*[-–]\s*\d+$', raw_name)
        ):
            continue
        # Ensure label isn't purely generic sentence prose (>6 words)
        if len(name_words) > 6:
            continue

        raw_val_tok = (row_m.group(2) or '').strip()
        dval = None
        dyn_unreadable = None
        qualitative_map = {
            'positive': ('Abnormal', 'POSITIVE'),
            'reactive': ('Abnormal', 'REACTIVE'),
            'present': ('Abnormal', 'PRESENT'),
            'trace': ('Abnormal', 'TRACE'),
            'negative': ('Normal', 'NEGATIVE'),
            'non-reactive': ('Normal', 'NON-REACTIVE'),
            'non reactive': ('Normal', 'NON-REACTIVE'),
            'absent': ('Normal', 'ABSENT'),
            'nil': ('Normal', 'NIL'),
        }
        qual_hit = None
        tok_low = raw_val_tok.lower()
        if tok_low in qualitative_map:
            qual_hit = qualitative_map[tok_low]
        elif re.match(r'^\+{1,4}$', raw_val_tok):
            qual_hit = ('Abnormal', raw_val_tok)

        if qual_hit:
            dyn_unreadable = raw_val_tok
        else:
            try:
                dval = float(raw_val_tok)
            except ValueError:
                dyn_unreadable = raw_val_tok

        is_alias_of_seen_val = False
        if dval is not None:
            for existing_p in detected_parameters:
                ex_val = existing_p.get('value')
                if ex_val is not None and abs(float(ex_val) - float(dval)) < 1e-6:
                    ex_key = existing_p.get('key')
                    ex_aliases = MEDICAL_DICTIONARY.get(ex_key, {}).get('aliases', []) if ex_key else [existing_p.get('name', '').lower()]
                    if any(len(al) >= 3 and re.search(rf'\b{re.escape(al)}\b', raw_name_lower) for al in ex_aliases):
                        is_alias_of_seen_val = True
                        break
        if is_alias_of_seen_val:
            continue

        dunit = (row_m.group(3) or '').strip()
        if re.match(r'^[\d\.\-\–/*]+$', dunit):
            dunit = ''
        if dunit.lower() in NON_MEDICAL_UNITS:
            continue
        if dunit.lower() in ('normal', 'high', 'low', 'abnormal', 'positive', 'reactive', 'negative'):
            # If the regex placed the status word into group 3 (right after value), keep unit blank and include in tail
            tail_raw = f"{dunit} {row_m.group(4) or ''}"
            dunit = ''
        else:
            tail_raw = row_m.group(4) or ''

        lo_ref, hi_ref, unit_hint, ref_disp = _extract_line_reference_details(f"{dunit} {tail_raw}")
        if not dunit and unit_hint:
            dunit = unit_hint
        if hi_ref is not None and hi_ref >= 1900 and not unit_hint:
            lo_ref, hi_ref, ref_disp = None, None, None

        exp_status, raw_label = _extract_line_status_label(line)
        if qual_hit and not exp_status:
            exp_status, raw_label = qual_hit

        # Require a clinical unit, validated biological reference bounds, explicit clinical status, or unreadable marker with clinical context
        if not (dunit or lo_ref is not None or hi_ref is not None or exp_status or qual_hit or (dyn_unreadable and has_clinical_context)):
            continue
        if dunit == '%' and not (lo_ref is not None or hi_ref is not None or exp_status or has_clinical_context):
            continue

        # Qualitative results preserve textual result & report status cleanly without needing numeric verification
        pass_unreadable = None if qual_hit else dyn_unreadable
        entry = _build_dynamic_param_entry(
            re.sub(r'[^a-z0-9]+', '_', raw_name.lower()).strip('_') or f'param_{i}',
            raw_name,
            dval,
            dunit,
            lo_ref,
            hi_ref,
            *_infer_organ_for_custom_test(raw_name)[::-1],  # (category, organ)
            explicit_status=exp_status,
            raw_label=raw_label,
            ref_display=ref_disp,
            raw_unreadable=pass_unreadable,
        )
        if qual_hit:
            entry['raw_value'] = qual_hit[1]
            entry['needs_verification'] = False
            entry['verification_reason'] = None
        detected_parameters.append(entry)
        _register_seen_name(raw_name)

    # Generate Multilingual Summaries
    abnormal_count = sum(1 for p in detected_parameters if p['status'] in ('High', 'Low', 'Abnormal', 'Positive', 'Reactive'))
    verification_count = sum(1 for p in detected_parameters if p.get('needs_verification') or p['status'] == 'Verification Needed')
    normal_count = len(detected_parameters) - abnormal_count - verification_count

    if detected_parameters:
        summary_en = (
            f"Extracted {len(detected_parameters)} laboratory test result(s): "
            f"{normal_count} normal, {abnormal_count} outside range/flagged, "
            f"and {verification_count} needing manual verification."
        )
        summary_hi = (
            f"रिपोर्ट से कुल {len(detected_parameters)} जांच परिणाम पढ़े गए: "
            f"{normal_count} सामान्य, {abnormal_count} असामान्य (High/Low/Abnormal), "
            f"और {verification_count} सत्यापन हेतु चिह्नित।"
        )
        summary_mr = (
            f"अहवालातून एकूण {len(detected_parameters)} तपासणी घटक वाचले गेले: "
            f"{normal_count} सामान्य, {abnormal_count} असामान्य (High/Low/Abnormal), "
            f"आणि {verification_count} पडताळणीसाठी चिन्हांकित."
        )
    else:
        summary_en = (
            "No standardized biomarker values could be extracted from the file text. "
            "Please ensure the document is clear, or paste your lab report text / enter values directly."
        )
        summary_hi = (
            "अपलोड की गई फ़ाइल से कोई स्पष्ट मापदंड नहीं मिला। कृपया टेक्स्ट पेस्ट करें या मैन्युअल रूप से दर्ज करें।"
        )
        summary_mr = (
            "अपलोड केलेल्या फाईलमधून तपासणी घटक स्पष्ट वाचता आले नाहीत. कृपया रिपोर्ट मजकूर पेस्ट करा किंवा मॅन्युअल नोंद करा."
        )

    multilingual_summary = {
        'en': summary_en,
        'hi': summary_hi,
        'mr': summary_mr,
        'normal_count': normal_count,
        'abnormal_count': abnormal_count,
        'verification_count': verification_count,
        'total_count': len(detected_parameters)
    }

    return detected_parameters, multilingual_summary


def extract_important_report_points(raw_text):
    """
    Extracts all clinically relevant impressions, notes, comments, smear findings,
    microscopy findings, and qualitative points from written medical/lab reports
    so important remarks are never silently dropped.
    """
    if not raw_text:
        return []
    points = []
    seen = set()
    cue_prefixes = (
        'impression', 'conclusion', 'interpretation', 'comment', 'note', 'report note',
        'advice', 'recommendation', 'clinical significance', 'remarks', 'remark',
        'rbc morphology', 'wbc morphology', 'platelets on smear', 'peripheral smear',
        'microscopy', 'culture', 'finding', 'summary', 'critical', 'alert'
    )
    qual_cues = (
        'positive', 'reactive', 'abnormal', 'elevated', 'decreased', 'deficiency',
        'insufficiency', 'infection', 'anemia', 'thrombocytopenia', 'leukocytosis',
        'microcytic', 'macrocytic', 'hypochromic', 'anisocytosis', 'present', 'seen'
    )
    for raw_ln in raw_text.splitlines():
        ln = re.sub(r'\s+', ' ', raw_ln).strip(' -•\t')
        if len(ln) < 10 or len(ln) > 300:
            continue
        low = ln.lower()
        # Skip header/demographics/page numbers
        if any(skip in low for skip in ('page ', 'reg.date', 'printed on', 'patient name', 'uhid', 'barcode', 'sample collected')):
            continue
        has_prefix = any(low.startswith(p) or f"{p}:" in low or f"{p} :" in low for p in cue_prefixes)
        has_qual = any(re.search(rf'\b{q}\b', low) for q in qual_cues)
        looks_like_numeric_table_row = bool(re.search(_LAB_UNIT_PATTERN, low, flags=re.IGNORECASE) and re.search(r'\d', low))
        if has_prefix or (has_qual and not looks_like_numeric_table_row):
            clean_pt = re.sub(r'^(?:report\s+note|impression|conclusion|interpretation|comment|remarks?)\s*:\s*', '', ln, flags=re.IGNORECASE).strip()
            norm = re.sub(r'[^a-z0-9]+', ' ', clean_pt.lower()).strip()
            if clean_pt and norm and norm not in seen:
                seen.add(norm)
                points.append(ln if has_prefix else clean_pt)
                if len(points) >= 15:
                    break
    return points
