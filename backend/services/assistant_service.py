import io
import re

# Emergency keywords across English, Hindi, and Marathi
EMERGENCY_TRIGGERS = [
    # English
    'chest pain', 'heart attack', 'cannot breathe', 'difficulty breathing', 'shortness of breath',
    'severe bleeding', 'unconscious', 'passed out', 'stroke', 'face drooping', 'arm weakness',
    'slurred speech', 'snake bite', 'poison', 'convulsion', 'seizure', 'severe trauma',
    # Hindi
    'सीने में दर्द', 'दिल का दौरा', 'सांस नहीं आ रही', 'बेहोश', 'खून बह रहा', 'सांस लेने में दिक्कत',
    'लकवा', 'स्ट्रोक', 'सांप ने काट लिया', 'जहर', 'दौरा पड़ना',
    # Marathi
    'छातीत दुखणे', 'छातीत दुखत', 'हृदयाचा झटका', 'श्वास घेता येत नाही', 'दम लागणे', 'बेशुद्ध', 'रक्तस्त्राव',
    'पक्षाघात', 'तोंडाचा पक्षाघात', 'सर्पदंश', 'साप चावला', 'विषबाधा', 'फिट येणे',
    'chhati dukh', 'chhatit dukh', 'seene mein dard'
]

PRESCRIPTION_KEYWORDS = [
    'medicine for', 'tablet for', 'pill for', 'capsule for', 'syrup for', 'dose of',
    'dosage of', 'which antibiotic', 'prescribe',
    'दवा बताओ', 'दवाई बताओ', 'गोली कौन सी लूं', 'टेबलेट बताओ',
    'कोणती गोळी घेऊ', 'औषध सांगा', 'औषध लिहून द्या', 'गोळी सुचवा'
]

REMEDY_INTENT_MARKERS = [
    'home remed', 'natural remed', 'remedy', 'remedies', 'gharelu', 'nuskhe', 'upay',
    'घरगुती', 'घरेलू', 'उपाय', 'नुस्खे'
]

# Structured home remedies knowledge base for common minor ailments (EN / HI / MR).
# Each item includes actionable remedies, recommended trial duration before seeing a doctor,
# and specific red-flag warning signs requiring medical evaluation.
HOME_REMEDIES_DB = [
    {
        'id': 'cough',
        'keywords': [
            'cough', 'coughs', 'coughing', 'dry cough', 'wet cough', 'khansi', 'khokla', 'khokli',
            'phlegm', 'chest congestion',
            'खांसी', 'खांसि', 'सूखी खांसी', 'बलगम', 'कफ', 'खोकला', 'खोकल्या', 'खोकल', 'खोखला', 'कोरडा खोकला', 'कफ साचणे'
        ],
        'specialist': 'Pulmonologist',
        'content': {
            'en': {
                'title': 'Cough & Throat Irritation',
                'remedies': [
                    'Take 1 teaspoon of honey mixed with a few drops of fresh ginger juice or lukewarm water (1–2 times daily).',
                    'Do warm saltwater gargles twice a day to soothe throat irritation.',
                    'Inhale warm steam (plain water or a pinch of carom seeds/ajwain) for 5–10 minutes to loosen mucus.',
                    'Sip warm tulsi-ginger tea or turmeric milk at bedtime and stay hydrated.',
                    'Keep your head slightly elevated with an extra pillow while sleeping.'
                ],
                'duration_days': '3 to 5 days',
                'duration_guidance': 'Follow these home remedies consistently for 3 to 5 days. If the cough does not improve by day 5, visit a doctor.',
                'doctor_signs': [
                    'High fever above 101°F (38.5°C) or chills',
                    'Coughing up blood, pink/rust-colored, or thick dark green mucus',
                    'Wheezing, whistling sound while breathing, chest pain, or shortness of breath',
                    'Cough lasting longer than 5–7 days or getting worse at night'
                ],
                'safety_note': 'Do not give honey to infants under 1 year of age.',
                'cta': 'Consult Pulmonologist / Doctor'
            },
            'hi': {
                'title': 'खांसी और गले की खराश',
                'remedies': [
                    '1 चम्मच शहद में ताजे अदरक के रस की कुछ बूंदें मिलाकर या गुनगुने पानी के साथ दिन में 1–2 बार लें।',
                    'गले को आराम देने के लिए दिन में दो बार गुनगुने नमक वाले पानी से गरारे करें।',
                    'बलगम ढीला करने के लिए 5–10 मिनट तक गर्म पानी (या अजवाइन डालकर) की भाप लें।',
                    'तुलसी-अदरक की गर्म चाय या रात को हल्दी वाला गुनगुना दूध पिएं और भरपूर पानी पिएं।',
                    'सोते समय सिर के नीचे एक अतिरिक्त तकिया रखकर सिर थोड़ा ऊंचा रखें।'
                ],
                'duration_days': '3 से 5 दिन',
                'duration_guidance': 'ये घरेलू उपाय लगातार 3 से 5 दिन तक करें। यदि 5 दिन में खांसी ठीक न हो, तो डॉक्टर को जरूर दिखाएं।',
                'doctor_signs': [
                    '101°F (38.5°C) से अधिक तेज बुखार या कंपकंपी',
                    'खांसी में खून आना या बहुत गाढ़ा हरा/जंग जैसा बलगम निकलना',
                    'सांस लेते समय घरघराहट (सीटी जैसी आवाज), सीने में दर्द या सांस फूलना',
                    'खांसी 5–7 दिन से अधिक बनी रहना या लगातार बढ़ते जाना'
                ],
                'safety_note': '1 वर्ष से कम उम्र के बच्चों को शहद बिल्कुल न दें।',
                'cta': 'डॉक्टर से परामर्श लें'
            },
            'mr': {
                'title': 'खोकला आणि घशातील खवखव',
                'remedies': [
                    '१ चमचा मधात आल्याच्या ताज्या रसाचे काही थेंब मिसळून किंवा कोमट पाण्यासोबत दिवसातून १–२ वेळा घ्या.',
                    'घशाला आराम मिळण्यासाठी दिवसातून दोन वेळा कोमट मीठाच्या पाण्याने गुळण्या करा.',
                    'साचलेला कफ मोकळा होण्यासाठी ५–१० मिनिटे गरम पाण्याची (किंवा ओवा टाकून) वाफ घ्या.',
                    'तुळस-आल्याचा गरम काढा किंवा रात्री झोपताना कोमट हळदीचे दूध घ्या आणि भरपूर पाणी प्या.',
                    'झोपताना डोक्याखाली अतिरिक्त उशी घेऊन डोके थोडे उंच ठेवा.'
                ],
                'duration_days': '३ ते ५ दिवस',
                'duration_guidance': 'हे घरगुती उपाय नियमितपणे ३ ते ५ दिवस करा. ५ दिवसांत खोकला कमी न झाल्यास डॉक्टरांकडे जा.',
                'doctor_signs': [
                    '१०१°F (३८.५°C) पेक्षा जास्त ताप येणे किंवा थंडी वाजणे',
                    'खोकल्यातून रक्त पडणे किंवा घट्ट हिरवट/गडद कफ येणे',
                    'श्वास घेताना घरघर आवाज येणे, छातीत दुखणे किंवा दम लागणे',
                    'खोकला ५–७ दिवसांपेक्षा जास्त काळ टिकून राहणे किंवा वाढत जाणे'
                ],
                'safety_note': '१ वर्षापेक्षा लहान बाळाला मध अजिबात देऊ नका.',
                'cta': 'तज्ज्ञ डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'cold_sore_throat',
        'keywords': [
            'cold', 'colds', 'common cold', 'runny nose', 'blocked nose', 'stuffy nose', 'sore throat',
            'throat pain', 'throat', 'sneezing', 'sneezes', 'sardi', 'zukam', 'jukam', 'jukham', 'gala dard',
            'padse', 'padasa', 'ghasa', 'ghashat', 'khavkhav', 'shinka',
            'सर्दी', 'जुकाम', 'नाक बंद', 'गले में दर्द', 'गले में खराश', 'गले', 'गला',
            'सर्दी पडसे', 'पडसे', 'पडसं', 'घसा', 'घशात', 'घसा दुखणे', 'खवखव', 'नाक चोंदणे', 'शिंका'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Common Cold, Blocked Nose & Sore Throat',
                'remedies': [
                    'Gargle with warm salt water (1/2 tsp salt in a glass of warm water) 2–3 times daily.',
                    'Inhale steam twice a day to clear blocked nasal passages and sinus pressure.',
                    'Drink warm soups, herbal ginger-tulsi kadha, or warm water throughout the day.',
                    'Rest well and avoid iced drinks, dusty rooms, and cigarette smoke.'
                ],
                'duration_days': '3 to 4 days',
                'duration_guidance': 'Follow these remedies for 3 to 4 days. If symptoms worsen or do not settle after 4–5 days, visit a doctor.',
                'doctor_signs': [
                    'High fever or severe earache / facial sinus pain',
                    'White patches or pus visible on tonsils, or severe pain while swallowing',
                    'Shortness of breath or wheezing',
                    'Symptoms worsening after day 4 or continuing past 7 days'
                ],
                'safety_note': 'Stay hydrated with warm fluids; use saline nasal drops for safe nasal relief.',
                'cta': 'Book General Physician'
            },
            'hi': {
                'title': 'सर्दी-जुकाम, बंद नाक और गले में खराश',
                'remedies': [
                    'एक गिलास गुनगुने पानी में आधा चम्मच नमक मिलाकर दिन में 2–3 बार गरारे करें।',
                    'बंद नाक खोलने के लिए दिन में 2 बार गर्म पानी की भाप लें।',
                    'दिन भर गर्म सूप, अदरक-तुलसी का काढ़ा या गुनगुना पानी पीते रहें।',
                    'पूरी नींद व आराम लें और ठंडे पेय पदार्थों व धूल-धुएं से दूर रहें।'
                ],
                'duration_days': '3 से 4 दिन',
                'duration_guidance': 'इन उपायों को 3 से 4 दिन तक अपनाएं। यदि 4–5 दिन बाद भी आराम न मिले या लक्षण बढ़ें, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'तेज बुखार या कान व चेहरे (साइनस) में तेज दर्द',
                    'टॉन्सिल्स पर सफेद धब्बे दिखना या निगलने में बहुत कठिनाई होना',
                    'सांस फूलना या सीने में जकड़न महसूस होना',
                    '4 दिन बाद भी सुधार न होना या लक्षण 7 दिन से अधिक चलना'
                ],
                'safety_note': 'गुनगुने तरल पदार्थ पीते रहें; बंद नाक के लिए सेलाइन नेजल ड्रॉप्स सुरक्षित हैं।',
                'cta': 'जनरल फिजिशियन से मिलें'
            },
            'mr': {
                'title': 'सर्दी, नाक चोंदणे आणि घसा दुखणे',
                'remedies': [
                    'एक ग्लास कोमट पाण्यात अर्धा चमचा मीठ घालून दिवसातून २–३ वेळा गुळण्या करा.',
                    'चोंदलेले नाक मोकळे करण्यासाठी दिवसातून २ वेळा गरम पाण्याची वाफ घ्या.',
                    'दिवसभर गरम सूप, आले-तुळशीचा काढा किंवा कोमट पाणी प्या.',
                    'पुरेशी विश्रांती घ्या आणि थंड पेये, धूळ व धुरापासून दूर राहा.'
                ],
                'duration_days': '३ ते ४ दिवस',
                'duration_guidance': 'हे उपाय ३ ते ४ दिवस करा. ४–५ दिवसांनंतरही आराम न मिळाल्यास किंवा त्रास वाढल्यास डॉक्टरांना भेटा.',
                'doctor_signs': [
                    'तीव्र ताप येणे किंवा कानात / चेहऱ्यावर (सायनस) जास्त दुखणे',
                    'घशातील टॉन्सिल्सवर पांढरे ठिपके दिसणे किंवा गिळताना खूप त्रास होणे',
                    'दम लागणे किंवा छातीत जड वाटणे',
                    '४ दिवसांनंतर त्रास वाढणे किंवा ७ दिवसांपेक्षा जास्त दिवस टिकणे'
                ],
                'safety_note': 'भरपूर कोमट पाणी प्या; नाक मोकळे करण्यासाठी साधे सलाईन ड्रॉप्स सुरक्षित असतात.',
                'cta': 'डॉक्टरांची अपॉइंटमेंट घ्या'
            }
        }
    },
    {
        'id': 'fever',
        'keywords': [
            'fever', 'fevers', 'feverish', 'mild fever', 'high temperature', 'bukhar', 'bhukar', 'tap', 'taap', 'viral fever', 'chills',
            'बुखार', 'हल्का बुखार', 'ताप', 'तापा', 'थंडी वाजून ताप'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Mild Fever Care',
                'remedies': [
                    'Apply a lukewarm/tepid wet cloth sponge on the forehead, wrists, and calves (avoid ice-cold water).',
                    'Drink plenty of fluids — plain water, ORS, coconut water, or clear vegetable/dal soup — to prevent dehydration.',
                    'Wear light, breathable cotton clothes and rest in a comfortable, airy room.',
                    'Eat easily digestible warm foods such as soft khichdi or porridge.'
                ],
                'duration_days': '2 to 3 days',
                'duration_guidance': 'Monitor temperature and follow supportive care for 2 to 3 days. If fever does not subside by day 3, visit a doctor for testing.',
                'doctor_signs': [
                    'Fever rising above 102°F (38.9°C) or failing to drop after 2–3 days',
                    'Severe headache, stiff neck, skin rash, or pain behind the eyes',
                    'Repeated vomiting, extreme weakness, confusion, or inability to keep fluids down',
                    'Chills/shivering episodes (needs blood tests for dengue, malaria, or typhoid)'
                ],
                'safety_note': 'Avoid self-medicating with antibiotics or wrapping a feverish person in heavy blankets.',
                'cta': 'Book General Physician'
            },
            'hi': {
                'title': 'हल्के बुखार की घरेलू देखभाल',
                'remedies': [
                    'माथे, कलाई और पैरों पर ताजे/गुनगुने पानी की गीली पट्टी रखें (बहुत ठंडे या बर्फ के पानी से बचें)।',
                    'निर्जलीकरण (Dehydration) से बचने के लिए पानी, ORS घोल, नारियल पानी या पतला सूप खूब पिएं।',
                    'हल्के सूती कपड़े पहनें और हवादार कमरे में पूरा आराम करें।',
                    'आसानी से पचने वाला हल्का भोजन जैसे मूंग दाल की खिचड़ी या दलिया लें।'
                ],
                'duration_days': '2 से 3 दिन',
                'duration_guidance': 'तापमान की जांच करते हुए 2 से 3 दिन तक यह देखभाल करें। यदि 3 दिन में बुखार न उतरे, तो डॉक्टर से जांच कराएं।',
                'doctor_signs': [
                    'बुखार 102°F (38.9°C) से अधिक होना या 3 दिन बाद भी बना रहना',
                    'तेज सिरदर्द, गर्दन में अकड़न, शरीर पर लाल दाने या आंखों के पीछे दर्द',
                    'बार-बार उल्टी, अत्यधिक कमजोरी, चक्कर या पानी भी न पच पाना',
                    'कंपकंपी के साथ बुखार आना (डेंगू, मलेरिया या टाइफाइड जांच जरूरी)'
                ],
                'safety_note': 'बिना डॉक्टर की सलाह के एंटीबायोटिक न लें और मरीज को भारी कंबल में न लपेटें।',
                'cta': 'डॉक्टर से परामर्श लें'
            },
            'mr': {
                'title': 'सौम्य तापावरील घरगुती काळजी',
                'remedies': [
                    'कपाळ, हात आणि पायांवर साध्या/कोमट पाण्याच्या ओल्या पट्ट्या ठेवा (अतिथंड किंवा बर्फाचे पाणी टाळा).',
                    'शरीरातील पाणी कमी होऊ नये म्हणून साधं पाणी, ORS, नारळपाणी किंवा ताजे सूप भरपूर प्या.',
                    'सैल सुती कपडे घाला आणि हवेशीर खोलीत पूर्ण विश्रांती घ्या.',
                    'पचायला हलका आहार जसे की मऊ मूग डाळीची खिचडी किंवा पेज घ्या.'
                ],
                'duration_days': '२ ते ३ दिवस',
                'duration_guidance': 'तापाची नोंद ठेवून २ ते ३ दिवस ही काळजी घ्या. ३ दिवसांत ताप न उतरल्यास डॉक्टरांकडून तपासणी करून घ्या.',
                'doctor_signs': [
                    'ताप १०२°F (३८.९°C) पेक्षा जास्त जाणे किंवा ३ दिवसांनंतरही न उतरणे',
                    'तीव्र डोकेदुखी, मान ताठ होणे, अंगावर पुरळ येणे किंवा डोळ्यांमागे दुखणे',
                    'सतत उलट्या होणे, खूप अशक्तपणा, गोंधळ किंवा पाणीही न टिकणे',
                    'थंडी वाजून किंवा हुडहुडी भरून ताप येणे (डेंग्यू, मलेरिया, टायफॉइड तपासणीसाठी)'
                ],
                'safety_note': 'डॉक्टरांच्या सल्ल्याशिवाय अँटीबायोटिक्स घेऊ नका आणि ताप असताना जड पांघरूण घेऊ नका.',
                'cta': 'जनरल फिजिशियन शोधा'
            }
        }
    },
    {
        'id': 'headache',
        'keywords': [
            'headache', 'headaches', 'migraine', 'migraines', 'head pain', 'sir dard', 'sar dard', 'doke dukhi',
            'dok dukhat', 'doka dukhat', 'doke dukhat', 'dok dukht', 'kapal dukhat',
            'सिर दर्द', 'सिरदर्द', 'माइग्रेन', 'डोकेदुखी', 'डोके दुखणे', 'डोकं दुख', 'डोक दुख', 'डोके दुख', 'अर्धशिशी'
        ],
        'specialist': 'Neurologist',
        'content': {
            'en': {
                'title': 'Headache & Eye Strain Relief',
                'remedies': [
                    'Rest in a quiet, dimly lit room away from mobile and TV screens for 30–60 minutes.',
                    'Drink 2 glasses of plain water slowly — mild dehydration is a frequent headache trigger.',
                    'Place a cool damp cloth on your forehead (or a warm compress on neck/shoulders for tension tightness).',
                    'Sip mild ginger or peppermint herbal tea and gently relax tight jaw and neck muscles.'
                ],
                'duration_days': '1 to 2 days',
                'duration_guidance': 'Follow rest and hydration remedies for 1 to 2 days. If headaches persist beyond 2 days or keep returning frequently, consult a doctor.',
                'doctor_signs': [
                    'Sudden, explosive "worst headache of life"',
                    'Headache accompanied by high fever, stiff neck, or confusion',
                    'Blurred/double vision, numbness, limb weakness, or slurred speech',
                    'Headache starting after a head fall/injury or worsening every morning'
                ],
                'safety_note': 'Avoid skipping meals or staring continuously at bright screens.',
                'cta': 'Consult Doctor / Neurologist'
            },
            'hi': {
                'title': 'सिरदर्द और तनाव से राहत के उपाय',
                'remedies': [
                    'मोबाइल व टीवी स्क्रीन से दूर एक शांत और कम रोशनी वाले कमरे में 30–60 मिनट आराम करें।',
                    'धीरे-धीरे 2 गिलास सादा पानी पिएं — पानी की कमी अक्सर सिरदर्द का कारण होती है।',
                    'माथे पर ठंडी पट्टी रखें (या गर्दन में खिंचाव हो तो गर्दन/कंधों पर हल्की गर्म सिकाई करें)।',
                    'अदरक या पुदीने की हल्की गर्म चाय पिएं और गर्दन को आराम दें।'
                ],
                'duration_days': '1 से 2 दिन',
                'duration_guidance': 'यह देखभाल 1 से 2 दिन तक करें। यदि सिरदर्द 2 दिन में कम न हो या बार-बार होता रहे, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'अचानक बहुत तेज असहनीय सिरदर्द शुरू होना',
                    'सिरदर्द के साथ तेज बुखार, गर्दन में अकड़न या भ्रम की स्थिति',
                    'धुंधला दिखना, हाथ-पैर में कमजोरी/सुन्नपन या बोलने में लड़खड़ाहट',
                    'सिर में चोट लगने के बाद सिरदर्द होना या सुबह उठते ही दर्द बढ़ना'
                ],
                'safety_note': 'भोजन समय पर लें और लगातार स्क्रीन देखने के बीच नियमित ब्रेक लें।',
                'cta': 'डॉक्टर से सलाह लें'
            },
            'mr': {
                'title': 'डोकेदुखी आणि ताणावरील घरगुती उपाय',
                'remedies': [
                    'मोबाईल व टीव्ही स्क्रीनपासून दूर शांत आणि कमी प्रकाशाच्या खोलीत ३०–६० मिनिटे विश्रांती घ्या.',
                    'हळूहळू २ ग्लास साधं पाणी प्या — शरीरातील पाण्याच्या कमतरतेमुळेही डोके दुखते.',
                    'कपाळावर थंड पाण्याची पट्टी ठेवा (मान ताठ असल्यास मानेवर/खांद्यावर कोमट शेक घ्या).',
                    'आल्याचा किंवा पुदिन्याचा सौम्य काढा प्या आणि मान-खांदे सैल सोडा.'
                ],
                'duration_days': '१ ते २ दिवस',
                'duration_guidance': 'हा उपाय १ ते २ दिवस करा. २ दिवसांत डोकेदुखी कमी न झाल्यास किंवा वारंवार होत असल्यास डॉक्टरांचा सल्ला घ्या.',
                'doctor_signs': [
                    'अचानक खूप तीव्र आणि असह्य डोकेदुखी सुरू होणे',
                    'डोकेदुखीसोबत जास्त ताप, मान ताठ होणे किंवा चक्कर येणे',
                    'धूसर दिसणे, हात-पाय बधीर/कमकुवत होणे किंवा बोलताना अडखळणे',
                    'डोक्याला मार लागल्यानंतर दुखणे किंवा सकाळी उठल्यावर वेदना वाढणे'
                ],
                'safety_note': 'जेवणाच्या वेळा चुकवू नका आणि स्क्रीन पाहताना दर २० मिनिटांनी डोळ्यांना आराम द्या.',
                'cta': 'तज्ज्ञ डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'acidity',
        'keywords': [
            'acidity', 'acid reflux', 'acid', 'gas', 'gases', 'gassy', 'bloating', 'bloated', 'heartburn', 'indigestion', 'burping', 'sour burps',
            'pitta', 'pitt', 'ambt dhekar', 'amvat', 'chhatit jaljal', 'seene mein jalan',
            'पित्त', 'पित्ता', 'एसिडिटी', 'गैस', 'गॅस', 'अपच', 'सीने में जलन', 'खट्टी डकार',
            'ऍसिडिटी', 'ॲसिडिटी', 'अ‍ॅसिडिटी', 'अॅसिडिटी', 'गॅसेस', 'पोट फुगणे', 'अपचन', 'छातीत जळजळ', 'आंबट ढेकर'
        ],
        'specialist': 'Gastroenterologist',
        'content': {
            'en': {
                'title': 'Acidity, Gas & Indigestion Relief',
                'remedies': [
                    'Sip cool water or plain buttermilk (chaas) with a pinch of roasted cumin powder (jeera).',
                    'Chew 1/2 teaspoon of fennel seeds (saunf) slowly after meals to ease gas and bloating.',
                    'Eat smaller, lighter meals and stay upright or walk slowly for 45–60 minutes after eating.',
                    'Avoid spicy, deep-fried foods, carbonated drinks, and tea/coffee on an empty stomach.'
                ],
                'duration_days': '2 to 3 days',
                'duration_guidance': 'Follow these dietary remedies for 2 to 3 days. If acidity keeps returning past 3–4 days, visit a doctor.',
                'doctor_signs': [
                    'Squeezing chest pain, sweating, or pain spreading to arm/jaw (call 108 immediately to rule out heart trouble)',
                    'Difficulty swallowing food or frequent vomiting',
                    'Black tarry stools or vomiting blood/coffee-ground material',
                    'Unexplained weight loss or daily acidity lasting over 1 week'
                ],
                'safety_note': 'Wait at least 2 hours after dinner before lying down to sleep.',
                'cta': 'Consult Gastroenterologist'
            },
            'hi': {
                'title': 'एसिडिटी, गैस और अपच से राहत',
                'remedies': [
                    'भुना जीरा डालकर ठंडा छाछ (मट्ठा) पिएं या घूंट-घूंट करके ठंडा पानी पिएं।',
                    'गैस और भारीपन कम करने के लिए भोजन के बाद आधा चम्मच सौंफ धीरे-धीरे चबाएं।',
                    'एक बार में ज्यादा खाने के बजाय हल्का भोजन करें और खाने के बाद 45–60 मिनट सीधे बैठें या टहलें।',
                    'तला-भुना, ज्यादा मिर्च-मसाला, कोल्ड ड्रिंक्स और खाली पेट चाय/कॉफी से बचें।'
                ],
                'duration_days': '2 से 3 दिन',
                'duration_guidance': 'ये घरेलू और आहार नियम 2 से 3 दिन अपनाएं। यदि 3–4 दिन में आराम न मिले, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'सीने में तेज दबाव, पसीना आना या बांह/जबड़े में दर्द (हृदय जांच हेतु तुरंत 108 पर कॉल करें)',
                    'भोजन निगलने में कठिनाई या लगातार उल्टी होना',
                    'काला मल आना या उल्टी में खून दिखना',
                    'बिना कारण वजन घटना या 1 सप्ताह से अधिक रोज एसिडिटी रहना'
                ],
                'safety_note': 'रात का खाना सोने से कम से कम 2 घंटे पहले खाएं।',
                'cta': 'गैस्ट्रो डॉक्टर से मिलें'
            },
            'mr': {
                'title': 'अ‍ॅसिडिटी (पित्त), गॅसेस आणि अपचनावर उपाय',
                'remedies': [
                    'भाजलेले जिरे टाकून थंड ताक किंवा थोडे थंड पाणी घोट-घोट प्या.',
                    'गॅसेस आणि पोट जड होणे कमी करण्यासाठी जेवणानंतर अर्धा चमचा बडीशेप हळूहळू चावून खा.',
                    'एकदम जास्त खाण्याऐवजी थोडे थोडे हलके जेवण घ्या आणि जेवणानंतर ४५–६० मिनिटे बसून राहा किंवा हळू चाला.',
                    'तेलकट, तिखट पदार्थ, सोडा पेये आणि उपाशीपोटी चहा/कॉफी घेणे टाळा.'
                ],
                'duration_days': '२ ते ३ दिवस',
                'duration_guidance': 'हे उपाय २ ते ३ दिवस करा. ३–४ दिवसांत पित्त कमी न झाल्यास डॉक्टरांचा सल्ला घ्या.',
                'doctor_signs': [
                    'छातीत जड दाब, घाम येणे किंवा हात/जबड्यात वेदना पसरणे (तातडीने १०८ वर संपर्क साधा)',
                    'अन्न गिळताना त्रास होणे किंवा वारंवार उलट्या होणे',
                    'काळ्या रंगाची शौचास होणे किंवा उलटीत रक्त दिसणे',
                    'वजन कमी होणे किंवा आठवड्यापेक्षा जास्त दिवस रोज जळजळ होणे'
                ],
                'safety_note': 'रात्रीच्या जेवणानंतर झोपण्यापूर्वी किमान २ तासांचे अंतर ठेवा.',
                'cta': 'गॅस्ट्रो तज्ज्ञांची भेट घ्या'
            }
        }
    },
    {
        'id': 'diarrhea',
        'keywords': [
            'diarrhea', 'diarrhoea', 'loose motion', 'loose motions', 'watery stool', 'upset stomach',
            'julab', 'jhulab', 'pot bigad', 'dast',
            'दस्त', 'लूज मोशन', 'लूस मोशन', 'पेचिश', 'डिहाइड्रेशन',
            'जुलाब', 'जुलाबा', 'पातळ शौच', 'अतिसार', 'डिहायड्रेशन'
        ],
        'specialist': 'Gastroenterologist',
        'content': {
            'en': {
                'title': 'Loose Motions & Hydration Care',
                'remedies': [
                    'Drink ORS (Oral Rehydration Solution — 1 packet in 1 liter clean water) after every loose stool.',
                    'Sip coconut water, plain rice water (kanji), or weak salted buttermilk.',
                    'Eat bland soft foods: moong dal khichdi, curd-rice, ripe mashed banana, or plain toast.',
                    'Avoid spicy/oily food, street food, raw salads, and regular milk until stools normalize.'
                ],
                'duration_days': '2 days (48 hours)',
                'duration_guidance': 'Continue ORS hydration and bland diet for up to 2 days (or 24 hours in young children). Visit a doctor promptly if loose motions continue past 2 days.',
                'doctor_signs': [
                    'Signs of dehydration: very dry mouth, sunken eyes, extreme dizziness, or no urine for 6–8 hours',
                    'Blood or thick mucus in stool, or black stool',
                    'High fever or severe abdominal cramps',
                    'Persistent vomiting preventing ORS intake, or symptoms >24 hrs in infants/elderly'
                ],
                'safety_note': 'Hydration with ORS is the single most important step — take small sips every 10–15 minutes.',
                'cta': 'Consult Doctor / Gastroenterologist'
            },
            'hi': {
                'title': 'दस्त (लूज मोशन) और पानी की कमी की देखभाल',
                'remedies': [
                    'हर दस्त के बाद ORS घोल (1 लीटर साफ पानी में 1 पैकेट) थोड़ा-थोड़ा करके पिएं।',
                    'नारियल पानी, चावल का मांड या हल्का नमक वाला पतला छाछ पिएं।',
                    'सादा और नरम भोजन लें: मूंग दाल की खिचड़ी, दही-चावल या पका हुआ केला खाएं।',
                    'मिर्च-मसालेदार, तला-भुना, बाहर का खाना और सामान्य दूध तब तक बंद रखें।'
                ],
                'duration_days': '2 दिन (48 घंटे)',
                'duration_guidance': '2 दिन तक ORS और सादा आहार लें (छोटे बच्चों में 24 घंटे)। 2 दिन में सुधार न होने पर तुरंत डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'डिहाइड्रेशन के लक्षण: मुंह बहुत सूखना, आंखें धंसना, तेज चक्कर या 6–8 घंटे तक पेशाब न आना',
                    'मल में खून या आंव (चिपचिपा पदार्थ) आना',
                    'तेज बुखार या पेट में असहनीय मरोड़',
                    'लगातार उल्टी होना जिससे पानी भी न रुके, या बच्चों/बुजुर्गों में 24 घंटे से अधिक समस्या रहना'
                ],
                'safety_note': 'ORS घोल थोड़े-थोड़े घूंट में हर 10–15 मिनट में लेते रहें।',
                'cta': 'डॉक्टर से परामर्श लें'
            },
            'mr': {
                'title': 'जुलाब (लूस मोशन) आणि पाण्याची काळजी',
                'remedies': [
                    'प्रत्येक जुलाबानंतर ORS (जलसंजीवनी — १ लिटर स्वच्छ पाण्यात १ पाकीट) थोडे थोडे प्या.',
                    'नारळपाणी, भाताची पेज किंवा चिमूटभर मीठ टाकलेले ताजे ताक प्या.',
                    'साधा आणि मऊ आहार घ्या: मूग डाळीची खिचडी, दही-भात किंवा पिकलेले केळे खा.',
                    'तिखट, तेलकट, बाहेरील उघड्यावरचे अन्न आणि साधं दूध पूर्णपणे टाळा.'
                ],
                'duration_days': '२ दिवस (४८ तास)',
                'duration_guidance': '२ दिवस ORS आणि साधा आहार घ्या (लहान मुलांमध्ये २४ तास). २ दिवसांत न थांबल्यास तातडीने डॉक्टरांकडे जा.',
                'doctor_signs': [
                    'पाणी कमी होण्याची लक्षणे: तोंड खूप कोरडे पडणे, डोळे खोल जाणे, चक्कर किंवा ६–८ तास लघवी न होणे',
                    'शौचातून रक्त किंवा आव पडणे',
                    'जास्त ताप येणे किंवा पोटात तीव्र कळा येणे',
                    'सतत उलट्या होत असल्यास किंवा लहान मुले/वृद्धांमध्ये २४ तासांपेक्षा जास्त त्रास राहिल्यास'
                ],
                'safety_note': 'दर १०–१५ मिनिटांनी थोडे थोडे ORS पीत राहणे सर्वात महत्त्वाचे आहे.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'stomach_pain',
        'keywords': [
            'stomach pain', 'stomach ache', 'stomachache', 'stomach cramps', 'abdominal pain', 'belly pain', 'belly ache',
            'cramps', 'pet dard', 'pot dukhi',
            'पेट दर्द', 'पेट में दर्द', 'मरोड़', 'पोटदुखी', 'पोटात दुखणे', 'पोट दुखणे'
        ],
        'specialist': 'Gastroenterologist',
        'content': {
            'en': {
                'title': 'Mild Stomach Ache Relief',
                'remedies': [
                    'Place a warm water bag or warm cloth gently over your abdomen for 15 minutes.',
                    'Sip warm water boiled with a pinch of carom seeds (ajwain) or mild ginger tea.',
                    'Rest and eat light, soft meals (rice gruel, moong dal khichdi) when hungry.',
                    'Avoid heavy fried meals, carbonated sodas, and caffeine.'
                ],
                'duration_days': '1 to 2 days',
                'duration_guidance': 'Try gentle warmth and light foods for 1 to 2 days. If pain continues beyond 2 days or intensifies, consult a doctor.',
                'doctor_signs': [
                    'Sharp, worsening pain in the lower right abdomen',
                    'Hard, swollen, or rigid belly that hurts severely on light touch',
                    'Fever, yellow skin/eyes (jaundice), or persistent vomiting',
                    'Blood in vomit or stool, or severe sudden pain during pregnancy'
                ],
                'safety_note': 'Do not ignore localized or progressively worsening abdominal pain.',
                'cta': 'Consult Gastroenterologist'
            },
            'hi': {
                'title': 'हल्के पेट दर्द के घरेलू उपाय',
                'remedies': [
                    'पेट पर गुनगुने पानी की थैली या गर्म कपड़े से 15 मिनट हल्की सिकाई करें।',
                    'गुनगुना पानी या चुटकी भर अजवाइन उबला गुनगुना पानी घूंट-घूंट पिएं।',
                    'आराम करें और भूख लगने पर हल्का व नरम भोजन (मूंग खिचड़ी, दलिया) लें।',
                    'भारी तला-भुना खाना, सोडा ड्रिंक्स और चाय-कॉफी से बचें।'
                ],
                'duration_days': '1 से 2 दिन',
                'duration_guidance': 'यह आरामदायक देखभाल 1 से 2 दिन करें। यदि 2 दिन बाद भी पेट दर्द बना रहे या बढ़े, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'पेट के निचले दाहिने हिस्से में तेज और बढ़ता हुआ दर्द',
                    'पेट सख्त या सूजा हुआ लगना और हल्के से छूने पर भी तेज दर्द होना',
                    'बुखार आना, आंखें/त्वचा पीली पड़ना (पीलिया) या बार-बार उल्टी होना',
                    'उल्टी या मल में खून आना या गर्भावस्था में अचानक तेज दर्द होना'
                ],
                'safety_note': 'एक ही जगह पर लगातार बढ़ने वाले पेट दर्द को अनदेखा न करें।',
                'cta': 'गैस्ट्रो डॉक्टर से मिलें'
            },
            'mr': {
                'title': 'सौम्य पोटदुखीवरील घरगुती उपाय',
                'remedies': [
                    'पोटावर गरम पाण्याच्या पिशवीने किंवा कोमट कापडाने १५ मिनिटे हलका शेक घ्या.',
                    'चिमूटभर ओवा उकळलेले कोमट पाणी किंवा साधे कोमट पाणी थोडे थोडे प्या.',
                    'विश्रांती घ्या आणि भूक लागल्यास मऊ व हलका आहार (मूग खिचडी, पेज) घ्या.',
                    'जड तळलेले पदार्थ, कोल्ड्रिंक्स आणि चहा-कॉफी टाळा.'
                ],
                'duration_days': '१ ते २ दिवस',
                'duration_guidance': 'हे उपाय १ ते २ दिवस करा. २ दिवसांत पोटदुखी थांबली नाही किंवा वाढली तर डॉक्टरांकडे जा.',
                'doctor_signs': [
                    'पोटाच्या खालच्या उजव्या बाजूला तीव्र किंवा वाढणारे दुखणे',
                    'पोट कडक व सुजलेले वाटणे आणि हात लावल्यासही खूप दुखणे',
                    'ताप येणे, डोळे/त्वचा पिवळी दिसणे (कावीळ) किंवा सतत उलट्या होणे',
                    'उलटी किंवा शौचातून रक्त येणे किंवा गर्भवती असताना तीव्र दुखणे'
                ],
                'safety_note': 'एका ठराविक जागी वाढणाऱ्या पोटदुखीकडे दुर्लक्ष करू नका.',
                'cta': 'तज्ज्ञ डॉक्टरांची भेट घ्या'
            }
        }
    },
    {
        'id': 'constipation',
        'keywords': [
            'constipation', 'constipated', 'hard stool', 'hard stools', 'kabz', 'kabj', 'baddhakoshtha', 'pot saaf', 'pet saaf',
            'sandas hot nahi', 'shauch kadak',
            'कब्ज', 'पेट साफ नहीं', 'पोट साफ', 'बद्धकोष्ठता', 'शौचास कडक', 'संडास साफ'
        ],
        'specialist': 'Gastroenterologist',
        'content': {
            'en': {
                'title': 'Constipation & Bowel Regularity',
                'remedies': [
                    'Drink 1–2 glasses of lukewarm water immediately after waking up.',
                    'Increase natural fiber: eat ripe papaya, guava, leafy greens, and soaked raisins or figs (anjeer).',
                    'Take 1 teaspoon of psyllium husk (isabgol) soaked in a full glass of warm water or milk at bedtime, followed by water.',
                    'Walk briskly for 20–30 minutes daily to stimulate healthy bowel movement.'
                ],
                'duration_days': '3 to 5 days',
                'duration_guidance': 'Follow high-fiber meals, hydration, and walking for 3 to 5 days. If constipation persists beyond 5–7 days, consult a doctor.',
                'doctor_signs': [
                    'Severe abdominal swelling, cramping, or inability to pass gas',
                    'Blood visible in stool or pain during bowel movements',
                    'Unexplained weight loss or alternating constipation and diarrhea',
                    'No relief even after 1 week of proper hydration and fiber'
                ],
                'safety_note': 'Always drink plenty of water when eating extra fiber or isabgol.',
                'cta': 'Consult Gastroenterologist'
            },
            'hi': {
                'title': 'कब्ज (पेट साफ न होना) के घरेलू उपाय',
                'remedies': [
                    'सुबह उठते ही 1–2 गिलास गुनगुना पानी पिएं।',
                    'फाइबर युक्त आहार बढ़ाएं: पका पपीता, अमरूद, हरी सब्जियां और भीगे हुए अंजीर या किशमिश खाएं।',
                    'रात को 1 चम्मच इसबगोल की भूसी पूरे एक गिलास गुनगुने पानी के साथ लें।',
                    'पाचन तंत्र को सक्रिय रखने के लिए रोज 20–30 मिनट पैदल चलें।'
                ],
                'duration_days': '3 से 5 दिन',
                'duration_guidance': 'यह आहार और पानी की दिनचर्या 3 से 5 दिन अपनाएं। यदि 5–7 दिन में सुधार न हो, तो डॉक्टर से मिलें।',
                'doctor_signs': [
                    'पेट में तेज दर्द, सूजन या गैस बिल्कुल पास न होना',
                    'मल में खून आना या बहुत अधिक दर्द होना',
                    'अचानक वजन कम होना या बार-बार कब्ज और दस्त बदलकर होना',
                    '1 सप्ताह बाद भी आराम न मिलना'
                ],
                'safety_note': 'फाइबर या इसबगोल लेते समय दिन भर भरपूर पानी अवश्य पिएं।',
                'cta': 'डॉक्टर से सलाह लें'
            },
            'mr': {
                'title': 'बद्धकोष्ठता (पोट साफ न होणे) घरगुती उपाय',
                'remedies': [
                    'सकाळी उठल्याबरोबर १–२ ग्लास कोमट पाणी प्या.',
                    'तंतुमय (फायबरयुक्त) पदार्थ खा: पिकलेली पपई, पेरू, पालेभाज्या आणि भिजवलेले अंजीर किंवा मनुके खा.',
                    'रात्री १ चमचा इसबगोल भुसी पूर्ण एक ग्लास कोमट पाण्यासोबत घ्या.',
                    'पचनक्रिया सुधारण्यासाठी दररोज २०–३० मिनिटे चाला.'
                ],
                'duration_days': '३ ते ५ दिवस',
                'duration_guidance': 'हा आहार आणि पाण्याचा नियम ३ ते ५ दिवस पाळा. ५–७ दिवसांत फरक न पडल्यास डॉक्टरांना भेटा.',
                'doctor_signs': [
                    'पोट खूप फुगणे, तीव्र वेदना होणे किंवा गॅस अजिबात न सरकणे',
                    'शौचातून रक्त येणे किंवा तीव्र वेदना होणे',
                    'विनाकारण वजन कमी होणे किंवा आलटून पालटून जुलाब व बद्धकोष्ठता होणे',
                    '१ आठवड्यानंतरही त्रास कायम राहणे'
                ],
                'safety_note': 'फायबर किंवा इसबगोल घेतल्यावर दिवसभर भरपूर पाणी पिणे गरजेचे आहे.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'body_pain',
        'keywords': [
            'body pain', 'body ache', 'bodyache', 'back pain', 'backache', 'knee pain', 'joint pain', 'sprain', 'sprained', 'muscle pain',
            'badan dard', 'kamar dard', 'गर्दन दर्द', 'कमर दर्द', 'बदन दर्द', 'जोड़ों का दर्द', 'मोच',
            'अंगदुखी', 'पाठदुखी', 'कंबरदुखी', 'गुडघेदुखी', 'सांधेदुखी', 'मुरगळ', 'लचक'
        ],
        'specialist': 'Orthopedic Surgeon',
        'content': {
            'en': {
                'title': 'Muscle Ache, Back Pain & Minor Sprain',
                'remedies': [
                    'For a fresh twist or swollen joint (first 48 hours): follow R.I.C.E. — Rest, wrapped Ice pack for 15 minutes, gentle elastic Compression, and Elevation.',
                    'For muscular stiffness or dull backache without swelling: apply a warm water bag for 15–20 minutes and rest.',
                    'Take a warm water bath and drink warm milk with a pinch of turmeric at bedtime.',
                    'Avoid heavy lifting, sudden twisting, or strenuous exercise until soreness settles.'
                ],
                'duration_days': '3 to 5 days',
                'duration_guidance': 'Continue gentle rest and cold/warm compress care for 3 to 5 days. Visit an Orthopedic doctor if pain or swelling lasts beyond 5 days.',
                'doctor_signs': [
                    'Inability to bear weight, walk, or move the limb/joint',
                    'Visible bone/joint deformity or severe bruising immediately after a fall or injury',
                    'Numbness, tingling ("pins and needles"), or weakness shooting down legs or arms',
                    'Hot, red, severely swollen joint accompanied by fever'
                ],
                'safety_note': 'Never apply hot fomentation on a fresh swelling during the first 48 hours — use ice first.',
                'cta': 'Consult Orthopedic Surgeon'
            },
            'hi': {
                'title': 'बदन दर्द, कमर दर्द और हल्की मोच के उपाय',
                'remedies': [
                    'ताजी मोच या सूजन होने पर (पहले 48 घंटे): आराम करें, कपड़े में लिपटी बर्फ से 15 मिनट सिंकाई करें, हल्की क्रेप पट्टी बांधें और हिस्से को थोड़ा ऊंचा रखें।',
                    'बिना सूजन वाले कमर या मांसपेशियों के दर्द में: 15–20 मिनट गुनगुने पानी की थैली से सिकाई करें।',
                    'रात को गुनगुने पानी से स्नान करें और हल्दी वाला गर्म दूध पिएं।',
                    'दर्द ठीक होने तक भारी वजन उठाने या झटके से मुड़ने से बचें।'
                ],
                'duration_days': '3 से 5 दिन',
                'duration_guidance': 'यह आराम और सिकाई 3 से 5 दिन तक करें। यदि 5 दिन में दर्द या सूजन न घटे, तो हड्डी रोग विशेषज्ञ (Orthopedic) को दिखाएं।',
                'doctor_signs': [
                    'पैर पर वजन न रख पाना या हाथ/जोड़ को हिलाने में असमर्थ होना',
                    'गिरने या चोट के बाद हड्डी का आकार टेढ़ा दिखना या बहुत सूजन आना',
                    'हाथों या पैरों में झुनझुनी, सुन्नपन या कमजोरी फैलना',
                    'जोड़ बहुत लाल, गर्म होना या साथ में बुखार आना'
                ],
                'safety_note': 'चोट या मोच के पहले 48 घंटों में गर्म सिकाई या मालिश बिल्कुल न करें — पहले बर्फ लगाएं।',
                'cta': 'ऑर्थोपेडिक डॉक्टर से मिलें'
            },
            'mr': {
                'title': 'अंगदुखी, पाठदुखी आणि लहान मुरगळण्यावर उपाय',
                'remedies': [
                    'नवीनच मुरगळणे किंवा सूज असल्यास (पहिले ४८ तास): विश्रांती घ्या, कापडात गुंडाळलेल्या बर्फाने १५ मिनिटे शेक घ्या, हलकी पट्टी बांधा आणि तो भाग उंचावर ठेवा.',
                    'सूज नसलेल्या पाठ किंवा स्नायूंच्या दुखण्यासाठी: गरम पाण्याच्या पिशवीने १५–२० मिनिटे शेक घ्या आणि आराम करा.',
                    'रात्री कोमट पाण्याने अंघोळ करा आणि चिमूटभर हळद टाकलेले कोमट दूध प्या.',
                    'दुखणे पूर्ण बरे होईपर्यंत जड वजन उचलणे किंवा जोर लावणे टाळा.'
                ],
                'duration_days': '३ ते ५ दिवस',
                'duration_guidance': 'ही विश्रांती आणि शेकाची काळजी ३ ते ५ दिवस घ्या. ५ दिवसांत सूज किंवा दुखणे न घटल्यास अस्थिरोग तज्ज्ञांना (Orthopedic) दाखवा.',
                'doctor_signs': [
                    'पायावर वजन देता न येणे किंवा सांधा/अवयव अजिबात हलवता न येणे',
                    'पडल्यानंतर हाड वाकडे दिसणे किंवा लगेच खूप जास्त सूज येणे',
                    'हात किंवा पायांमध्ये मुंग्या येणे, बधीरपणा किंवा अशक्तपणा जाणवणे',
                    'सांधा खूप लाल व गरम होणे आणि सोबत ताप येणे'
                ],
                'safety_note': 'ताज्या दुखापतीवर किंवा सुजेवर पहिल्या ४८ तासांत गरम शेक किंवा मसाज करू नका — प्रथम बर्फ लावा.',
                'cta': 'अस्थिरोग तज्ज्ञांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'skin_rash',
        'keywords': [
            'skin rash', 'rash', 'rashes', 'itching', 'itchy skin', 'itchy', 'itch', 'allergy', 'allergies', 'allergic',
            'hives', 'minor burn', 'skin burn', 'insect bite', 'insect bites',
            'khujli', 'khaj', 'khaaj', 'pural', 'chatka', 'chhatka', 'bhajle',
            'खुजली', 'दाने', 'एलर्जी', 'ऍलर्जी', 'ॲलर्जी', 'अ‍ॅलर्जी', 'त्वचा में जलन', 'जल गया',
            'खाज', 'पुरळ', 'चटका', 'भाजल', 'भाजलं', 'चावा'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Mild Skin Rash, Itching & Minor Kitchen Burn',
                'remedies': [
                    'Wash gently with cool water and mild fragrance-free soap — do not scrub or scratch.',
                    'Apply a cool damp compress, pure aloe vera gel, or soothing calamine lotion to calm itching.',
                    'For a minor superficial kitchen burn: hold under cool running tap water for 15 minutes immediately (never apply ice, butter, or toothpaste).',
                    'Wear loose, soft cotton clothes and avoid harsh soaps or scented creams.'
                ],
                'duration_days': '2 to 3 days',
                'duration_guidance': 'Follow gentle cooling skin care for 2 to 3 days. Visit a doctor if the rash spreads or does not calm down within 3 days.',
                'doctor_signs': [
                    'Sudden swelling of lips, tongue, face, or throat, or difficulty breathing (call 108 Emergency immediately)',
                    'Rash spreading rapidly across the body with fever',
                    'Blisters, oozing fluid, pus, or worsening redness and warmth',
                    'Deep burn or burn covering face, hands, joints, or large skin area'
                ],
                'safety_note': 'Avoid scratching open rashes to prevent secondary bacterial skin infection.',
                'cta': 'Consult Doctor'
            },
            'hi': {
                'title': 'त्वचा पर दाने, खुजली और हल्के जलने के उपाय',
                'remedies': [
                    'प्रभावित जगह को ठंडे साफ पानी और हल्के साबुन से धोएं — रगड़ें या खुजलाएं नहीं।',
                    'खुजली शांत करने के लिए ठंडी पट्टी, शुद्ध एलोवेरा जेल या कैलामाइन लोशन लगाएं।',
                    'हल्का सा जलने पर तुरंत 15 मिनट तक नल के ताजे ठंडे पानी के नीचे रखें (बर्फ या टूथपेस्ट न लगाएं)।',
                    'ढीले सूती कपड़े पहनें और खुशबूदार क्रीम व तेज साबुन से बचें।'
                ],
                'duration_days': '2 से 3 दिन',
                'duration_guidance': 'यह देखभाल 2 से 3 दिन तक करें। यदि दाने बढ़ें या 3 दिन में आराम न मिले, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'होंठ, जीभ, चेहरे या गले में सूजन आना या सांस लेने में दिक्कत (तुरंत 108 पर कॉल करें)',
                    'तेजी से पूरे शरीर में फैलने वाले दाने और साथ में बुखार',
                    'छाले पड़ना, मवाद/पानी रिसना या लालिमा व दर्द बढ़ना',
                    'गहरा घाव या चेहरा, हाथ व बड़े हिस्से पर जलने की चोट'
                ],
                'safety_note': 'संक्रमण से बचने के लिए दानों को नाखूनों से न खुजलाएं।',
                'cta': 'डॉक्टर से मिलें'
            },
            'mr': {
                'title': 'त्वचेवर पुरळ, खाज आणि किरकोळ भाजण्यावर उपाय',
                'remedies': [
                    'ती जागा थंड पाण्याने आणि सौम्य साबणाने हलक्या हाताने धुवा — घासू किंवा खाजवू नका.',
                    'खाज कमी करण्यासाठी थंड पाण्याची पट्टी, शुद्ध कोरफड (Aloe Vera) गर किंवा कॅलामाइन लोशन लावा.',
                    'स्वयंपाकघरात किरकोळ चटका बसल्यास लगेच १५ मिनिटे नळाच्या थंड पाण्याखाली धरा (बर्फ किंवा टूथपेस्ट लावू नका).',
                    'सैल सुती कपडे घाला आणि सुगंधी क्रीम किंवा तीव्र साबण टाळा.'
                ],
                'duration_days': '२ ते ३ दिवस',
                'duration_guidance': 'ही काळजी २ ते ३ दिवस घ्या. पुरळ पसरल्यास किंवा ३ दिवसांत कमी न झाल्यास डॉक्टरांना दाखवा.',
                'doctor_signs': [
                    'ओठ, जीभ, चेहरा किंवा घसा सुजणे किंवा श्वास घेण्यास त्रास होणे (तात्काळ १०८ वर कॉल करा)',
                    'अंगावर वेगाने पसरणारे पुरळ आणि सोबत ताप येणे',
                    'फोड येणे, पू किंवा पाणी गळणे अथवा लालसरपणा वाढणे',
                    'खोल भाजलेले असल्यास किंवा चेहरा, हात अथवा मोठ्या भागावर भाजल्यास'
                ],
                'safety_note': 'त्वचेचा संसर्ग टाळण्यासाठी नखांनी खाजवणे कटाक्षाने टाळा.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'eye_strain',
        'keywords': [
            'eye strain', 'eye pain', 'red eye', 'itchy eyes', 'watery eyes', 'dry eyes',
            'आंख में दर्द', 'आँखों में जलन', 'लाल आंख', 'डोळे दुखणे', 'डोळ्यांत जळजळ', 'डोळे लाल'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Eye Strain & Mild Irritation Relief',
                'remedies': [
                    'Follow the 20-20-20 screen rule: every 20 minutes, look at something 20 feet away for 20 seconds.',
                    'Splash eyes gently with clean cool water (keep hands thoroughly washed first).',
                    'Rest with clean cool damp cotton pads or cucumber slices over closed eyelids for 10 minutes.',
                    'Avoid rubbing your eyes and remove contact lenses until irritation resolves.'
                ],
                'duration_days': '1 to 2 days',
                'duration_guidance': 'Follow eye rest and cool compresses for 1 to 2 days. If redness or discomfort lasts beyond 2 days, see an eye specialist.',
                'doctor_signs': [
                    'Sudden blurry vision, double vision, or partial loss of sight',
                    'Severe eye pain or extreme sensitivity to bright light',
                    'Thick yellow/green sticky discharge sealing eyelids shut',
                    'Eye discomfort after chemical splash, metal dust, or foreign particle injury'
                ],
                'safety_note': 'Never put unprescribed steroid eye drops or homemade liquids inside the eye.',
                'cta': 'Consult Doctor / Eye Care'
            },
            'hi': {
                'title': 'आंखों की थकान और हल्की जलन के उपाय',
                'remedies': [
                    'स्क्रीन देखते समय 20-20-20 नियम अपनाएं: हर 20 मिनट में 20 फीट दूर 20 सेकंड तक देखें।',
                    'साफ हाथ धोकर आंखों पर हल्के ठंडे व साफ पानी के छींटे मारें।',
                    'आंखें बंद करके साफ ठंडी गीली रूई या खीरे के टुकड़े 10 मिनट पलकों पर रखें।',
                    'आंखों को हाथों से रगड़ें नहीं और जलन ठीक होने तक कॉन्टैक्ट लेंस न पहनें।'
                ],
                'duration_days': '1 से 2 दिन',
                'duration_guidance': 'यह देखभाल 1 से 2 दिन करें। यदि 2 दिन में लालिमा या जलन ठीक न हो, तो नेत्र रोग विशेषज्ञ को दिखाएं।',
                'doctor_signs': [
                    'अचानक धुंधला दिखना, दोहरा दिखना या दृष्टि कमजोर पड़ना',
                    'आंख में बहुत तेज दर्द या तेज रोशनी बिल्कुल बर्दाश्त न होना',
                    'आंखों से गाढ़ा पीला/हरा कीचड़ या चिपचिपा पदार्थ निकलना',
                    'रसायन, धूल के कण या चोट के बाद आंख में दर्द होना'
                ],
                'safety_note': 'बिना डॉक्टर की सलाह के आंख में कोई भी आई-ड्रॉप या घरेलू तरल न डालें।',
                'cta': 'डॉक्टर से सलाह लें'
            },
            'mr': {
                'title': 'डोळ्यांचा थकवा आणि सौम्य जळजळीवरील उपाय',
                'remedies': [
                    'स्क्रीन वापरताना २०-२०-२० नियम पाळा: दर २० मिनिटांनी २० फूट दूर २० सेकंद पहा.',
                    'स्वच्छ हात धुऊन डोळ्यांवर थंड व स्वच्छ पाण्याचा हलका हबका मारा.',
                    'डोळे मिटून थंड ओल्या कापसाच्या पट्ट्या किंवा काकडीचे काप १० मिनिटे ठेवा.',
                    'डोळे चोळू नका आणि त्रास कमी होईपर्यंत कॉन्टॅक्ट लेन्स वापरणे टाळा.'
                ],
                'duration_days': '१ ते २ दिवस',
                'duration_guidance': 'ही काळजी १ ते २ दिवस घ्या. २ दिवसांत डोळे लाल होणे किंवा जळजळ थांबली नाही, तर नेत्रतज्ज्ञांना दाखवा.',
                'doctor_signs': [
                    'अचानक धूसर दिसणे किंवा दृष्टी कमी झाल्यासारखे वाटणे',
                    'डोळ्यात तीव्र वेदना होणे किंवा उजेड अजिबात सहन न होणे',
                    'पिवळसर/हिरवट घट्ट चिकट स्त्राव बाहेर येणे',
                    'रासायनिक द्रव किंवा कचरा डोळ्यात गेल्यामुळे त्रास होणे'
                ],
                'safety_note': 'डॉक्टरांच्या सल्ल्याशिवाय डोळ्यात कोणतेही थेंब किंवा घरगुती रस टाकू नका.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'toothache',
        'keywords': [
            'toothache', 'tooth pain', 'gum pain', 'dant dard', 'dad dukhi',
            'दांत दर्द', 'दांत में दर्द', 'मसूड़ों में दर्द', 'दातदुखी', 'दात दुखणे', 'दाता', 'दाढ'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Mild Toothache & Gum Discomfort',
                'remedies': [
                    'Rinse gently with warm salt water (1/2 tsp salt in a cup of warm water) 2–3 times daily.',
                    'Apply a cold compress on the outside cheek for 15 minutes if there is mild cheek puffiness.',
                    'Carefully dab a tiny drop of clove oil on a clean cotton swab near the aching tooth (avoid swallowing).',
                    'Eat soft foods chewed on the opposite side and avoid extreme hot, cold, or sugary drinks.'
                ],
                'duration_days': '1 to 2 days',
                'duration_guidance': 'Use warm saltwater rinses for 1 to 2 days while scheduling dental care. Visit a dentist promptly if tooth pain continues past 2 days.',
                'doctor_signs': [
                    'Swelling spreading to the cheek, jaw, or under the eye',
                    'Fever, pus discharge, or foul taste coming from the gum',
                    'Difficulty opening the mouth, chewing, or swallowing',
                    'Severe throbbing pain lasting more than 48 hours'
                ],
                'safety_note': 'Do not place crushed aspirin tablets directly on gums as it can burn gum tissue.',
                'cta': 'Consult Doctor / Dentist'
            },
            'hi': {
                'title': 'हल्के दांत दर्द के अस्थायी घरेलू उपाय',
                'remedies': [
                    'दिन में 2–3 बार गुनगुने नमक वाले पानी से हल्के कुल्ले करें।',
                    'हल्की सूजन हो तो बाहर से गाल पर 15 मिनट ठंडी बर्फ की पट्टी लगाएं।',
                    'साफ रूई पर लौंग के तेल की एक छोटी बूंद लेकर दर्द वाले दांत के पास हल्के से लगाएं।',
                    'दूसरी तरफ से नरम भोजन चबाएं और बहुत ठंडे, गर्म या मीठे पदार्थों से बचें।'
                ],
                'duration_days': '1 से 2 दिन',
                'duration_guidance': 'यह अस्थायी देखभाल 1 से 2 दिन करें। यदि दांत का दर्द 2 दिन में कम न हो, तो दंत चिकित्सक (Dentist) को अवश्य दिखाएं।',
                'doctor_signs': [
                    'गाल, जबड़े या आंख के नीचे सूजन फैलना',
                    'बुखार आना या मसूड़ों से मवाद/बदबू आना',
                    'मुंह खोलने, चबाने या निगलने में कठिनाई होना',
                    '48 घंटे से अधिक समय तक तेज टीस मारने वाला दर्द रहना'
                ],
                'safety_note': 'दर्द की गोली सीधे मसूड़े पर दबाकर न रखें, इससे मसूड़े जल सकते हैं।',
                'cta': 'डॉक्टर से सलाह लें'
            },
            'mr': {
                'title': 'दाताच्या किंवा दाढेच्या दुखण्यावरील तात्पुरते उपाय',
                'remedies': [
                    'दिवसातून २–३ वेळा कोमट मीठाच्या पाण्याने हलक्या गुळण्या करा.',
                    'गालावर सौम्य सूज असल्यास बाहेरून १५ मिनिटे थंड पाण्याची पट्टी ठेवा.',
                    'स्वच्छ कापसावर लवंग तेलाचा छोटा थेंब घेऊन दुखणाऱ्या दाताजवळ हलकेच लावा.',
                    'दुसऱ्या बाजूने मऊ अन्न खा आणि अति थंड, गरम किंवा गोड पदार्थ टाळा.'
                ],
                'duration_days': '१ ते २ दिवस',
                'duration_guidance': 'हे तात्पुरते उपाय १ ते २ दिवस करा. २ दिवसांत दातदुखी न थांबल्यास दंतवैद्यांना (Dentist) दाखवा.',
                'doctor_signs': [
                    'गाल, जबडा किंवा डोळ्याखाली सूज पसरणे',
                    'ताप येणे किंवा हिरड्यांमधून पू / दुर्गंधी येणे',
                    'तोंड उघडण्यास, चावण्यास किंवा गिळण्यास त्रास होणे',
                    '४८ तासांपेक्षा जास्त काळ तीव्र ठणका मारणारी वेदना राहणे'
                ],
                'safety_note': 'वेदनेची गोळी थेट हिरडीवर दाबून ठेवू नका, त्यामुळे हिरडीला जखम होऊ शकते.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'nausea_vomiting',
        'keywords': [
            'nausea', 'nauseous', 'vomiting', 'vomit', 'vomits', 'vomited', 'throwing up', 'throw up', 'puking', 'puke',
            'feeling sick', 'ulti', 'ultya', 'malmal', 'okaari',
            'उल्टी', 'उलट्या', 'मळमळ', 'जी मिचलाना', 'जी मचलना', 'ओकारी'
        ],
        'specialist': 'Gastroenterologist',
        'content': {
            'en': {
                'title': 'Nausea & Mild Vomiting Relief',
                'remedies': [
                    'Rest the stomach for 30–45 minutes after vomiting, then sip tiny spoonfuls of ORS, clear water, or ginger-lemon water every 10 minutes.',
                    'Chew a tiny piece of fresh ginger or sip cool peppermint/cardamom (elaichi) water to calm stomach queasiness.',
                    'Start bland solid food slowly once nausea eases: plain crackers, dry toast, soft rice, or banana.',
                    'Avoid oily, milky, strong-smelling, or spicy foods for the next 24 hours.'
                ],
                'duration_days': '1 to 2 days',
                'duration_guidance': 'Follow small sips of ORS and bland diet for 24 to 48 hours. Visit a doctor if vomiting persists past 1–2 days.',
                'doctor_signs': [
                    'Unable to keep even small sips of water down for 12–24 hours',
                    'Blood or dark coffee-ground color in vomit',
                    'Severe abdominal pain, high fever, stiff neck, or confusion',
                    'Dry mouth, sunken eyes, dizziness, or very little urination (dehydration)'
                ],
                'safety_note': 'Never drink a whole glass of water quickly right after vomiting — take slow teaspoon sips.',
                'cta': 'Consult Gastroenterologist'
            },
            'hi': {
                'title': 'जी मिचलाना और हल्की उल्टी के उपाय',
                'remedies': [
                    'उल्टी के बाद 30–45 मिनट पेट को आराम दें, फिर हर 10 मिनट में एक-एक घूंट ORS, सादा पानी या नींबू-अदरक का पानी लें।',
                    'मतली कम करने के लिए छोटा अदरक का टुकड़ा चूसें या इलायची वाला गुनगुना/सामान्य पानी पिएं।',
                    'उल्टी रुकने पर हल्का भोजन लें: सादी खिचड़ी, सूखा टोस्ट, दही-चावल या केला।',
                    '24 घंटे तक तला-भुना, दूध और तेज मसाले वाले भोजन से बचें।'
                ],
                'duration_days': '1 से 2 दिन',
                'duration_guidance': '24 से 48 घंटे तक थोड़ा-थोड़ा ORS व हल्का आहार लें। यदि 1–2 दिन में उल्टी न रुके, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    '12–24 घंटे तक पानी की एक बूंद भी पेट में न टिक पाना',
                    'उल्टी में खून या कॉफी जैसा गहरा रंग दिखना',
                    'तेज पेट दर्द, तेज बुखार या चक्कर आना',
                    'मुंह बहुत सूखना या 6–8 घंटे तक पेशाब न आना (गंभीर डिहाइड्रेशन)'
                ],
                'safety_note': 'उल्टी के तुरंत बाद एक साथ पूरा गिलास पानी न पिएं — चम्मच से धीरे-धीरे पिएं।',
                'cta': 'डॉक्टर से परामर्श लें'
            },
            'mr': {
                'title': 'मळमळ आणि सौम्य उलट्यांवरील उपाय',
                'remedies': [
                    'उलटी झाल्यानंतर ३०–४५ मिनिटे पोटाला विश्रांती द्या, नंतर दर १० मिनिटांनी चमचाभर ORS, साधं पाणी किंवा आले-लिंबू पाणी घोट-घोट घ्या.',
                    'मळमळ शांत करण्यासाठी आल्याचा छोटा तुकडा चोखा किंवा वेलचीचे पाणी घ्या.',
                    'मळमळ कमी झाल्यावर हलका आहार घ्या: मऊ भात, पेज, टोस्ट किंवा केळे.',
                    'पुढील २४ तास तेलकट, तिखट, दूध किंवा जड पदार्थ टाळा.'
                ],
                'duration_days': '१ ते २ दिवस',
                'duration_guidance': '२४ ते ४८ तास थोडे थोडे ORS आणि मऊ आहार घ्या. १–२ दिवसांत उलट्या न थांबल्यास डॉक्टरांकडे जा.',
                'doctor_signs': [
                    '१२–२४ तास घोटभर पाणीही पोटात न टिकणे',
                    'उलटीत रक्त किंवा गडद काळपट/कॉफीसारखा रंग दिसणे',
                    'तीव्र पोटदुखी, जास्त ताप किंवा चक्कर येणे',
                    'तोंड कोरडे पडणे किंवा ६–८ तास लघवी न होणे (पाणी कमी होणे)'
                ],
                'safety_note': 'उलटी झाल्याबरोबर एकदम ग्लासभर पाणी पिऊ नका — हळूहळू चमच्याने प्या.',
                'cta': 'तज्ज्ञ डॉक्टरांची भेट घ्या'
            }
        }
    },
    {
        'id': 'weakness_dizziness',
        'keywords': [
            'weakness', 'weak', 'fatigue', 'tiredness', 'tired', 'exhausted', 'dizzy', 'dizziness', 'vertigo', 'giddiness',
            'lightheaded', 'low energy',
            'kamjori', 'thakavat', 'chakkar', 'bhoval', 'ashaktapana', 'thakva',
            'कमजोरी', 'थकान', 'चक्कर', 'चक्कर आना', 'सुस्ती',
            'अशक्तपणा', 'थकवा', 'चक्कर येणे', 'भोवळ', 'दमल्यासारखे'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Mild Weakness, Fatigue & Dizziness Care',
                'remedies': [
                    'Sit or lie down safely immediately if feeling dizzy, keeping your legs slightly raised for a few minutes.',
                    'Drink ORS, fresh lemon water with a pinch of salt and sugar, or coconut water right away to restore electrolytes.',
                    'Eat regular balanced meals rich in iron and protein (soaked dates, jaggery-roasted chana, spinach, dal, eggs/paneer).',
                    'Ensure 7–8 hours of quality sleep and avoid standing up suddenly from bed.'
                ],
                'duration_days': '2 to 3 days',
                'duration_guidance': 'Follow hydration, nutrition, and rest for 2 to 3 days. If weakness or dizzy spells persist beyond 3 days, get hemoglobin/sugar checked by a doctor.',
                'doctor_signs': [
                    'Fainting / loss of consciousness, chest pain, or palpitations (call 108 immediately)',
                    'Sudden spinning room sensation with vomiting, double vision, or slurred speech',
                    'Extreme paleness, breathlessness on climbing a few steps, or dark stools (severe anemia check)',
                    'Known diabetes with trembling and sweating (possible low blood sugar — check immediately)'
                ],
                'safety_note': 'Never drive or operate machinery while experiencing dizziness.',
                'cta': 'Consult General Physician'
            },
            'hi': {
                'title': 'कमजोरी, थकान और हल्के चक्कर के उपाय',
                'remedies': [
                    'चक्कर महसूस होते ही तुरंत सुरक्षित बैठ या लेट जाएं और पैरों को थोड़ा ऊंचा रखें।',
                    'तुरंत ORS, नींबू-नमक-चीनी पानी या नारियल पानी पिएं ताकि शरीर में पानी व खनिज संतुलन बने।',
                    'आयरन व प्रोटीन युक्त संतुलित आहार लें: भीगे खजूर, गुड़-चना, पालक, दाल व दूध/पनीर।',
                    'रोज 7–8 घंटे पूरी नींद लें और बिस्तर से अचानक झटके से न उठें।'
                ],
                'duration_days': '2 से 3 दिन',
                'duration_guidance': 'यह देखभाल 2 से 3 दिन करें। यदि 3 दिन में कमजोरी या चक्कर बंद न हों, तो हीमोग्लोबिन व शुगर जांच के लिए डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'बेहोशी आना, सीने में दर्द या दिल की धड़कन बहुत तेज होना (तुरंत 108 कॉल करें)',
                    'सिर घूमने के साथ उल्टी, धुंधला दिखना या बोलने में कठिनाई होना',
                    'चेहरा बहुत पीला पड़ना या थोड़ी सी सीढ़ी चढ़ते ही सांस फूलना',
                    'डायबिटीज मरीज को कंपकंपी और ठंडा पसीना आना (तुरंत शुगर जांचें)'
                ],
                'safety_note': 'चक्कर आते समय वाहन बिल्कुल न चलाएं और सीढ़ियां चढ़ने से बचें।',
                'cta': 'जनरल फिजिशियन से मिलें'
            },
            'mr': {
                'title': 'अशक्तपणा, थकवा आणि चक्कर येण्यावर उपाय',
                'remedies': [
                    'चक्कर येत असल्यास लगेच सुरक्षित बसा किंवा आडवे व्हा आणि पाय काही मिनिटे थोडे उंच ठेवा.',
                    'तात्काळ ORS, मीठ-साखर-लिंबू सरबत किंवा नारळपाणी प्या.',
                    'लोह व प्रथिनयुक्त आहार घ्या: भिजवलेले खजूर, गूळ-फुटाणे, पालक, वरण-भात, दूध/पनीर किंवा अंडी.',
                    'दररोज ७–८ तास शांत झोप घ्या आणि अंथरुणातून अचानक उठू नका.'
                ],
                'duration_days': '२ ते ३ दिवस',
                'duration_guidance': 'ही काळजी २ ते ३ दिवस घ्या. ३ दिवसांनंतरही अशक्तपणा किंवा चक्कर राहिल्यास रक्त (Hb/साखर) तपासणीसाठी डॉक्टरांना भेटा.',
                'doctor_signs': [
                    'भोवळ येऊन बेशुद्ध पडणे, छातीत दुखणे किंवा धडधड वाढणे (तात्काळ १०८ वर कॉल करा)',
                    'डोके गरगरण्यासोबत उलट्या, धूसर दिसणे किंवा बोलताना अडखळणे',
                    'त्वचा खूप फिकट दिसणे किंवा थोड्या पायऱ्या चढल्यावरही दम लागणे',
                    'मधुमेह रुग्णाला थरथर सुटणे व घाम येणे (रक्तातील साखर तपासा)'
                ],
                'safety_note': 'चक्कर येत असताना वाहन चालवू नका आणि उंचावर काम करू नका.',
                'cta': 'जनरल फिजिशियन शोधा'
            }
        }
    },
    {
        'id': 'ear_pain',
        'keywords': [
            'ear pain', 'earache', 'ear ache', 'blocked ear', 'ear ringing', 'kaan dard', 'kan dukhi',
            'कान दर्द', 'कान में दर्द', 'कान बंद', 'कान दुखणे', 'कानात दुख', 'कान ठणकणे'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Mild Earache & Blocked Ear Comfort Care',
                'remedies': [
                    'Apply a clean warm washcloth (slightly warm, NOT hot) against the outer ear for 10–15 minutes to ease soreness.',
                    'Keep the head elevated while resting to help Eustachian tube drainage (especially if paired with cold).',
                    'Do warm saltwater gargles if throat discomfort or nasal congestion is present.',
                    'Keep the ear dry during baths and strictly avoid inserting cotton buds, hairpins, or oil drops.'
                ],
                'duration_days': '1 to 2 days',
                'duration_guidance': 'Use external warm compresses for 1 to 2 days. If earache persists beyond 48 hours or worsens, see a doctor / ENT.',
                'doctor_signs': [
                    'Fluid, pus, or blood draining from the ear canal',
                    'Fever, hearing loss, or severe swelling/redness behind the ear',
                    'Dizziness or loss of balance along with earache',
                    'Ear pain in a young child or pain not easing after 48 hours'
                ],
                'safety_note': 'Never pour homemade oil, garlic, or unprescribed drops inside the ear canal if the eardrum might be infected.',
                'cta': 'Consult Doctor / ENT'
            },
            'hi': {
                'title': 'हल्के कान दर्द और बंद कान की देखभाल',
                'remedies': [
                    'बाहरी कान पर साफ गुनगुने (ज्यादा गर्म नहीं) कपड़े से 10–15 मिनट हल्की सिकाई करें।',
                    'सोते समय सिर थोड़ा ऊंचा रखें ताकि सर्दी/जुकाम के कारण बंद कान खुल सके।',
                    'यदि गले में खराश या जुकाम है तो गुनगुने नमक पानी से गरारे करें।',
                    'नहाते समय कान सूखा रखें और कान में रुई, तीली या बिना सलाह तेल न डालें।'
                ],
                'duration_days': '1 से 2 दिन',
                'duration_guidance': 'बाहरी हल्की सिकाई 1 से 2 दिन करें। यदि 48 घंटे में दर्द न घटे या बढ़े, तो डॉक्टर (ENT) को अवश्य दिखाएं।',
                'doctor_signs': [
                    'कान से पानी, मवाद या खून जैसा रिसाव होना',
                    'तेज बुखार, कम सुनाई देना या कान के पीछे सूजन व लालिमा',
                    'कान दर्द के साथ चक्कर या संतुलन बिगड़ना',
                    'छोटे बच्चे को कान में दर्द होना या 48 घंटे से अधिक दर्द रहना'
                ],
                'safety_note': 'बिना डॉक्टर की जांच के कान में सरसों/लहसुन का तेल या कोई भी ड्रॉप बिल्कुल न डालें।',
                'cta': 'डॉक्टर से सलाह लें'
            },
            'mr': {
                'title': 'सौम्य कानदुखी आणि कान बंद होण्यावर काळजी',
                'remedies': [
                    'कानाच्या बाहेरील बाजूला कोमट कापडाने (जास्त गरम नको) १०–१५ मिनिटे हलका शेक घ्या.',
                    'सर्दीमुळे कान बंद वाटत असल्यास झोपताना डोके थोडे उंच ठेवा.',
                    'घसा खवखवत असल्यास कोमट मीठाच्या पाण्याने गुळण्या करा.',
                    'अंघोळ करताना कानात पाणी जाणार नाही याची काळजी घ्या आणि कानात काडी किंवा तेल अजिबात टाकू नका.'
                ],
                'duration_days': '१ ते २ दिवस',
                'duration_guidance': 'बाहेरील कोमट शेक १ ते २ दिवस घ्या. ४८ तासांत कानदुखी कमी न झाल्यास डॉक्टरांना (ENT) दाखवा.',
                'doctor_signs': [
                    'कानातून पाणी, पू किंवा रक्त बाहेर येणे',
                    'ताप येणे, ऐकू कमी येणे किंवा कानामागे सूज व लालसरपणा दिसणे',
                    'कानदुखीसोबत चक्कर येणे',
                    'लहान मुलांच्या कानात दुखणे किंवा ४८ तासांपेक्षा जास्त त्रास राहणे'
                ],
                'safety_note': 'डॉक्टरांच्या तपासणीशिवाय कानात घरगुती तेल किंवा लसूण-तेल कधीही टाकू नका.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'mouth_ulcer',
        'keywords': [
            'mouth ulcer', 'mouth ulcers', 'ulcer', 'ulcers', 'canker sore', 'canker sores', 'ulcer in mouth',
            'mouth sore', 'mouth sores',
            'tond ale', 'tond alay', 'tond ala', 'tond yene', 'tondat',
            'muh ke chhale', 'chhale', 'मुंह के छाले', 'छाले',
            'तोंड आल', 'तोंड आले', 'तोंड येणे', 'तोंडात फोड', 'तोंडात', 'जिव्हेवर फोड'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Mouth Ulcers (Canker Sores) Soothing Care',
                'remedies': [
                    'Rinse gently with cool water, plain baking-soda water (1/2 tsp in half glass water), or lukewarm saltwater 2–3 times daily.',
                    'Apply a tiny amount of pure honey, coconut oil, or plain ghee directly on the clean ulcer to coat and soothe pain.',
                    'Drink cool buttermilk (chaas), coconut water, and eat soft non-spicy foods (curd rice, banana).',
                    'Avoid very hot drinks, chilies, citrus sour fruits, and crunchy chips until healed.'
                ],
                'duration_days': '4 to 7 days',
                'duration_guidance': 'Follow soothing rinses and soft cooling diet for 4 to 7 days. Most simple ulcers heal within a week; visit a doctor if an ulcer lasts beyond 10–14 days.',
                'doctor_signs': [
                    'Any ulcer that fails to heal within 10–14 days or keeps growing larger',
                    'High fever, severe trouble swallowing, or spreading ulcers inside throat/gums',
                    'Unusually painful recurrent ulcers (may need Vitamin B12 / iron testing)',
                    'Hard painless lump or bleeding sore in the mouth'
                ],
                'safety_note': 'Use a soft-bristled toothbrush gently around sore spots.',
                'cta': 'Consult General Physician'
            },
            'hi': {
                'title': 'मुंह के छालों (Mouth Ulcers) से राहत के उपाय',
                'remedies': [
                    'आधे गिलास पानी में आधा चम्मच बेकिंग सोडा या हल्का नमक मिलाकर दिन में 2–3 बार कुल्ले करें।',
                    'छालों पर शुद्ध नारियल तेल, देसी घी या थोड़ा शहद हल्के से लगाएं जिससे जलन कम हो।',
                    'ठंडा छाछ, नारियल पानी पिएं और बिना मिर्च वाला नरम भोजन (दही-चावल, केला) खाएं।',
                    'छाले ठीक होने तक चाय-कॉफी, खट्टी व तीखी-तली चीजें न खाएं।'
                ],
                'duration_days': '4 से 7 दिन',
                'duration_guidance': 'यह देखभाल 4 से 7 दिन करें। सामान्य छाले 1 हफ्ते में ठीक हो जाते हैं; यदि 10–14 दिन में न भरें, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    '10–14 दिन से अधिक समय तक छाला ठीक न होना या लगातार बढ़ना',
                    'छालों के साथ तेज बुखार आना या निगलने में भारी कठिनाई',
                    'हर महीने बार-बार छाले होना (विटामिन B12 या आयरन जांच जरूरी)',
                    'मुंह में सख्त गांठ या छाले से लगातार खून आना'
                ],
                'safety_note': 'मुलायम ब्रश का उपयोग करें और छाले पर रगड़ से बचें।',
                'cta': 'डॉक्टर से मिलें'
            },
            'mr': {
                'title': 'तोंड येणे (तोंडातील फोड) घरगुती उपाय',
                'remedies': [
                    'अर्ध्या ग्लास पाण्यात चिमूटभर खाण्याचा सोडा किंवा थोडे मीठ टाकून दिवसातून २–३ वेळा हलक्या गुळण्या करा.',
                    'फोडावर शुद्ध खोबरेल तेल, साजूक तूप किंवा थोडा मध लावल्यास जळजळ कमी होते.',
                    'थंड ताक, नारळपाणी प्या आणि तिखट नसलेला मऊ आहार (दही-भात, केळे) घ्या.',
                    'बरे होईपर्यंत कडक, अति गरम, आंबट आणि मसालेदार पदार्थ टाळा.'
                ],
                'duration_days': '४ ते ७ दिवस',
                'duration_guidance': 'हा थंड आहार आणि गुळण्या ४ ते ७ दिवस करा. १०–१४ दिवसांत फोड न भरल्यास डॉक्टरांना दाखवा.',
                'doctor_signs': [
                    '१०–१४ दिवसांपेक्षा जास्त काळ फोड कायम राहणे किंवा वाढणे',
                    'सोबत ताप येणे किंवा गिळताना खूप त्रास होणे',
                    'वारंवार तोंड येणे (व्हिटॅमिन B12 किंवा लोहाची कमतरता तपासणे आवश्यक)',
                    'तोंडात कडक गाठ जाणवणे किंवा फोडातून रक्त येणे'
                ],
                'safety_note': 'मऊ टूथब्रश वापरा आणि फोडांना इजा होऊ देऊ नका.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'urinary_burning',
        'keywords': [
            'urinary burning', 'burning urine', 'urine burning', 'burning urination', 'painful urination', 'uti',
            'urinary infection', 'urine infection', 'peshab mein jalan',
            'laghvi', 'पेशाब में जलन', 'लघवीला जळजळ', 'लघवी जळजळ', 'लघवीला त्रास'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Mild Urinary Burning & Hydration Support',
                'remedies': [
                    'Drink plenty of clean plain water (8–12 glasses daily) plus coconut water or barley water to flush bacteria and dilute urine.',
                    'Never hold urine — empty your bladder completely whenever you feel the urge.',
                    'Drink unsweetened cranberry juice or cooling coriander-seed (dhaniya) soaked water.',
                    'Maintain clean, dry personal hygiene with loose cotton undergarments and avoid coffee/spicy/fizzy drinks.'
                ],
                'duration_days': '1 to 2 days',
                'duration_guidance': 'Hydrate well for 24 to 48 hours. Because urinary burning often indicates a urinary tract infection (UTI) needing targeted urine testing, visit a doctor if not fully relieved within 2 days.',
                'doctor_signs': [
                    'Fever, chills, nausea/vomiting, or pain in lower back / side (possible kidney infection — see doctor same day)',
                    'Blood visible in urine (pink/red/cloudy foul-smelling urine)',
                    'Severe lower pelvic pain or inability to pass urine',
                    'Burning lasting more than 48 hours or occurring during pregnancy'
                ],
                'safety_note': 'Do not take leftover antibiotics without a urine routine/culture test.',
                'cta': 'Consult General Physician'
            },
            'hi': {
                'title': 'पेशाब में हल्की जलन के लिए पानी व देखभाल',
                'remedies': [
                    'दिन में 8–12 गिलास सादा पानी, नारियल पानी या जौ (Barley) का पानी पिएं ताकि संक्रमण बाहर निकल सके।',
                    'पेशाब कभी न रोकें — दबाव महसूस होते ही बाथरूम जाएं।',
                    'रात भर भिगोए धनिया के बीजों का पानी या बिना चीनी वाला छाछ पिएं।',
                    'सूती व साफ अंडरगारमेंट्स पहनें और कॉफी, सोडा व तेज मिर्च से बचें।'
                ],
                'duration_days': '1 से 2 दिन',
                'duration_guidance': '24 से 48 घंटे भरपूर पानी पिएं। पेशाब में जलन अक्सर UTI संक्रमण से होती है — यदि 2 दिन में पूरी राहत न मिले, तो पेशाब की जांच के लिए डॉक्टर से मिलें।',
                'doctor_signs': [
                    'बुखार, ठंड लगना, उल्टी या कमर के पीछे/बगल में दर्द (तुरंत डॉक्टर को दिखाएं)',
                    'पेशाब में खून आना या बहुत गाढ़ा/बदबूदार पेशाब',
                    'पेशाब रुक जाना या पेट के निचले हिस्से में तेज दर्द',
                    '48 घंटे से अधिक जलन रहना या गर्भावस्था में यह लक्षण होना'
                ],
                'safety_note': 'बिना यूरिन टेस्ट और डॉक्टर की सलाह के पुरानी एंटीबायोटिक न खाएं।',
                'cta': 'डॉक्टर से परामर्श लें'
            },
            'mr': {
                'title': 'लघवीला सौम्य जळजळ होत असल्यास काळजी',
                'remedies': [
                    'दिवसातून ८–१२ ग्लास स्वच्छ पाणी, नारळपाणी किंवा धणे भिजवलेले पाणी भरपूर प्या.',
                    'लघवी कधीही रोखून ठेवू नका — वेळोवेळी लघवीला जा.',
                    'थंड ताक किंवा जिरे-धणे उकळून थंड केलेले पाणी प्या.',
                    'सैल सुती कपडे वापरा, स्वच्छता राखा आणि चहा-कॉफी, कोल्ड्रिंक्स व तिखट पदार्थ टाळा.'
                ],
                'duration_days': '१ ते २ दिवस',
                'duration_guidance': '२४ ते ४८ तास भरपूर पाणी प्या. लघवीत जळजळ अनेकदा UTI संसर्गामुळे असते — २ दिवसांत पूर्ण बरे न वाटल्यास लघवी तपासणीसाठी डॉक्टरांना भेटा.',
                'doctor_signs': [
                    'ताप, थंडी वाजणे, उलट्या किंवा पाठीच्या कंबरेत दुखणे (आजच डॉक्टरांना दाखवा)',
                    'लघवीतून रक्त पडणे किंवा खूप गढूळ व दुर्गंधीयुक्त लघवी होणे',
                    'लघवी अडकणे किंवा ओटीपोटात तीव्र वेदना होणे',
                    '४८ तासांपेक्षा जास्त जळजळ राहणे किंवा गर्भवती असताना त्रास होणे'
                ],
                'safety_note': 'तपासणीशिवाय कोणतीही जुनी अँटीबायोटिक गोळी घेऊ नका.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'period_pain',
        'keywords': [
            'period pain', 'periods', 'period', 'menstrual cramps', 'menstrual pain', 'menstrual',
            'menstruation', 'menses', 'period cramps', 'mahavari', 'pali dukh',
            'पीरियड दर्द', 'पीरियड्स', 'पीरियड', 'मासिक धर्म', 'मासिक पाळी', 'पाळीतील पोटदुखी', 'पाळी'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Menstrual Cramps (Period Pain) Comfort Care',
                'remedies': [
                    'Place a warm heating pad or hot water bag over your lower belly or lower back for 15–20 minutes.',
                    'Sip warm ginger-ajwain herbal tea or warm water and stay well hydrated to reduce bloating cramps.',
                    'Try gentle relaxation or light stretching/walking, and rest well.',
                    'Choose warm nutritious meals and limit excessive salt, caffeine, and cold fizzy drinks.'
                ],
                'duration_days': '2 to 3 days',
                'duration_guidance': 'Follow warmth and rest remedies during the first 2 to 3 days of flow. If pain disrupts daily activities every cycle or fails to ease after 3 days, consult a doctor.',
                'doctor_signs': [
                    'Very heavy bleeding soaking a pad every 1–2 hours or passing large clots',
                    'Severe sudden cramping that does not ease with heat/rest or occurs outside periods',
                    'Fever, foul-smelling discharge, or fainting / extreme dizziness',
                    'Pain progressively worsening cycle after cycle (consult Gynecologist / Physician)'
                ],
                'safety_note': 'Ensure heating pads are wrapped comfortably to avoid skin burns.',
                'cta': 'Consult Doctor / Gynecologist Care'
            },
            'hi': {
                'title': 'मासिक धर्म (पीरियड्स) के दर्द से राहत के उपाय',
                'remedies': [
                    'पेट के निचले हिस्से या कमर पर 15–20 मिनट गुनगुने पानी की थैली से सिकाई करें।',
                    'अदरक या अजवाइन वाली गुनगुनी हर्बल चाय और पर्याप्त सादा पानी पिएं।',
                    'हल्की स्ट्रेचिंग या धीमी वॉक करें और शरीर को पर्याप्त आराम दें।',
                    'गर्म व पौष्टिक भोजन लें तथा ज्यादा नमक, कॉफी व कोल्ड ड्रिंक्स से बचें।'
                ],
                'duration_days': '2 से 3 दिन',
                'duration_guidance': 'माहवारी के शुरुआती 2 से 3 दिन यह सिकाई और आराम करें। यदि हर महीने बहुत तेज दर्द हो या 3 दिन बाद भी कम न हो, तो डॉक्टर से मिलें।',
                'doctor_signs': [
                    'बहुत अधिक रक्तस्राव (हर 1–2 घंटे में पैड भर जाना या बड़े थक्के आना)',
                    'असहनीय दर्द जो सिकाई से कम न हो या पीरियड्स के बिना भी रहे',
                    'तेज बुखार, दुर्गंधयुक्त स्राव या चक्कर व बेहोशी महसूस होना',
                    'हर चक्र में दर्द का लगातार बढ़ते जाना (स्त्री रोग विशेषज्ञ से जांच कराएं)'
                ],
                'safety_note': 'गर्म पानी की थैली को सीधे त्वचा पर ज्यादा गर्म न रखें, कपड़े में लपेटें।',
                'cta': 'डॉक्टर से सलाह लें'
            },
            'mr': {
                'title': 'मासिक पाळीतील पोटदुखीवर आरामदायी उपाय',
                'remedies': [
                    'ओटीपोटावर किंवा कंबरेवर १५–२० मिनिटे गरम पाण्याच्या पिशवीने हलका शेक घ्या.',
                    'आले किंवा ओवा टाकलेला कोमट काढा आणि भरपूर पाणी प्या.',
                    'हलके स्ट्रेचिंग किंवा शांत विश्रांती घ्या.',
                    'गरम, पौष्टिक आहार घ्या आणि जास्त मीठ, कॉफी व थंड सोडा पेये टाळा.'
                ],
                'duration_days': '२ ते ३ दिवस',
                'duration_guidance': 'पाळीच्या पहिल्या २ ते ३ दिवसांत हा शेक आणि विश्रांती घ्या. दर महिन्याला असह्य वेदना होत असतील किंवा ३ दिवसांनंतरही न थांबल्यास डॉक्टरांना भेटा.',
                'doctor_signs': [
                    'खूप जास्त रक्तस्राव (दर १–२ तासांनी पॅड बदलावा लागणे किंवा मोठ्या गाठी पडणे)',
                    'असह्य वेदना ज्या शेकानेही कमी होत नाहीत',
                    'ताप येणे, दुर्गंधीयुक्त स्त्राव किंवा चक्कर येऊन भोवळ येणे',
                    'दर महिन्याला त्रास वाढत जाणे (स्त्रीरोग तज्ज्ञांचा सल्ला घ्या)'
                ],
                'safety_note': 'गरम पाण्याची पिशवी कापडात गुंडाळून वापरा जेणेकरून त्वचेला चटका बसणार नाही.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'insomnia',
        'keywords': [
            'insomnia', 'sleepless', 'cannot sleep', 'cant sleep', "can't sleep", 'trouble sleeping', 'lack of sleep',
            'sleeplessness', 'sleep problem',
            'nind nahi', 'neend nahi', 'zop yet nahi', 'jhop yet nahi', 'zop nahi', 'jhop nahi',
            'नींद नहीं', 'निद्रानाश', 'झोप येत नाही', 'झोपेची समस्या'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Sleeplessness (Insomnia) & Sleep Hygiene',
                'remedies': [
                    'Turn off phones, TV, and bright screens at least 45–60 minutes before bedtime.',
                    'Sip a cup of warm milk (with a pinch of nutmeg/jaiphal) or soothing chamomile tea 30 minutes before sleep.',
                    'Practice slow deep breathing (inhale 4s, hold 4s, exhale 6s) and wash feet with lukewarm water before lying down.',
                    'Avoid tea, coffee, heavy dinners, and daytime naps after 3 PM.'
                ],
                'duration_days': '5 to 7 days',
                'duration_guidance': 'Follow consistent sleep hygiene every night for 5 to 7 days. If sleeplessness lasts beyond 1–2 weeks or causes severe daytime exhaustion, consult a doctor.',
                'doctor_signs': [
                    'Insomnia persisting past 2 weeks and disrupting work or daily safety',
                    'Loud snoring with gasping/choking episodes during sleep (sleep apnea check)',
                    'Persistent sadness, panic, or racing anxious thoughts',
                    'Restless legs or nighttime pain waking you repeatedly'
                ],
                'safety_note': 'Never take sleeping pills without a physician prescription.',
                'cta': 'Consult Doctor'
            },
            'hi': {
                'title': 'नींद न आने (अनिद्रा) के घरेलू उपाय',
                'remedies': [
                    'सोने से 45–60 मिनट पहले मोबाइल, टीवी और तेज रोशनी बंद कर दें।',
                    'सोने से 30 मिनट पहले हल्का गुनगुना दूध (चुटकी भर जायफल डालकर) या हर्बल चाय लें।',
                    'बिस्तर पर जाने से पहले गुनगुने पानी से पैर धोएं और 5 मिनट गहरी धीमी सांस लेने का अभ्यास करें।',
                    'दोपहर 3 बजे के बाद चाय-कॉफी और रात में बहुत भारी भोजन से बचें।'
                ],
                'duration_days': '5 से 7 दिन',
                'duration_guidance': 'नियमित सोने का समय रखकर 5 से 7 दिन यह दिनचर्या अपनाएं। यदि 1–2 सप्ताह से अधिक नींद न आए, तो डॉक्टर से परामर्श लें।',
                'doctor_signs': [
                    '2 सप्ताह से अधिक समय तक अनिद्रा रहना और दिन में भारी थकान होना',
                    'नींद में तेज खर्राटों के साथ अचानक सांस रुकने या दम घुटने जैसा लगना',
                    'लगातार उदासी, घबराहट या बहुत अधिक मानसिक तनाव रहना',
                    'रात में पैरों में बेचैनी या दर्द के कारण बार-बार नींद खुलना'
                ],
                'safety_note': 'बिना डॉक्टर की सलाह के नींद की कोई भी गोली न लें।',
                'cta': 'डॉक्टर से परामर्श लें'
            },
            'mr': {
                'title': 'झोप न येण्यावर (निद्रानाश) घरगुती उपाय',
                'remedies': [
                    'झोपण्यापूर्वी ४५–६० मिनिटे मोबाईल, टीव्ही आणि प्रखर उजेड बंद करा.',
                    'झोपण्यापूर्वी ३० मिनिटे कोमट दूध (चिमूटभर जायफळ घालून) किंवा शांत हर्बल काढा घ्या.',
                    'झोपताना पाय कोमट पाण्याने धुवा आणि ५ मिनिटे दीर्घ व संथ श्वासोच्छ्वास करा.',
                    'दुपारी ३ नंतर चहा-कॉफी घेणे आणि रात्री खूप उशिरा जड जेवण करणे टाळा.'
                ],
                'duration_days': '५ ते ७ दिवस',
                'duration_guidance': 'ही झोपेची शिस्त ५ ते ७ दिवस पाळा. १–२ आठवड्यांपेक्षा जास्त दिवस झोप येत नसल्यास डॉक्टरांचा सल्ला घ्या.',
                'doctor_signs': [
                    '२ आठवड्यांपेक्षा जास्त झोप न येणे आणि दिवसा थकवा जाणवणे',
                    'झोपेत मोठ्या घोरण्यासोबत श्वास अडखळल्यासारखे वाटणे',
                    'सतत उदास वाटणे, भीती किंवा अति मानसिक ताण जाणवणे',
                    'रात्री पायांत अस्वस्थता किंवा दुखण्यामुळे वारंवार जाग येणे'
                ],
                'safety_note': 'डॉक्टरांच्या सल्ल्याशिवाय झोपेच्या गोळ्या कधीही घेऊ नका.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    },
    {
        'id': 'minor_wound',
        'keywords': [
            'minor cut', 'small cut', 'cut', 'cuts', 'scrape', 'scrapes', 'scratch', 'scratches',
            'minor wound', 'wound', 'wounds', 'bruise', 'bruises', 'injury', 'injured',
            'jakham', 'jakhma', 'zakham', 'zakhma', 'jakhmi', 'zakhmi', 'kharchat', 'kharchatle',
            'khorach', 'kharonch', 'ghav', 'ghaav', 'mukamar', 'muka mar', 'chot', 'chaku lagla',
            'जखम', 'जख्म', 'घाव', 'खरचट', 'खरचटणे', 'मुकामार', 'हल्की चोट', 'खरोंच'
        ],
        'specialist': 'General Physician',
        'content': {
            'en': {
                'title': 'Minor Cut, Scrape & Bruise First Aid',
                'remedies': [
                    'Wash your hands first, then rinse the minor cut gently under cool clean running water to remove dirt.',
                    'Press gently with clean sterile gauze or cloth for 5–10 minutes until mild oozing stops.',
                    'Keep the area clean, apply a simple soothing antiseptic cream or thin petroleum jelly layer, and cover with a clean bandage.',
                    'Apply a wrapped cool pack for 15 minutes over closed bruises to limit swelling.'
                ],
                'duration_days': '3 to 5 days',
                'duration_guidance': 'Keep clean and change dressing daily for 3 to 5 days. If healing stalls or redness spreads, see a doctor.',
                'doctor_signs': [
                    'Deep/gaping cut needing stitches or bleeding that fails to stop after 10 minutes of firm pressure (go to ER / call 108)',
                    'Spreading redness, warmth, swelling, pus, or fever (signs of infection)',
                    'Wound caused by a rusty/dirty metal object or animal bite (requires Tetanus / Rabies doctor visit immediately)',
                    'Numbness or trouble moving nearby fingers/toes'
                ],
                'safety_note': 'Never apply turmeric powder, mud, or ash inside an open wound as it can cause infection.',
                'cta': 'Consult Doctor / Clinic'
            },
            'hi': {
                'title': 'हल्की चोट, खरोंच और छोटे घाव की प्राथमिक देखभाल',
                'remedies': [
                    'पहले हाथ धोएं, फिर खरोंच या छोटे कट को साफ बहते ठंडे पानी से धोकर मिट्टी साफ करें।',
                    'साफ रुई या पट्टी से 5–10 मिनट हल्का दबाव देकर हल्का रक्तस्राव रोकें।',
                    'साधारण एंटीसेप्टिक क्रीम लगाकर साफ पट्टी बांधें और रोज पट्टी बदलें।',
                    'नील पड़ने या बंद गुम चोट पर कपड़े में लिपटी बर्फ से 15 मिनट सिकाई करें।'
                ],
                'duration_days': '3 से 5 दिन',
                'duration_guidance': '3 से 5 दिन रोज साफ-सफाई व पट्टी करें। यदि लालिमा बढ़े या घाव न भरे, तो डॉक्टर को दिखाएं।',
                'doctor_signs': [
                    'गहरा कट जिसमें टांकों की जरूरत हो या 10 मिनट दबाने पर भी खून न रुके (तुरंत अस्पताल जाएं)',
                    'घाव के चारों ओर सूजन, लालिमा, गर्माहट, मवाद या बुखार आना',
                    'जंग लगे लोहे से कट या जानवर के काटने का घाव (तुरंत टिटनेस/रेबीज टीका लगवाएं)',
                    'चोट के पास सुन्नपन या उंगलियां हिलाने में परेशानी'
                ],
                'safety_note': 'खुले घाव में हल्दी, राख या मिट्टी बिल्कुल न भरें — इससे संक्रमण हो सकता है।',
                'cta': 'डॉक्टर से मिलें'
            },
            'mr': {
                'title': 'किरकोळ जखम, खरचटणे व मुकामार प्रथमोपचार',
                'remedies': [
                    'आधी हात स्वच्छ धुवा, नंतर जखम वाहत्या स्वच्छ थंड पाण्याने धुऊन माती व कचरा साफ करा.',
                    'स्वच्छ कापडाने किंवा गॉझने ५–१० मिनिटे हलका दाब देऊन रक्त थांबवा.',
                    'साधी जंतुनाशक क्रीम लावून स्वच्छ पट्टी बांधा आणि दररोज पट्टी बदला.',
                    'त्वचेखाली मुकामार/सूज असल्यास कापडात गुंडाळलेल्या बर्फाने १५ मिनिटे शेक घ्या.'
                ],
                'duration_days': '३ ते ५ दिवस',
                'duration_guidance': '३ ते ५ दिवस दररोज स्वच्छता आणि पट्टी करा. जखम बरी न झाल्यास किंवा लालसरपणा वाढल्यास डॉक्टरांना दाखवा.',
                'doctor_signs': [
                    'खोल जखम (टाके लागण्यासारखी) किंवा १० मिनिटे दाब देऊनही रक्त न थांबणे (तात्काळ रुग्णालयात जा)',
                    'जखमेभोवती सूज, लालसरपणा, गरमपणा, पू किंवा ताप येणे',
                    'गंजलेल्या लोखंडामुळे जखम होणे किंवा कुत्रा/प्राणी चावणे (त्वरित धनुर्वात/रेबीज लस घ्या)',
                    'जखमेजवळ बधीरपणा किंवा बोटे हलवण्यास त्रास होणे'
                ],
                'safety_note': 'उघड्या जखमेवर हळद, माती किंवा राख लावू नका — त्यामुळे संसर्ग होऊ शकतो.',
                'cta': 'डॉक्टरांचा सल्ला घ्या'
            }
        }
    }
]


_PAIN_STEMS = (
    'pain', 'ache', 'hurt', 'hurting', 'throbbing', 'sore', 'burn', 'burning',
    'dukh', 'dukhat', 'dukht', 'dukhate', 'dukhi', 'dukhav', 'dukhtay', 'dukhtoy', 'dukhte',
    'dard', 'jaljal', 'jalan', 'khavkhav', 'kharash', 'swelling', 'sujan', 'suj',
    'दुख', 'दर्द', 'वेदना', 'जळजळ', 'जलन', 'खवखव', 'खराश', 'सूज', 'ठणक'
)

_BODY_PART_ROUTING = [
    (('head', 'forehead', 'skull', 'dok', 'doka', 'doke', 'doko', 'dokya', 'sir', 'sar', 'kapal', 'matha',
      'डोक', 'डोके', 'डोकं', 'सिर', 'सर', 'माथा'), 'headache'),
    (('throat', 'tonsil', 'ghasa', 'ghas', 'gala', 'gale', 'galaa',
      'घसा', 'घशा', 'गला', 'गले', 'गळा'), 'cold_sore_throat'),
    (('stomach', 'belly', 'abdomen', 'abdominal', 'tummy', 'pet', 'pot', 'pota', 'potat',
      'पोट', 'पोटा', 'पोटात', 'पेट'), 'stomach_pain'),
    (('tooth', 'teeth', 'gum', 'gums', 'molar', 'daat', 'dat', 'dad', 'daadh', 'dant',
      'दात', 'दाता', 'दाढ', 'दांत', 'मसूड'), 'toothache'),
    (('ear', 'ears', 'kaan', 'kan', 'कान', 'काना', 'कानात'), 'ear_pain'),
    (('eye', 'eyes', 'eyelid', 'dole', 'dola', 'doly', 'aankh', 'ankh',
      'डोळ', 'डोळे', 'आंख', 'आँख'), 'eye_strain'),
    (('urine', 'urinary', 'pee', 'bladder', 'peshab', 'laghvi',
      'लघवी', 'पेशाब'), 'urinary_burning'),
    (('body', 'back', 'neck', 'shoulder', 'knee', 'knees', 'joint', 'joints', 'leg', 'arm', 'muscle',
      'foot', 'ankle', 'hand', 'wrist', 'finger', 'payala', 'payat', 'payacha', 'paya', 'hatala', 'hatat', 'haat',
      'ang', 'anga', 'path', 'paath', 'kambar', 'kamar', 'gudgh', 'sandh', 'badan', 'pay',
      'अंग', 'पाठ', 'कंबर', 'कमर', 'गुडघ', 'सांध', 'बदन', 'पाय', 'पाया', 'हात'), 'body_pain'),
]


def check_emergency(user_text):
    text_lower = user_text.lower()
    for trigger in EMERGENCY_TRIGGERS:
        if trigger in text_lower:
            return True, trigger
    return False, None


def get_emergency_response(lang='en'):
    if lang == 'mr':
        msg = (
            "🚨 **तातडीची वैद्यकीय आणीबाणी सूचना!** 🚨\n\n"
            "आपण नमूद केलेली लक्षणे गंभीर असू शकतात. कृपया वेळ न दवडता त्वरित वैद्यकीय मदत मिळवा:\n\n"
            "• **तातडीची रुग्णवाहिका: 108 वर त्वरित कॉल करा**\n"
            "• **राष्ट्रीय आपत्कालीन सेवा: 112**\n"
            "• **महाराष्ट्र आरोग्य सल्ला हेल्पलाइन: 104**\n\n"
            "रुग्णाला तातडीने जवळच्या शासकीय किंवा मोठ्या रुग्णालयाच्या अतिदक्षता विभागात (ICU/Emergency) दाखल करा. रुग्णाला एकटे सोडू नका."
        )
        return {
            'is_emergency': True,
            'response': msg,
            'spoken_text': "तातडीची वैद्यकीय आणीबाणी सूचना! कृपया वेळ न दवडता तात्काळ १०८ किंवा ११२ वर रुग्णवाहिकेसाठी कॉल करा आणि रुग्णाला जवळच्या रुग्णालयात न्या.",
            'action_link': '/facilities',
            'action_text': 'जवळचे २४x७ आपत्कालीन रुग्णालय शोधा'
        }
    elif lang == 'hi':
        msg = (
            "🚨 **आपातकालीन चिकित्सा चेतावनी!** 🚨\n\n"
            "आपके द्वारा बताए गए लक्षण अत्यंत गंभीर हो सकते हैं। कृपया बिना किसी देरी के तुरंत आपातकालीन सहायता लें:\n\n"
            "• **एम्बुलेंस हेल्पलाइन: 108 पर तुरंत कॉल करें**\n"
            "• **राष्ट्रीय आपातकालीन नंबर: 112**\n"
            "• **स्वास्थ्य हेल्पलाइन: 104**\n\n"
            "मरीज को तुरंत निकटतम आपातकालीन अस्पताल ले जाएं। मरीज को अकेला न छोड़ें।"
        )
        return {
            'is_emergency': True,
            'response': msg,
            'spoken_text': "आपातकालीन चिकित्सा चेतावनी! कृपया बिना किसी देरी के तुरंत 108 या 112 पर एम्बुलेंस के लिए कॉल करें और मरीज को निकटतम अस्पताल ले जाएं।",
            'action_link': '/facilities',
            'action_text': 'निकटतम 24x7 आपातकालीन अस्पताल देखें'
        }
    else:
        msg = (
            "🚨 **MEDICAL EMERGENCY ALERT!** 🚨\n\n"
            "The symptoms described may indicate an urgent, life-threatening condition. Please take immediate action:\n\n"
            "• **Call 108 for Emergency Ambulance Services immediately**\n"
            "• **National Emergency Helpline: 112**\n"
            "• **Health Information Helpline: 104**\n\n"
            "Proceed without delay to the nearest hospital Emergency Room or Trauma Centre. Do not drive yourself; seek immediate assistance."
        )
        return {
            'is_emergency': True,
            'response': msg,
            'spoken_text': "Medical Emergency Alert! Please call 108 or 112 for an emergency ambulance immediately and proceed to the nearest hospital emergency room.",
            'action_link': '/facilities',
            'action_text': 'Locate Nearest 24x7 Emergency Hospital'
        }


def _keyword_in_query(query_lower: str, keyword: str) -> bool:
    """Match ASCII phrases with word boundaries to avoid substring collisions; Devanagari uses substring."""
    if keyword.isascii():
        return bool(re.search(r'(?<![a-z0-9])' + re.escape(keyword) + r'(?![a-z0-9])', query_lower))
    return keyword in query_lower


def _get_remedy_by_id(condition_id: str):
    for entry in HOME_REMEDIES_DB:
        if entry['id'] == condition_id:
            return entry
    return None


def find_home_remedy_entry(query_lower: str):
    """Return best-matching condition entry via longest matched keyword or body-part+pain fallback."""
    best_entry = None
    best_len = 0
    for entry in HOME_REMEDIES_DB:
        for kw in entry['keywords']:
            if _keyword_in_query(query_lower, kw) and len(kw) > best_len:
                best_entry = entry
                best_len = len(kw)
    if best_entry is not None:
        return best_entry

    # Phonetic / spoken natural-speech fallback (handles Romanized Marathi/Hindi like "maz dok dukhat ahe")
    has_symptom_stem = any(
        (re.search(r'(?<![a-z0-9])' + re.escape(stem), query_lower) if stem.isascii() else stem in query_lower)
        for stem in _PAIN_STEMS
    )
    if has_symptom_stem:
        for part_tokens, target_id in _BODY_PART_ROUTING:
            for tok in part_tokens:
                matched = (
                    re.search(r'(?<![a-z0-9])' + re.escape(tok) + r'(?![a-z0-9])', query_lower)
                    if tok.isascii()
                    else tok in query_lower
                )
                if matched:
                    return _get_remedy_by_id(target_id)
    return None


def _format_remedy_response(entry: dict, lang: str) -> dict:
    """Build formatted text, clean voice script, and structured remedy card for UI rendering."""
    loc_lang = lang if lang in ('en', 'hi', 'mr') else 'en'
    block = entry['content'][loc_lang]
    specialist = entry.get('specialist', 'General Physician')

    remedies_bullets = "\n".join(f"• {item}" for item in block['remedies'])
    signs_bullets = "\n".join(f"• {item}" for item in block['doctor_signs'])

    if loc_lang == 'mr':
        header_remedy = f"🌿 **{block['title']} — घरगुती उपाय:**"
        header_days = f"⏳ **किती दिवस करावे ({block['duration_days']}):**"
        header_signs = "🩺 **ही लक्षणे दिसल्यास तात्काळ डॉक्टरांकडे जा:**"
        note_label = "ℹ️ **महत्त्वाची सूचना:**"
        spoken = (
            f"{block['title']} साठी घरगुती उपाय. "
            + " ".join(block['remedies']) + " "
            + f"{block['duration_guidance']} "
            + "जर आपल्याला खालील लक्षणे दिसली तर तात्काळ डॉक्टरांना भेटा: "
            + ", ".join(block['doctor_signs']) + "."
        )
    elif loc_lang == 'hi':
        header_remedy = f"🌿 **{block['title']} — घरेलू उपाय:**"
        header_days = f"⏳ **कितने दिन करें ({block['duration_days']}):**"
        header_signs = "🩺 **ये लक्षण दिखने पर डॉक्टर को जरूर दिखाएं:**"
        note_label = "ℹ️ **सावधानी:**"
        spoken = (
            f"{block['title']} के लिए घरेलू उपाय। "
            + " ".join(block['remedies']) + " "
            + f"{block['duration_guidance']} "
            + "यदि आपको ये लक्षण दिखाई दें तो तुरंत डॉक्टर के पास जाएं: "
            + ", ".join(block['doctor_signs']) + "।"
        )
    else:
        header_remedy = f"🌿 **{block['title']} — Home Remedies:**"
        header_days = f"⏳ **How Many Days to Follow ({block['duration_days']}):**"
        header_signs = "🩺 **Signs to Watch — Visit a Doctor If You Notice:**"
        note_label = "ℹ️ **Safety Note:**"
        spoken = (
            f"Home remedies for {block['title']}. "
            + " ".join(block['remedies']) + " "
            + f"{block['duration_guidance']} "
            + "Visit a doctor if you notice any of these warning signs: "
            + ", ".join(block['doctor_signs']) + "."
        )

    formatted_text = (
        f"{header_remedy}\n{remedies_bullets}\n\n"
        f"{header_days}\n{block['duration_guidance']}\n\n"
        f"{header_signs}\n{signs_bullets}\n\n"
        f"{note_label} {block['safety_note']}"
    )

    from urllib.parse import quote
    return {
        'is_emergency': False,
        'response': formatted_text,
        'spoken_text': spoken,
        'action_link': f"/doctors?specialization={quote(specialist)}",
        'action_text': block['cta'],
        'remedy_card': {
            'condition_id': entry['id'],
            'title': block['title'],
            'remedies': block['remedies'],
            'duration_days': block['duration_days'],
            'duration_guidance': block['duration_guidance'],
            'doctor_signs': block['doctor_signs'],
            'safety_note': block['safety_note'],
            'recommended_specialist': specialist,
        }
    }


def _remedy_overview_response(lang: str) -> dict:
    if lang == 'mr':
        return {
            'is_emergency': False,
            'response': (
                "🌿 **सामान्य आजारांसाठी घरगुती उपाय मार्गदर्शक:**\n\n"
                "तुम्ही मला खालीलपैकी कोणत्याही त्रासाविषयी टाइप करून किंवा **माइकने बोलून** विचारू शकता:\n"
                "• खोकला, सर्दी, घसा दुखणे, कानदुखी\n"
                "• सौम्य ताप, डोकेदुखी, चक्कर किंवा अशक्तपणा\n"
                "• अ‍ॅसिडिटी (पित्त), गॅसेस, पोटदुखी, उलट्या, जुलाब, बद्धकोष्ठता\n"
                "• अंगदुखी, पाठदुखी, मुरगळणे, किरकोळ जखम\n"
                "• त्वचेवर पुरळ, डोळ्यांची जळजळ, दातदुखी, तोंड येणे, लघवीला जळजळ, झोप न येणे\n\n"
                "प्रत्येक त्रासासाठी मी **घरगुती उपाय**, **किती दिवस करावे**, आणि **कोणती लक्षणे दिसल्यास डॉक्टरांकडे जावे** हे सांगेन."
            ),
            'spoken_text': "सामान्य आजारांसाठी घरगुती उपाय जाणून घेण्यासाठी मला खोकला, सर्दी, ताप, डोकेदुखी, अ‍ॅसिडिटी, उलट्या, जुलाब, कानदुखी किंवा अंगदुखी यापैकी कोणताही त्रास सांगा. मी किती दिवस उपाय करावे आणि डॉक्टरांकडे कधी जावे हे ही सांगेन.",
            'action_link': '/doctors',
            'action_text': 'तज्ज्ञ डॉक्टर पहा'
        }
    elif lang == 'hi':
        return {
            'is_emergency': False,
            'response': (
                "🌿 **सामान्य बीमारियों के लिए घरेलू उपाय गाइड:**\n\n"
                "आप नीचे दी गई किसी भी समस्या के बारे में लिखकर या **आवाज (माइक) से बोलकर** पूछ सकते हैं:\n"
                "• खांसी, सर्दी-जुकाम, गले में खराश, कान दर्द\n"
                "• हल्का बुखार, सिरदर्द, चक्कर या कमजोरी\n"
                "• एसिडिटी, गैस, पेट दर्द, उल्टी, लूज मोशन (दस्त), कब्ज\n"
                "• कमर/बदन दर्द, हल्की मोच, छोटी चोट\n"
                "• त्वचा की खुजली, आंखों में जलन, दांत दर्द, मुंह के छाले, पेशाब में जलन, अनिद्रा\n\n"
                "मैं आपको हर समस्या के **सुरक्षित घरेलू उपाय**, **कितने दिन तक करना है**, और **किन लक्षणों पर डॉक्टर को दिखाना है** यह बताऊंगा।"
            ),
            'spoken_text': "सामान्य बीमारियों के घरेलू उपाय जानने के लिए मुझे खांसी, सर्दी, बुखार, सिरदर्द, एसिडिटी, उल्टी, दस्त, कमजोरी या बदन दर्द में से किसी भी लक्षण के बारे में बताएं। मैं उपाय कितने दिन करें और कब डॉक्टर के पास जाएं, यह भी बताऊंगा।",
            'action_link': '/doctors',
            'action_text': 'डॉक्टर खोजें'
        }
    else:
        return {
            'is_emergency': False,
            'response': (
                "🌿 **Home Remedies & Doctor Care Guide:**\n\n"
                "Type or **speak using the microphone** about any everyday symptom such as:\n"
                "• Cough, Common Cold, Sore Throat, Earache\n"
                "• Mild Fever, Headache, Weakness, or Dizziness\n"
                "• Acidity, Gas, Stomach Pain, Vomiting, Diarrhea, Constipation\n"
                "• Body Ache, Back Pain, Minor Sprain, Minor Cut\n"
                "• Skin Rash, Eye Strain, Toothache, Mouth Ulcers, Urinary Burning, or Insomnia\n\n"
                "For each condition, I will tell you **step-by-step home remedies**, **how many days to follow them**, and **exact warning signs to visit a doctor**."
            ),
            'spoken_text': "Ask or speak any everyday symptom like cough, cold, fever, headache, acidity, vomiting, diarrhea, weakness, ear pain, body pain, or skin rash. I will guide you with home remedies, how many days to try them, and warning signs when you should visit a doctor.",
            'action_link': '/doctors',
            'action_text': 'Browse Doctors'
        }


def process_assistant_query(query, lang='en', user_name='Patient'):
    query_clean = query.strip()
    query_lower = query_clean.lower()

    # Step 1: Emergency Check
    is_emerg, _ = check_emergency(query_clean)
    if is_emerg:
        return get_emergency_response(lang)

    # Step 2: Medication prescription guardrail (bypass only if explicitly asking for home/natural remedies)
    asking_home_remedy = any(m in query_lower for m in REMEDY_INTENT_MARKERS)
    if not asking_home_remedy and any(k in query_lower for k in PRESCRIPTION_KEYWORDS):
        if lang == 'mr':
            msg = (
                "⚠️ **औषध सुरक्षेचा नियम:**\n"
                "मी एक शैक्षणिक डिजिटल सहाय्यक आहे आणि वैद्यकीय नियमांनुसार थेट औषधे सुचवू किंवा बदलू शकत नाही. चुकीचे औषध आरोग्यास धोकादायक ठरू शकते.\n\n"
                "कृपया अचूक तपासणी आणि प्रिस्क्रिप्शनसाठी आमच्या **'डॉक्टर शोधा व अपॉइंटमेंट'** सुविधेचा वापर करून तज्ज्ञ डॉक्टरांशी संपर्क साधा."
            )
            return {
                'is_emergency': False,
                'response': msg,
                'spoken_text': "मी थेट औषध किंवा गोळ्या सुचवू शकत नाही. कृपया सुरक्षित प्रिस्क्रिप्शनसाठी तज्ज्ञ डॉक्टरांचा सल्ला घ्या.",
                'action_link': '/doctors',
                'action_text': 'तज्ज्ञ डॉक्टर शोधा'
            }
        elif lang == 'hi':
            msg = (
                "⚠️ **दवा सुरक्षा नियम:**\n"
                "मैं एक शैक्षणिक एआई सहायक हूँ और चिकित्सा सुरक्षा नियमों के तहत किसी भी दवा या खुराक (Dose) का सुझाव नहीं दे सकता।\n\n"
                "सुरक्षित व सही उपचार के लिए कृपया हमारे **'डॉक्टर खोजें एवं अपॉइंटमेंट'** सेक्शन में जाकर पंजीकृत चिकित्सक से परामर्श लें।"
            )
            return {
                'is_emergency': False,
                'response': msg,
                'spoken_text': "चिकित्सा सुरक्षा नियमों के कारण मैं सीधे कोई दवा या खुराक नहीं बता सकता। कृपया सही इलाज के लिए डॉक्टर से परामर्श लें।",
                'action_link': '/doctors',
                'action_text': 'डॉक्टर अपॉइंटमेंट बुक करें'
            }
        else:
            msg = (
                "⚠️ **Medication Safety Protocol:**\n"
                "As an educational healthcare assistant, I am not permitted to prescribe medications, suggest dosages, or modify existing treatments.\n\n"
                "Safe treatment requires clinical diagnosis by a certified doctor. You can find verified specialists and book an appointment right on our platform."
            )
            return {
                'is_emergency': False,
                'response': msg,
                'spoken_text': "As an educational assistant, I cannot prescribe medicines or dosages. Please consult a certified doctor on our platform for safe treatment.",
                'action_link': '/doctors',
                'action_text': 'Book Doctor Consultation'
            }

    # Step 3: Home Remedies & Symptom Care Advisor (checked BEFORE generic 'doctor' navigation
    # so questions like "remedies for cough and when to visit doctor" show clinical guidance!)
    remedy_entry = find_home_remedy_entry(query_lower)
    if remedy_entry:
        return _format_remedy_response(remedy_entry, lang)

    if asking_home_remedy:
        return _remedy_overview_response(lang)

    # Step 4: Platform Navigation & Feature Queries
    if any(k in query_lower for k in ['appointment', 'book doctor', 'doctor', 'अपॉइंटमेंट', 'डॉक्टर', 'वैद्य']):
        if lang == 'mr':
            return {
                'is_emergency': False,
                'response': (
                    "🩺 **डॉक्टर अपॉइंटमेंट कशी बुक करावी?**\n\n"
                    "1. वर दिलेल्या मेनूमधून **'डॉक्टर्स'** पर्यायावर क्लिक करा.\n"
                    "2. आपल्या गरजेनुसार तज्ज्ञ (उदा. हृदयरोगतज्ज्ञ, बालरोगतज्ज्ञ) किंवा शहर निवडा.\n"
                    "3. डॉक्टरांचे प्रोफाइल, अनुभव आणि फी पाहून सोयीची वेळ (Time Slot) निवडा.\n"
                    "4. 'Book Appointment' वर क्लिक करून त्वरित पुष्टी मिळवा."
                ),
                'spoken_text': "डॉक्टर अपॉइंटमेंट बुक करण्यासाठी डॉक्टर्स पेजवर जा, आपले तज्ज्ञ डॉक्टर आणि वेळ निवडा आणि बुक अपॉइंटमेंटवर क्लिक करा.",
                'action_link': '/doctors',
                'action_text': 'डॉक्टर यादी पहा'
            }
        elif lang == 'hi':
            return {
                'is_emergency': False,
                'response': (
                    "🩺 **डॉक्टर अपॉइंटमेंट कैसे बुक करें?**\n\n"
                    "1. नेविगेशन बार में **'डॉक्टर्स'** पेज पर जाएं।\n"
                    "2. अपनी बीमारी या विशेषज्ञता (कार्डियोलॉजिस्ट, फिजिशियन आदि) अनुसार फ़िल्टर करें।\n"
                    "3. डॉक्टर की योग्यता, शुल्क और समय स्लॉट चुनकर 'Book Appointment' पर क्लिक करें।"
                ),
                'spoken_text': "डॉक्टर अपॉइंटमेंट बुक करने के लिए डॉक्टर्स पेज पर जाएं, विशेषज्ञ चुनें और उपलब्ध समय स्लॉट पर बुक अपॉइंटमेंट दबाएं।",
                'action_link': '/doctors',
                'action_text': 'डॉक्टर खोजें'
            }
        else:
            return {
                'is_emergency': False,
                'response': (
                    "🩺 **How to Book a Doctor Consultation:**\n\n"
                    "1. Navigate to the **'Doctors'** page in the top menu.\n"
                    "2. Filter by specialization (Cardiologist, Pulmonologist, etc.) or location.\n"
                    "3. Select your preferred date and time slot.\n"
                    "4. Confirm booking to instantly track your appointment on your Patient Dashboard."
                ),
                'spoken_text': "To book a doctor consultation, go to the Doctors page, filter by specialization or location, choose a date and time slot, and confirm your booking.",
                'action_link': '/doctors',
                'action_text': 'Explore Doctors'
            }

    if any(k in query_lower for k in ['report', 'blood test', 'cbc', 'ocr', 'अहवाल', 'रिपोर्ट', 'रक्त चाचणी']):
        if lang == 'mr':
            return {
                'is_emergency': False,
                'response': (
                    "📋 **वैद्यकीय अहवाल (Medical Report) कसा समजून घ्यावा?**\n\n"
                    "आमच्या **'अहवाल विश्लेषण' (Report Analyzer)** टूलमध्ये:\n"
                    "• आपल्या रक्त तपासणीचा PDF किंवा फोटो अपलोड करा.\n"
                    "• आमचे स्मार्ट OCR तंत्रज्ञान हिमोग्लोबिन, साखर, कोलेस्ट्रॉल, क्रिएटिनिन यांसारखे महत्त्वाचे घटक वेगळे करते.\n"
                    "• सामान्य मर्यादेपेक्षा (Reference Range) कमी किंवा जास्त असलेले आकडे सोप्या मराठी भाषेत समजावून सांगते."
                ),
                'spoken_text': "तुमचा मेडिकल रिपोर्ट समजून घेण्यासाठी रिपोर्ट विश्लेषक पेजवर PDF किंवा फोटो अपलोड करा. आमची प्रणाली मुख्य घटक सोप्या मराठीत समजावून सांगते.",
                'action_link': '/reports',
                'action_text': 'अहवाल अपलोड करा'
            }
        elif lang == 'hi':
            return {
                'is_emergency': False,
                'response': (
                    "📋 **मेडिकल रिपोर्ट कैसे समझें?**\n\n"
                    "हमारे **'रिपोर्ट विश्लेषक' (Report Analyzer)** में:\n"
                    "• अपनी ब्लड टेस्ट रिपोर्ट की फोटो या PDF अपलोड करें।\n"
                    "• सिस्टम स्वचालित रूप से हीमोग्लोबिन, शुगर, किडनी व लिवर टेस्ट के मान निकालता है।\n"
                    "• कौन से मान सामान्य हैं और कौन से अधिक/कम, यह सरल हिंदी भाषा में समझाया जाता है।"
                ),
                'spoken_text': "अपनी मेडिकल रिपोर्ट समझने के लिए रिपोर्ट विश्लेषक में पीडीएफ या फोटो अपलोड करें। सिस्टम मुख्य जांच मान निकालकर सरल हिंदी में समझाएगा।",
                'action_link': '/reports',
                'action_text': 'रिपोर्ट अपलोड करें'
            }
        else:
            return {
                'is_emergency': False,
                'response': (
                    "📋 **How to Understand Your Medical Reports:**\n\n"
                    "Using our **Report Analyzer**:\n"
                    "• Upload a PDF or clear photo of your lab test.\n"
                    "• Our OCR system detects clinical parameters (Hb, Sugar, Creatinine, Cholesterol, etc.).\n"
                    "• Values outside standard biological reference ranges are highlighted with plain-language explanations in English, Hindi, and Marathi."
                ),
                'spoken_text': "Upload a PDF or clear photo in our Report Analyzer to extract key biomarkers and get clear reference-range explanations.",
                'action_link': '/reports',
                'action_text': 'Analyze Lab Report'
            }

    if any(k in query_lower for k in ['3d', 'anatomy', 'organ', 'heart', 'lungs', 'शरीर', 'अवयव', 'हार्ट', 'फेफड़ा', 'मेंदू']):
        if lang == 'mr':
            return {
                'is_emergency': False,
                'response': (
                    "🫀 **इंटरॲक्टिव्ह 3D मानवी शरीर (3D Anatomy):**\n\n"
                    "आमच्या 3D मानवी शरीर मॉडेलद्वारे आपण मेंदू, हृदय, फुफ्फुसे, यकृत, जठर आणि मूत्रपिंड या अवयवांची रचना पाहू शकता.\n"
                    "कोणत्याही अवयवावर क्लिक करून त्याचे कार्य आणि संबंधित आजारांची शैक्षणिक माहिती मिळवा."
                ),
                'spoken_text': "इंटरॲक्टिव्ह ३डी मानवी शरीर विभागात आपण मेंदू, हृदय, फुफ्फुसे, यकृत आणि हाडांची ३डी रचना फिरवून पाहू शकता.",
                'action_link': '/anatomy',
                'action_text': '3D ॲनाटॉमी पाहा'
            }
        elif lang == 'hi':
            return {
                'is_emergency': False,
                'response': (
                    "🫀 **इंटरएक्टिव 3D मानव शरीर (3D Anatomy):**\n\n"
                    "हमारे 3D विज़ुअलाइज़र में आप मस्तिष्क, हृदय, फेफड़े, लिवर, आमाशय और किडनी को 360 डिग्री घुमाकर देख सकते हैं।\n"
                    "किसी भी अंग पर क्लिक करके उसके कार्य और उससे जुड़ी बीमारियों की जानकारी प्राप्त करें।"
                ),
                'spoken_text': "इंटरएक्टिव 3D शरीर रचना में आप मस्तिष्क, हृदय, फेफड़े, लिवर और किडनी को 3D में घुमाकर देख सकते हैं।",
                'action_link': '/anatomy',
                'action_text': '3D शरीर एक्सप्लोर करें'
            }
        else:
            return {
                'is_emergency': False,
                'response': (
                    "🫀 **Interactive 3D Anatomy Visualizer:**\n\n"
                    "Explore key human organs in full 3D: Brain, Heart, Lungs, Liver, Kidneys, and Stomach.\n"
                    "Rotate, zoom, and select any organ to inspect its anatomical role and associated common diseases with multilingual educational guides."
                ),
                'spoken_text': "Explore major human organs, bones, and vessels in interactive 3D and click any organ to learn its role and related conditions.",
                'action_link': '/anatomy',
                'action_text': 'Explore 3D Anatomy'
            }

    if any(k in query_lower for k in ['scheme', 'ayushman', 'pmjay', 'mjpjay', 'insurance', 'योजना', 'विमा', 'आयुष्मान']):
        if lang == 'mr':
            return {
                'is_emergency': False,
                'response': (
                    "🏛️ **शासकीय आरोग्य योजना व विमा सहाय्य:**\n\n"
                    "• **आयुष्मान भारत (PM-JAY):** देशभरात ₹५ लाख प्रति कुटुंब मोफत कॅशलेस उपचार.\n"
                    "• **महात्मा ज्योतिराव फुले योजना (MJPJAY):** महाराष्ट्रातील पिवळे/केशरी शिधापत्रिकाधारकांना ₹५ लाखांपर्यंत मोफत शस्त्रक्रिया.\n"
                    "• **जन औषधी केंद्र:** ५०% ते ९०% स्वस्त जेनेरिक औषधे.\n"
                    "आमच्या 'आरोग्य योजना' पेजवर पात्रता तपासा आणि थेट अधिकृत पोर्टलची लिंक मिळवा."
                ),
                'spoken_text': "आयुष्मान भारत आणि महात्मा फुले जन आरोग्य योजनेंतर्गत पाच लाख रुपयांपर्यंत मोफत कॅशलेस उपचार मिळतात. अधिक माहिती योजना पेजवर पाहा.",
                'action_link': '/schemes',
                'action_text': 'योजनांची माहिती पहा'
            }
        elif lang == 'hi':
            return {
                'is_emergency': False,
                'response': (
                    "🏛️ **सरकारी स्वास्थ्य योजनाएं एवं बीमा:**\n\n"
                    "• **आयुष्मान भारत (PM-JAY):** प्रति परिवार प्रति वर्ष ₹5 लाख का मुफ्त कैशलेस इलाज।\n"
                    "• **प्रधानमंत्री सुरक्षित मातृत्व अभियान:** हर माह 9 तारीख को गर्भवती महिलाओं की मुफ्त जांच।\n"
                    "• **जन औषधि केंद्र:** 50% से 90% सस्ती दवाइयां।\n"
                    "विस्तृत पात्रता, दस्तावेज और आधिकारिक लिंक के लिए हमारे 'योजनाएं' पेज पर जाएं।"
                ),
                'spoken_text': "आयुष्मान भारत और राज्य स्वास्थ्य योजनाओं के तहत प्रति परिवार 5 लाख रुपये तक का मुफ्त कैशलेस इलाज उपलब्ध है।",
                'action_link': '/schemes',
                'action_text': 'योजनाएं देखें'
            }
        else:
            return {
                'is_emergency': False,
                'response': (
                    "🏛️ **Government Healthcare Schemes & Insurance:**\n\n"
                    "• **Ayushman Bharat (PM-JAY):** ₹5 Lakhs annual cashless cover per family across empaneled hospitals.\n"
                    "• **State Schemes (MJPJAY):** Comprehensive cashless surgical cover in Maharashtra.\n"
                    "• **PM Jan Aushadhi:** Quality generic medications at 50-90% savings.\n"
                    "Check eligibility, required documents, and verified application portals in our Schemes directory."
                ),
                'spoken_text': "Explore Ayushman Bharat PM-JAY, Maharashtra MJPJAY, and Jan Aushadhi generic medicine centers in our Schemes directory.",
                'action_link': '/schemes',
                'action_text': 'View Government Schemes'
            }

    # Default friendly multilingual healthcare + home remedy prompt
    if lang == 'mr':
        return {
            'is_emergency': False,
            'response': (
                f"नमस्कार {user_name}! मी आपला स्मार्ट व्हॉइस आरोग्य सहाय्यक आहे.\n\n"
                "मी खालील गोष्टींमध्ये मदत करू शकतो:\n"
                "• **सामान्य आजारांवर घरगुती उपाय** (उदा. खोकला, ताप, सर्दी, अ‍ॅसिडिटी), किती दिवस करावे आणि डॉक्टरांकडे कधी जावे\n"
                "• डॉक्टरांची माहिती व अपॉइंटमेंट बुकिंग\n"
                "• रक्त तपासणी अहवाल (Report) समजून घेणे\n"
                "• 3D मानवी शरीर रचना व शासकीय आरोग्य योजना\n\n"
                "तुम्ही टाइप करून किंवा 🎙️ **माइक बटणावर क्लिक करून** आपला प्रश्न विचारू शकता!"
            ),
            'spoken_text': f"नमस्कार {user_name}! मी आपला आरोग्य सहाय्यक आहे. आपण मला घरगुती उपाय, आजाराची लक्षणे, डॉक्टर अपॉइंटमेंट किंवा रक्त अहवालाबद्दल बोलून किंवा टाइप करून विचारू शकता.",
            'action_link': '/doctors',
            'action_text': 'वैद्यकीय सेवा सुरू करा'
        }
    elif lang == 'hi':
        return {
            'is_emergency': False,
            'response': (
                f"नमस्ते {user_name}! मैं आपका स्मार्ट वॉइस स्वास्थ्य मित्र हूँ।\n\n"
                "मैं आपकी इन विषयों में सहायता कर सकता हूँ:\n"
                "• **सामान्य बीमारियों के घरेलू उपाय** (जैसे खांसी, जुकाम, बुखार, एसिडिटी), कितने दिन करें और कब डॉक्टर को दिखाएं\n"
                "• विशेषज्ञ डॉक्टर खोजें और अपॉइंटमेंट लें\n"
                "• ब्लड टेस्ट रिपोर्ट को सरल भाषा में समझें\n"
                "• 3D मानव शरीर और सरकारी स्वास्थ्य योजनाएं\n\n"
                "आप लिखकर या 🎙️ **माइक बटन दबाकर** बोलकर भी अपना सवाल पूछ सकते हैं!"
            ),
            'spoken_text': f"नमस्ते {user_name}! मैं आपका स्वास्थ्य मित्र हूँ। आप मुझे खांसी, बुखार जैसे घरेलू उपाय, लक्षण, डॉक्टर अपॉइंटमेंट या रिपोर्ट के बारे में बोलकर या लिखकर पूछ सकते हैं।",
            'action_link': '/doctors',
            'action_text': 'स्वास्थ्य सेवाएं देखें'
        }
    else:
        return {
            'is_emergency': False,
            'response': (
                f"Hello {user_name}! I am your Smart Voice Healthcare Navigator.\n\n"
                "I can assist you with:\n"
                "• **Home remedies for everyday symptoms** (cough, cold, fever, acidity, headache, etc.), how many days to try them, and when to see a doctor\n"
                "• Finding verified doctors & booking consultations\n"
                "• Interpreting your blood test & medical reports\n"
                "• Exploring 3D Human Anatomy & Ayushman Bharat / MJPJAY schemes\n\n"
                "Type below or tap the 🎙️ **microphone button** to speak your question!"
            ),
            'spoken_text': f"Hello {user_name}! I am your voice healthcare navigator. Ask me about home remedies for symptoms like cough or fever, how many days to follow them, when to visit a doctor, or how to use Medikiosk.",
            'action_link': '/doctors',
            'action_text': 'Explore Services'
        }


def _normalize_pcm_wav_if_quiet(wav_bytes: bytes):
    """Detect silence (max amplitude < 40) and normalize quiet 16-bit PCM WAVs for better STT accuracy."""
    import array
    import wave

    try:
        with wave.open(io.BytesIO(wav_bytes), 'rb') as wf:
            params = wf.getparams()
            if params.sampwidth != 2:
                return wav_bytes, False
            pcm = array.array('h')
            pcm.frombytes(wf.readframes(params.nframes))
    except Exception:
        return None, False

    if len(pcm) == 0:
        return wav_bytes, True

    max_amp = max((abs(s) for s in pcm), default=0)
    if max_amp < 40:
        return wav_bytes, True

    if max_amp >= 18000:
        return wav_bytes, False

    gain = min(15.0, 24000.0 / float(max_amp))
    boosted = array.array('h', (max(-32768, min(32767, int(s * gain))) for s in pcm))
    out_buf = io.BytesIO()
    with wave.open(out_buf, 'wb') as out_wf:
        out_wf.setparams(params)
        out_wf.writeframes(boosted.tobytes())
    return out_buf.getvalue(), False


def transcribe_voice_wav(wav_bytes: bytes, lang: str = 'en') -> dict:
    """Transcribe a 16kHz PCM WAV buffer into text in EN/HI/MR for browsers without Web Speech."""
    if not wav_bytes or len(wav_bytes) < 100:
        return {'success': False, 'status': 400, 'error': 'Empty or invalid audio recording.'}

    normalized_bytes, is_silent = _normalize_pcm_wav_if_quiet(wav_bytes)
    if normalized_bytes is None:
        return {'success': False, 'status': 400, 'error': 'Unsupported audio format; expected PCM WAV.'}
    if is_silent:
        return {'success': False, 'status': 422, 'error': 'Microphone captured silence (0% audio). Please check your mic.'}

    try:
        import speech_recognition as sr
    except ImportError:
        return {'success': False, 'status': 503, 'error': 'Speech recognition module is not installed.'}

    loc = (lang or 'en').lower()
    if loc == 'mr':
        locales = ['mr-IN', 'en-IN']
    elif loc == 'hi':
        locales = ['hi-IN', 'en-IN']
    else:
        locales = ['en-IN']

    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(normalized_bytes)) as source:
            audio_data = recognizer.record(source)
    except Exception:
        return {'success': False, 'status': 400, 'error': 'Unsupported audio format; expected PCM WAV.'}

    last_unknown = False
    for locale in locales:
        try:
            transcript = recognizer.recognize_google(audio_data, language=locale)
            if transcript and transcript.strip():
                return {'success': True, 'status': 200, 'transcript': transcript.strip(), 'locale': locale}
        except sr.UnknownValueError:
            last_unknown = True
            continue
        except sr.RequestError:
            return {'success': False, 'status': 503, 'error': 'Voice transcription service temporarily unreachable.'}
        except Exception:
            return {'success': False, 'status': 500, 'error': 'Failed to process voice audio.'}

    if last_unknown:
        return {'success': False, 'status': 422, 'error': 'Could not hear clear speech. Please speak clearly near your mic.'}
    return {'success': False, 'status': 422, 'error': 'No speech recognized.'}


from collections import OrderedDict
import threading

_TTS_CACHE_LOCK = threading.Lock()
_TTS_MP3_CACHE = OrderedDict()
_TTS_VOICE_MAP = {
    'mr': 'mr-IN-AarohiNeural',
    'hi': 'hi-IN-SwaraNeural',
    'en': 'en-IN-NeerjaNeural',
}


def synthesize_speech_mp3(text: str, lang: str = 'en') -> dict:
    """Synthesize fluent EN/HI/MR neural voice MP3 via edge-tts with in-memory LRU caching."""
    clean_text = re.sub(r'[*#_`•🚨🌿⏳🩺ℹ️⚠️🎙️]+', ' ', (text or '')).strip()
    clean_text = re.sub(r'\s+', ' ', clean_text)[:900]
    if not clean_text:
        return {'success': False, 'status': 400, 'error': 'Text cannot be empty.'}

    loc = (lang or 'en').lower()
    if loc not in _TTS_VOICE_MAP:
        loc = 'en'
    voice_name = _TTS_VOICE_MAP[loc]
    cache_key = (loc, clean_text)

    with _TTS_CACHE_LOCK:
        cached = _TTS_MP3_CACHE.get(cache_key)
        if cached:
            _TTS_MP3_CACHE.move_to_end(cache_key)
            return {'success': True, 'status': 200, 'audio': cached}

    try:
        import asyncio
        import edge_tts
    except ImportError:
        return {'success': False, 'status': 503, 'error': 'Neural TTS engine is not installed.'}

    async def _gen():
        comm = edge_tts.Communicate(clean_text, voice_name)
        parts = []
        async for chunk in comm.stream():
            if chunk.get('type') == 'audio' and chunk.get('data'):
                parts.append(chunk['data'])
        return b''.join(parts)

    try:
        mp3_bytes = asyncio.run(_gen())
    except Exception:
        return {'success': False, 'status': 503, 'error': 'Neural TTS service unavailable.'}

    if not mp3_bytes:
        return {'success': False, 'status': 503, 'error': 'Empty audio generated.'}

    with _TTS_CACHE_LOCK:
        _TTS_MP3_CACHE[cache_key] = mp3_bytes
        if len(_TTS_MP3_CACHE) > 64:
            _TTS_MP3_CACHE.popitem(last=False)

    return {'success': True, 'status': 200, 'audio': mp3_bytes}
