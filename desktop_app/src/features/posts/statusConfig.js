// Mirrors posts_store.DISPLAY_STATUSES (posts_store/store.py) -- keep in
// sync if a new status bucket is ever added there.
export const STATUS_FILTERS = [
  { value: null, label: "Toutes" },
  { value: "en_cours", label: "En cours" },
  { value: "en_attente", label: "En attente de validation" },
  { value: "rejete_en_revision", label: "Rejete (en revision)" },
  { value: "publie", label: "Publie" },
  { value: "erreur", label: "Erreur" },
];

export const STATUS_META = {
  en_cours: { label: "En cours", color: "#5c6bc0" },
  en_attente: { label: "En attente de validation", color: "#e8a33d" },
  rejete_en_revision: { label: "Rejete (en revision)", color: "#c0392b" },
  publie: { label: "Publie", color: "#2f9e44" },
  erreur: { label: "Erreur", color: "#8d99ae" },
};
