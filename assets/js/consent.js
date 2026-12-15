import { createConsentStorage, enableAnalytics, readConsent, saveConsent } from './lib/consent.js';

/**
 * Cookie and analytics notice. Google Analytics runs on every visit; the notice
 * is shown until the visitor accepts, and the acceptance is remembered in
 * localStorage ("bb:consent:v1") with a cookie backup.
 */
export function initConsent(gaId) {
  const banner = document.getElementById('consent-banner');
  const storage = createConsentStorage(window, document);

  enableAnalytics(gaId);

  if (!banner) return;
  if (!readConsent(storage)) {
    banner.hidden = false;
  }
  banner.addEventListener('click', (e) => {
    if (!e.target.closest('[data-consent-accept]')) return;
    saveConsent(storage, true);
    banner.hidden = true;
  });
}
