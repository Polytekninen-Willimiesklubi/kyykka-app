import i18n from 'i18next';
import LanguageDetector from 'i18next-browser-languagedetector';
import Backend from 'i18next-http-backend';
import { initReactI18next } from 'react-i18next';

i18n
  .use(Backend)
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    // Finnish by default, regardless of the browser language. A language picked by the user
    // (query string or localStorage) still takes precedence.
    fallbackLng: 'fi',
    detection: { order: ['querystring', 'localStorage'] },
    defaultNS: 'common',
    interpolation: {
      escapeValue: false,
    },
  });

export default i18n;
