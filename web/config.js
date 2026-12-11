// Catalogue web config. For the internal rollout, fill these in (anon key is safe
// to expose for a read-only, RLS-protected API). Leave SUPABASE_URL empty to run
// the bundled demo (client-side search over demo-data.json).
window.CATALOGUE_CONFIG = {
  SUPABASE_URL: "https://xvibetjdzueizqinsekf.supabase.co",
  SUPABASE_ANON_KEY: "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6Inh2aWJldGpkenVlaXpxaW5zZWtmIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTY4NTY0MjAsImV4cCI6MjExMjQzMjQyMH0.2pVFgZaLUCxuimw4gyrwaxkKsScl3RL-9-Yvmjs35Cw",  // anon public key (RLS-protected)
  PORTAL_URL: "https://stumac2.github.io/Analytics-Portal/",
  // Narrative search. Deploy supabase/functions/ask, then put its URL here.
  // Leave empty and the narrative box tells the user it is switched off
  // instead of failing silently. The function holds the model API key; no
  // key of any kind belongs in this file beyond the anon key above.
  ASK_URL: "",
};
