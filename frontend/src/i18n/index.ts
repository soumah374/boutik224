import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import { BRAND_NAME } from '../config/brand';
import fr from './fr.json';

// Français au départ ; soussou, poular et malinké s'ajouteront comme nouvelles ressources.
void i18n.use(initReactI18next).init({
  resources: { fr: { translation: fr } },
  lng: 'fr',
  fallbackLng: 'fr',
  // React échappe déjà ; `{{brand}}` est disponible dans tous les textes.
  interpolation: { escapeValue: false, defaultVariables: { brand: BRAND_NAME } },
  returnNull: false,
});

export default i18n;
