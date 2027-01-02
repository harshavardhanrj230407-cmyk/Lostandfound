export type SupportedLang = "en" | "kn" | "hi";

export const LANG_OPTIONS: { code: SupportedLang; label: string }[] = [
  { code: "en", label: "EN" },
  { code: "kn", label: "ಕನ್ನಡ" },
  { code: "hi", label: "हिन्दी" },
];

const STORAGE_KEY = "findit_lang";

export const MESSAGES: Record<SupportedLang, Record<string, string>> = {
  en: {
    "nav.search": "My Reports",
    "nav.venues": "Venues",
    "nav.dashboard": "Dashboard",
    "nav.reportLost": "Report Lost",
    "nav.reportFound": "Report Found",
    "nav.matches": "Matches",
    "nav.notifications": "Alerts",
    "nav.claim": "Claim",
    "nav.chat": "Chat",
    "nav.handover": "Handover",
    "nav.profile": "Profile",
    "nav.admin": "Admin",
    "auth.signIn": "Sign in",
    "auth.signUp": "Sign up",
    "auth.signOut": "Sign out",
    "auth.forgotPassword": "Forgot password?",
    "common.loading": "Loading...",
    "common.submit": "Submit",
    "common.save": "Save changes",
    "common.cancel": "Cancel",
    "common.back": "Back",
    "nav.police": "PoliceLink",
    "nav.custody": "SafeCustody",
    "nav.assistant": "Assistant",
  },
  kn: {
    "nav.search": "ನನ್ನ ವರದಿಗಳು",
    "nav.venues": "ಸ್ಥಳಗಳು",
    "nav.dashboard": "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್",
    "nav.reportLost": "ಕಳೆದ ವರದಿ",
    "nav.reportFound": "ಸಿಕ್ಕ ವರದಿ",
    "nav.matches": "ಹೊಂದಾಣಿಕೆ",
    "nav.notifications": "ಸೂಚನೆಗಳು",
    "nav.claim": "ಹಕ್ಕು",
    "nav.chat": "ಚಾಟ್",
    "nav.handover": "ಹಸ್ತಾಂತರ",
    "nav.profile": "ಪ್ರೊಫೈಲ್",
    "nav.admin": "ನಿರ್ವಾಹಕ",
    "auth.signIn": "ಸೈನ್ ಇನ್",
    "auth.signUp": "ಸೈನ್ ಅಪ್",
    "auth.signOut": "ಸೈನ್ ಔಟ್",
    "auth.forgotPassword": "ಪಾಸ್‌ವರ್ಡ್ ಮರೆತಿದ್ದೀರಾ?",
    "common.loading": "ಲೋಡ್ ಆಗುತ್ತಿದೆ...",
    "common.submit": "ಸಲ್ಲಿಸಿ",
    "common.save": "ಬದಲಾವಣೆಗಳನ್ನು ಉಳಿಸಿ",
    "common.cancel": "ರದ್ದುಮಾಡಿ",
    "common.back": "ಹಿಂದೆ",
    "nav.police": "ಪೊಲೀಸ್‌ಲಿಂಕ್",
    "nav.custody": "ಸುರಕ್ಷಿತ ವಶ",
    "nav.assistant": "ಸಹಾಯಕ",
  },
  hi: {
    "nav.search": "मेरी रिपोर्ट",
    "nav.venues": "स्थान",
    "nav.dashboard": "डैशबोर्ड",
    "nav.reportLost": "खोया रिपोर्ट",
    "nav.reportFound": "मिला रिपोर्ट",
    "nav.matches": "मिलान",
    "nav.notifications": "सूचनाएं",
    "nav.claim": "दावा",
    "nav.chat": "चैट",
    "nav.handover": "सुपुर्दगी",
    "nav.profile": "प्रोफ़ाइल",
    "nav.admin": "एडमिन",
    "auth.signIn": "साइन इन",
    "auth.signUp": "साइन अप",
    "auth.signOut": "साइन आउट",
    "auth.forgotPassword": "पासवर्ड भूल गए?",
    "common.loading": "लोड हो रहा है...",
    "common.submit": "जमा करें",
    "common.save": "बदलाव सहेजें",
    "common.cancel": "रद्द करें",
    "common.back": "वापस",
    "nav.police": "पुलिसलिंक",
    "nav.custody": "सेफकस्टडी",
    "nav.assistant": "सहायक",
  },
};

export function getStoredLanguage(): SupportedLang {
  if (typeof window === "undefined") return "en";
  try {
    const val = window.localStorage.getItem(STORAGE_KEY);
    if (val === "kn" || val === "hi" || val === "en") return val;
  } catch {
    // ignore storage access issues
  }
  return "en";
}

export function setStoredLanguage(lang: SupportedLang): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // ignore storage access issues
  }
}

export function t(lang: SupportedLang, key: string): string {
  return MESSAGES[lang]?.[key] ?? MESSAGES.en[key] ?? key;
}
