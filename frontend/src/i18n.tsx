import { createContext, useContext, useMemo, useState, type ReactNode } from "react";

export type Language = "en" | "te";

const copy: Record<Language, Record<string, string>> = {
  en: {
    overview: "Overview",
    appointments: "Appointments",
    profile: "My profile",
    records: "Health records",
    laboratory: "Laboratory",
    pharmacy: "Pharmacy",
    wards: "Wards",
    billing: "Billing",
    notifications: "Notifications",
    patients: "Patients",
    availability: "Availability",
    operations: "Operations",
    navigation: "Navigation",
    signOut: "Sign out",
    dashboard: "Dashboard",
    welcome: "Welcome",
    bookVisit: "Book an appointment",
    upcoming: "Upcoming visits",
    completed: "Completed visits",
    noAppointments: "No appointments yet",
    planned: "Planned",
    language: "Language",
    save: "Save changes",
    loading: "Loading...",
    retry: "Try again",
  },
  te: {
    overview: "సారాంశం",
    appointments: "అపాయింట్‌మెంట్‌లు",
    profile: "నా ప్రొఫైల్",
    records: "ఆరోగ్య రికార్డులు",
    laboratory: "ప్రయోగశాల",
    pharmacy: "ఫార్మసీ",
    wards: "వార్డులు",
    billing: "బిల్లింగ్",
    notifications: "నోటిఫికేషన్లు",
    patients: "రోగులు",
    availability: "అందుబాటు సమయాలు",
    operations: "ఆపరేషన్స్",
    navigation: "నావిగేషన్",
    signOut: "సైన్ అవుట్",
    dashboard: "డాష్‌బోర్డ్",
    welcome: "స్వాగతం",
    bookVisit: "అపాయింట్‌మెంట్ బుక్ చేయండి",
    upcoming: "రాబోయే సందర్శనలు",
    completed: "పూర్తైన సందర్శనలు",
    noAppointments: "ఇంకా అపాయింట్‌మెంట్‌లు లేవు",
    planned: "త్వరలో",
    language: "భాష",
    save: "మార్పులను భద్రపరచండి",
    loading: "లోడ్ అవుతోంది...",
    retry: "మళ్లీ ప్రయత్నించండి",
  },
};

interface LanguageContextValue {
  language: Language;
  setLanguage: (language: Language) => void;
  t: (key: string) => string;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [language, setLanguage] = useState<Language>(
    () => (localStorage.getItem("smartcare-language") === "te" ? "te" : "en"),
  );
  const value = useMemo(
    () => ({
      language,
      setLanguage: (next: Language) => {
        localStorage.setItem("smartcare-language", next);
        setLanguage(next);
      },
      t: (key: string) => copy[language][key] ?? copy.en[key] ?? key,
    }),
    [language],
  );
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const value = useContext(LanguageContext);
  if (!value) throw new Error("useLanguage must be used inside LanguageProvider");
  return value;
}
