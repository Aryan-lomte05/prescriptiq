import React, { createContext, useContext, useState, useEffect } from 'react';

// TODO: pa, gu, bn, ta, te currently fall back to English strings. 
// Full translations needed before these are demo-ready in their own language.

// Basic translations dictionary
const translations = {
  en: {
    greeting: "Good morning,",
    greetingMorning: "Good morning",
    greetingAfternoon: "Good afternoon",
    greetingEvening: "Good evening",
    activePrescriptions: "active prescriptions",
    nextDose: "Next Dose",
    taken: "Taken",
    skip: "Skip",
    savingsThisMonth: "Savings this month",
    scanPrescription: "Scan Prescription",
    recentPrescriptions: "Recent Prescriptions",
    addPrescription: "Add Prescription",
    photo: "Photo",
    voice: "Voice",
    manual: "Manual",
    readingPrescription: "Reading your prescription...",
    verifyMedicines: "Verify Medicines",
    generateCard: "Generate Transparency Card",
    youCouldSave: "You could save up to",
    acrossCourse: "across a typical course",
    viewCostBreakdown: "View Cost Breakdown",
    setReminders: "Set Reminders",
    disclaimer: "PrescriptIQ presents publicly available information from NPPA, PMBJP, and published healthcare literature. It does not provide diagnosis, clinical recommendations, or medicine substitution guidance. Always consult a licensed medical practitioner for healthcare decisions.",
  },
  hi: {
    greeting: "सुप्रभात,",
    greetingMorning: "सुप्रभात",
    greetingAfternoon: "नमस्कार",
    greetingEvening: "शुभ संध्या",
    activePrescriptions: "सक्रिय पर्चे",
    nextDose: "अगली खुराक",
    taken: "लिया",
    skip: "छोड़ें",
    savingsThisMonth: "इस महीने की बचत",
    scanPrescription: "पर्चा स्कैन करें",
    recentPrescriptions: "हाल के पर्चे",
    addPrescription: "पर्चा जोड़ें",
    photo: "फोटो",
    voice: "आवाज़",
    manual: "मैनुअल",
    readingPrescription: "आपका पर्चा पढ़ रहे हैं...",
    verifyMedicines: "दवाओं की जाँच करें",
    generateCard: "पारदर्शिता कार्ड बनाएँ",
    youCouldSave: "आप बचा सकते हैं",
    acrossCourse: "पूरे कोर्स में",
    viewCostBreakdown: "लागत विवरण देखें",
    setReminders: "रिमाइंडर सेट करें",
    disclaimer: "PrescriptIQ एनपीपीए, पीएमबीजेपी और प्रकाशित साहित्य से सार्वजनिक जानकारी प्रस्तुत करता है। यह निदान या नैदानिक सिफारिशें प्रदान नहीं करता है। हमेशा डॉक्टर से सलाह लें।",
  },
  mr: {
    greeting: "शुभ प्रभात,",
    greetingMorning: "शुभ प्रभात",
    greetingAfternoon: "नमस्कार",
    greetingEvening: "शुभ संध्या",
    activePrescriptions: "सक्रिय प्रिस्क्रिप्शन",
    nextDose: "पुढील डोस",
    taken: "घेतले",
    skip: "वगळा",
    savingsThisMonth: "या महिन्याची बचत",
    scanPrescription: "प्रिस्क्रिप्शन स्कॅन करा",
    recentPrescriptions: "अलीकडील प्रिस्क्रिप्शन",
    addPrescription: "प्रिस्क्रिप्शन जोडा",
    photo: "फोटो",
    voice: "आवाज",
    manual: "मॅन्युअल",
    readingPrescription: "तुमचे प्रिस्क्रिप्शन वाचत आहे...",
    verifyMedicines: "औषधे तपासा",
    generateCard: "पारदर्शकता कार्ड तयार करा",
    youCouldSave: "तुम्ही वाचवू शकता",
    acrossCourse: "संपूर्ण कोर्समध्ये",
    viewCostBreakdown: "खर्चाचा तपशील पहा",
    setReminders: "रिमाइंडर सेट करा",
    disclaimer: "PrescriptIQ सार्वजनिक माहिती सादर करते. हे निदान किंवा वैद्यकीय शिफारसी प्रदान करत नाही. नेहमी डॉक्टरांचा सल्ला घ्या.",
  }
};

const I18nContext = createContext();

export const I18nProvider = ({ children }) => {
  const [lang, setLang] = useState(localStorage.getItem('prescriptiq_lang') || 'en');

  useEffect(() => {
    localStorage.setItem('prescriptiq_lang', lang);
    document.documentElement.lang = lang;
  }, [lang]);

  const t = (key) => {
    return translations[lang]?.[key] || translations['en'][key] || key;
  };

  return (
    <I18nContext.Provider value={{ lang, setLang, t }}>
      {children}
    </I18nContext.Provider>
  );
};

export const useTranslation = () => useContext(I18nContext);
