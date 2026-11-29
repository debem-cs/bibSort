/* BibSort — SPA Entrypoint / Bootstrap (loads after all feature modules) */

// ------------------------------------------------------------------
// Boot
// ------------------------------------------------------------------
(async function init() {
  try {
    const credStatus = await api('/api/settings/credentials');
    if (!credStatus.file_exists && !window.location.hash) {
      window.location.hash = '#settings';
    }
  } catch {}
  await refreshStats();
  initSyncStream();
  await renderCurrentRoute();
})();
