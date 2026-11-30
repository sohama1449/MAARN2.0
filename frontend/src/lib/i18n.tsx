import { createContext, useContext, useMemo, useState, type ReactNode } from "react";
import type { Lang } from "./types";

/** English-first UI with Marathi and Hindi for farmer-facing navigation and key labels. */
const dict: Record<string, Record<Lang, string>> = {
  dashboard: { en: "Dashboard", mr: "डॅशबोर्ड", hi: "डैशबोर्ड" },
  farms: { en: "Farms", mr: "शेत", hi: "खेत" },
  crops: { en: "Crop cycles", mr: "पीक चक्र", hi: "फसल चक्र" },
  calendar: { en: "Activities", mr: "शेतीकामे", hi: "कृषि कार्य" },
  inventory: { en: "Inputs & inventory", mr: "निविष्ठा साठा", hi: "इनपुट भंडार" },
  weather: { en: "Weather", mr: "हवामान", hi: "मौसम" },
  cropHealth: { en: "Crop health", mr: "पीक आरोग्य", hi: "फसल स्वास्थ्य" },
  analysis: { en: "AI farm analysis", mr: "AI शेत विश्लेषण", hi: "AI खेत विश्लेषण" },
  assistant: { en: "AI assistant", mr: "AI सहाय्यक", hi: "AI सहायक" },
  economics: { en: "Farm economics", mr: "शेती अर्थशास्त्र", hi: "खेती अर्थशास्त्र" },
  market: { en: "Market prices", mr: "बाजारभाव", hi: "मंडी भाव" },
  mandi: { en: "Digital Mandi", mr: "डिजिटल मंडी", hi: "डिजिटल मंडी" },
  knowledge: { en: "Knowledge base", mr: "ज्ञानसंग्रह", hi: "ज्ञानकोष" },
  notifications: { en: "Notifications", mr: "सूचना", hi: "सूचनाएं" },
  settings: { en: "Profile & settings", mr: "प्रोफाइल व सेटिंग्ज", hi: "प्रोफ़ाइल व सेटिंग्स" },
  logout: { en: "Log out", mr: "बाहेर पडा", hi: "लॉग आउट" },
  welcome: { en: "Welcome", mr: "स्वागत आहे", hi: "स्वागत है" },
  addFarm: { en: "Add farm", mr: "शेत जोडा", hi: "खेत जोड़ें" },
  noFarm: {
    en: "Your farm workspace is ready. Add your first farm to begin.",
    mr: "तुमचे शेत कार्यक्षेत्र तयार आहे. सुरू करण्यासाठी तुमचे पहिले शेत जोडा.",
    hi: "आपका खेत कार्यक्षेत्र तैयार है। शुरू करने के लिए अपना पहला खेत जोड़ें।",
  },
  noCrop: { en: "No crop cycles yet. Start one to track your crop from sowing to sale.", mr: "अजून पीक चक्र नाही. पेरणीपासून विक्रीपर्यंत नोंद ठेवण्यासाठी नवीन पीक सुरू करा.", hi: "अभी कोई फसल चक्र नहीं। बुवाई से बिक्री तक रिकॉर्ड रखने के लिए नई फसल शुरू करें।" },
  noAnalysis: {
    en: "Your analysis history will appear here after your first farm analysis.",
    mr: "पहिल्या शेत विश्लेषणानंतर तुमचा विश्लेषण इतिहास येथे दिसेल.",
    hi: "पहले खेत विश्लेषण के बाद आपका विश्लेषण इतिहास यहां दिखेगा।",
  },
  noListings: { en: "No produce listings are currently available.", mr: "सध्या कोणतीही शेतमाल यादी उपलब्ध नाही.", hi: "अभी कोई उपज सूची उपलब्ध नहीं है।" },
  upcoming: { en: "Upcoming activities", mr: "आगामी कामे", hi: "आगामी कार्य" },
  activeCrops: { en: "Active crops", mr: "चालू पिके", hi: "चालू फसलें" },
  recommendations: { en: "Recent AI recommendations", mr: "अलीकडील AI शिफारसी", hi: "हाल की AI सिफारिशें" },
  runAnalysis: { en: "Run AI analysis", mr: "AI विश्लेषण चालवा", hi: "AI विश्लेषण चलाएं" },
  ask: { en: "Ask", mr: "विचारा", hi: "पूछें" },
  askPlaceholder: { en: "Ask about your crop, weather, pests, prices…", mr: "तुमचे पीक, हवामान, कीड, भाव याबद्दल विचारा…", hi: "अपनी फसल, मौसम, कीट, भाव के बारे में पूछें…" },
  save: { en: "Save", mr: "जतन करा", hi: "सहेजें" },
  cancel: { en: "Cancel", mr: "रद्द करा", hi: "रद्द करें" },
  notAvailable: { en: "Not available", mr: "उपलब्ध नाही", hi: "उपलब्ध नहीं" },
  retry: { en: "Retry", mr: "पुन्हा प्रयत्न करा", hi: "फिर से कोशिश करें" },
};

export type TKey = keyof typeof dict;

interface I18n {
  lang: Lang;
  setLang: (l: Lang) => void;
  t: (k: TKey) => string;
}

const Ctx = createContext<I18n>({ lang: "en", setLang: () => {}, t: (k) => dict[k]?.en ?? String(k) });

export function I18nProvider({ initial, children }: { initial: Lang; children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(initial);
  const value = useMemo<I18n>(() => ({ lang, setLang, t: (k) => dict[k]?.[lang] ?? dict[k]?.en ?? String(k) }), [lang]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useI18n = () => useContext(Ctx);

export const LANG_OPTIONS: { value: Lang; label: string }[] = [
  { value: "en", label: "English" },
  { value: "mr", label: "मराठी" },
  { value: "hi", label: "हिंदी" },
];
