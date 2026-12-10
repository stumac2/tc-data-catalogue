// Catalogue web config. For the internal rollout, fill these in (anon key is safe
// to expose for a read-only, RLS-protected API). Leave SUPABASE_URL empty to run
// the bundled demo (client-side search over demo-data.json).
window.CATALOGUE_CONFIG = {
  SUPABASE_URL: "",                 // e.g. https://xxxx.supabase.co
  SUPABASE_ANON_KEY: "",            // anon public key
  PORTAL_URL: "https://stumac2.github.io/Analytics-Portal/",
};
