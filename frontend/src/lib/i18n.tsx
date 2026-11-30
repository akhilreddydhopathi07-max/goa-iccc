import { createContext, useContext, useState, type ReactNode } from 'react'

export type Lang = 'en' | 'hi' | 'mr' | 'kok'
export const LANGS: { code: Lang; label: string }[] = [
  { code: 'en', label: 'English' }, { code: 'kok', label: 'कोंकणी' }, { code: 'mr', label: 'मराठी' }, { code: 'hi', label: 'हिन्दी' },
]

// UI strings (RFP S04). Translations to be reviewed by GFS language officers before go-live.
const D: Record<string, Record<Lang, string>> = {
  app_title: { en: 'Goa Agni Rakhonn', hi: 'गोवा अग्नि राखण', mr: 'गोवा अग्नी राखण', kok: 'गोंय अग्नी राखण' },
  app_sub: { en: 'Integrated Goa Fire & Emergency Services Platform', hi: 'एकीकृत गोवा अग्निशमन एवं आपातकालीन सेवा प्लेटफ़ॉर्म', mr: 'एकात्मिक गोवा अग्निशमन व आपत्कालीन सेवा प्लॅटफॉर्म', kok: 'एकवटीत गोंय उजो आनी आपत्कालीन सेवा प्लॅटफॉर्म' },
  dept: { en: 'Goa Fire & Emergency Services', hi: 'गोवा अग्निशमन एवं आपातकालीन सेवाएँ', mr: 'गोवा अग्निशमन व आपत्कालीन सेवा', kok: 'गोंय उजो आनी आपत्कालीन सेवा' },
  nav_dashboard: { en: 'Command Dashboard', hi: 'कमांड डैशबोर्ड', mr: 'कमांड डॅशबोर्ड', kok: 'कमांड डॅशबोर्ड' },
  nav_incidents: { en: 'Incidents', hi: 'घटनाएँ', mr: 'घटना', kok: 'घडणुको' },
  nav_call: { en: 'AI Call Logger', hi: 'एआई कॉल लॉगर', mr: 'एआय कॉल लॉगर', kok: 'एआय कॉल लॉगर' },
  nav_personnel: { en: 'Personnel', hi: 'कार्मिक', mr: 'कर्मचारी', kok: 'कर्मचारी' },
  nav_assets: { en: 'Fleet & Assets', hi: 'वाहन एवं संपत्ति', mr: 'वाहने व मालमत्ता', kok: 'गाडयो आनी मालमत्ता' },
  nav_records: { en: 'Records & DMS', hi: 'अभिलेख एवं दस्तावेज़', mr: 'अभिलेख व दस्तऐवज', kok: 'नोंदी आनी दस्तावेज' },
  nav_noc: { en: 'AI Fire NOC', hi: 'एआई फायर एनओसी', mr: 'एआय फायर एनओसी', kok: 'एआय फायर एनओसी' },
  nav_risk: { en: 'Fire Risk Prediction', hi: 'अग्नि जोखिम पूर्वानुमान', mr: 'आग धोका अंदाज', kok: 'उज्याचो धोको अदमास' },
  nav_field: { en: 'Field App', hi: 'फ़ील्ड ऐप', mr: 'फील्ड ॲप', kok: 'फील्ड ॲप' },
  nav_admin: { en: 'Platform & Governance', hi: 'प्लेटफ़ॉर्म एवं शासन', mr: 'प्लॅटफॉर्म व प्रशासन', kok: 'प्लॅटफॉर्म आनी कारभार' },
  sec_operations: { en: 'Operations', hi: 'संचालन', mr: 'कार्यवाही', kok: 'कारवाय' },
  sec_resources: { en: 'Resources', hi: 'संसाधन', mr: 'संसाधने', kok: 'साधनां' },
  sec_intelligence: { en: 'Intelligence', hi: 'इंटेलिजेंस', mr: 'बुद्धिमत्ता', kok: 'बुद्धिमत्ता' },
  sec_platform: { en: 'Platform', hi: 'प्लेटफ़ॉर्म', mr: 'प्लॅटफॉर्म', kok: 'प्लॅटफॉर्म' },
  active_incidents: { en: 'Active incidents', hi: 'सक्रिय घटनाएँ', mr: 'सक्रिय घटना', kok: 'सक्रिय घडणुको' },
  appliances_available: { en: 'Appliances available', hi: 'उपलब्ध वाहन', mr: 'उपलब्ध वाहने', kok: 'उपलब्ध गाडयो' },
  crew_on_duty: { en: 'Crew on duty', hi: 'ड्यूटी पर कर्मी', mr: 'कर्तव्यावरील कर्मचारी', kok: 'ड्युटीर कर्मचारी' },
  avg_response: { en: 'Avg response time', hi: 'औसत प्रतिक्रिया समय', mr: 'सरासरी प्रतिसाद वेळ', kok: 'सरासरी प्रतिसाद वेळ' },
  avg_control: { en: 'Avg time to control', hi: 'नियंत्रण का औसत समय', mr: 'नियंत्रणाची सरासरी वेळ', kok: 'नियंत्रणाचो सरासरी वेळ' },
  no_casualty: { en: 'Incidents without casualties', hi: 'बिना हताहत घटनाएँ', mr: 'जीवितहानीविना घटना', kok: 'जिवीतहानी नाशिल्ल्यो घडणुको' },
  new_incident: { en: 'New incident', hi: 'नई घटना', mr: 'नवीन घटना', kok: 'नवी घडणूक' },
  search: { en: 'Search', hi: 'खोजें', mr: 'शोधा', kok: 'सोदात' },
  logout: { en: 'Sign out', hi: 'साइन आउट', mr: 'बाहेर पडा', kok: 'भायर सरात' },
  sign_in: { en: 'Sign in', hi: 'साइन इन', mr: 'साइन इन', kok: 'भितर सरात' },
  username: { en: 'Username', hi: 'उपयोगकर्ता नाम', mr: 'वापरकर्ता नाव', kok: 'वापरप्याचें नांव' },
  password: { en: 'Password', hi: 'पासवर्ड', mr: 'पासवर्ड', kok: 'पासवर्ड' },
  status: { en: 'Status', hi: 'स्थिति', mr: 'स्थिती', kok: 'स्थिती' },
  station: { en: 'Station', hi: 'स्टेशन', mr: 'केंद्र', kok: 'केंद्र' },
  notifications: { en: 'Notifications', hi: 'सूचनाएँ', mr: 'सूचना', kok: 'सुचोवण्यो' },
  readiness: { en: 'Station readiness', hi: 'स्टेशन तत्परता', mr: 'केंद्र सज्जता', kok: 'केंद्र तयारी' },
  today_risk: { en: "Today's fire risk", hi: 'आज का अग्नि जोखिम', mr: 'आजचा आग धोका', kok: 'आयचो उज्याचो धोको' },
  nav_help: { en: 'Help & glossary', hi: 'सहायता व शब्दावली', mr: 'मदत व शब्दसूची', kok: 'मदत आनी शब्दावळ' },
  simple_view: { en: 'Simple', hi: 'सरल', mr: 'सोपे', kok: 'सोपें' },
  detailed_view: { en: 'Detailed', hi: 'विस्तृत', mr: 'सविस्तर', kok: 'सविस्तर' },
  synthetic: { en: 'DEMO · all data and connections are simulated', hi: 'डेमो · सभी डेटा और कनेक्शन नकली (सिम्युलेटेड) हैं', mr: 'डेमो · सर्व डेटा व जोडण्या नकली (सिम्युलेटेड) आहेत', kok: 'डेमो · सगळो डेटा आनी जोडण्यो नकली (सिम्युलेटेड)' },
  nav_console: { en: 'Watch Room Console', hi: 'वॉच रूम कंसोल', mr: 'वॉच रूम कन्सोल', kok: 'वॉच रूम कन्सोल' },
  calls: { en: 'Calls', hi: 'कॉल', mr: 'कॉल', kok: 'कॉल' },
  units: { en: 'Units', hi: 'वाहन इकाइयाँ', mr: 'वाहन तुकड्या', kok: 'गाडयो' },
  timeline: { en: 'Timeline', hi: 'समयरेखा', mr: 'वेळरेषा', kok: 'वेळरेखा' },
  st_sent: { en: 'Alert sent', hi: 'अलर्ट भेजा', mr: 'सूचना पाठवली', kok: 'सुचोवणी धाडली' },
  st_acknowledged: { en: 'Acknowledged', hi: 'स्वीकार किया', mr: 'स्वीकारले', kok: 'मान्य केलें' },
  st_en_route: { en: 'En route', hi: 'रास्ते में', mr: 'मार्गावर', kok: 'वाटेर' },
  st_on_scene: { en: 'On scene', hi: 'घटनास्थल पर', mr: 'घटनास्थळी', kok: 'जाग्यार' },
  st_released: { en: 'Released', hi: 'मुक्त', mr: 'मोकळे', kok: 'मोकळें' },
  no_reply: { en: 'No reply', hi: 'कोई जवाब नहीं', mr: 'उत्तर नाही', kok: 'जाप ना' },
  acknowledge: { en: 'Acknowledge', hi: 'स्वीकार करें', mr: 'स्वीकारा', kok: 'मान्य करात' },
  my_duty: { en: 'My duty', hi: 'मेरी ड्यूटी', mr: 'माझी ड्युटी', kok: 'म्हजी ड्युटी' },
  report_on_duty: { en: 'Report on duty', hi: 'ड्यूटी पर हाज़िर', mr: 'ड्युटीवर हजर', kok: 'ड्युटीर हाजीर' },
  go_off_duty: { en: 'Go off duty', hi: 'ड्यूटी समाप्त', mr: 'ड्युटी संपवा', kok: 'ड्युटी सोडात' },
  active_calls: { en: 'Active calls', hi: 'सक्रिय कॉल', mr: 'सक्रिय कॉल', kok: 'सक्रिय कॉल' },
  appliances_ready: { en: 'Appliances ready', hi: 'तैयार वाहन', mr: 'तयार वाहने', kok: 'तयार गाडयो' },
  photo_video: { en: 'Photo / video', hi: 'फ़ोटो / वीडियो', mr: 'फोटो / व्हिडिओ', kok: 'फोटो / व्हिडिओ' },
  our_appliances: { en: 'Our appliances', hi: 'हमारे वाहन', mr: 'आमची वाहने', kok: 'आमच्यो गाडयो' },
  no_active: { en: 'No active calls for your station.', hi: 'आपके स्टेशन के लिए कोई सक्रिय कॉल नहीं।', mr: 'आपल्या केंद्रासाठी सक्रिय कॉल नाहीत.', kok: 'तुमच्या केंद्राखातीर सक्रिय कॉल नात.' },
  briefing: { en: 'Crew briefing', hi: 'दल ब्रीफ़िंग', mr: 'पथक माहिती', kok: 'पथक माहिती' },
  caller_language: { en: "Caller's language", hi: 'कॉल करने वाले की भाषा', mr: 'कॉल करणाऱ्याची भाषा', kok: 'आपोवप्याची भास' },
  kit_complete: { en: 'Kit complete', hi: 'उपकरण पूरे', mr: 'साहित्य पूर्ण', kok: 'साहित्य पुराय' },
  kit_short: { en: 'Kit short', hi: 'उपकरण कम', mr: 'साहित्य कमी', kok: 'साहित्य उणें' },
}

const Ctx = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: (k: string) => string }>(null as any)

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>((localStorage.getItem('gfs_lang') as Lang) || 'en')
  const setLang = (l: Lang) => { localStorage.setItem('gfs_lang', l); setLangState(l) }
  const t = (k: string) => D[k]?.[lang] ?? D[k]?.en ?? k
  return <Ctx.Provider value={{ lang, setLang, t }}>{children}</Ctx.Provider>
}

export const useT = () => useContext(Ctx)
