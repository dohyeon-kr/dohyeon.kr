/* Service metrics client. Source: dohyeon-kr/metrics clients/web/metrics.js (copy, do not fork).
     <script defer src="/metrics.js" data-service="blog" data-host="dohyeon.kr" data-key="..."></script>
   - Does nothing without data-key or on any hostname other than data-host (dev, preview, tests).
   - Sends page_view with the fixed path only (no query, hash, referrer or title).
   - Clicks: <a data-metrics-event="link_click" data-metrics-props='{"link":"blog"}'>.
   - Code: window.serviceMetrics?.track('inquiry_submit', {topic: 'website'}).
   - Off when the visitor chose so at https://dohyeon.kr/privacy/ (cookie metrics_optout=1 on dohyeon.kr).
   - user_hash = sha256("<service>:" + random browser UUID). The UUID never leaves the browser.
   Failures and slow responses are ignored; nothing here may affect the page. */
(() => {
  try {
    const { service, host, key } = document.currentScript?.dataset || {};
    if (!service || !key || location.hostname !== host || window.serviceMetrics) return;
    const optedOut = () => /(?:^|;\s*)metrics_optout=1(?:;|$)/.test(document.cookie);
    if (optedOut()) {
      // Renew the choice and drop the id stored before it was made.
      document.cookie = 'metrics_optout=1; Path=/; Max-Age=34560000; SameSite=Lax; Domain=dohyeon.kr; Secure';
      localStorage.removeItem(service + '.visitor.v1');
      return;
    }
    if (!window.crypto?.subtle || !window.fetch) return;
    const endpoint = 'https://metrics.dohyeon.kr/e';
    const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
    let pending = [];
    let timer;

    const userHash = (async () => {
      const slot = service + '.visitor.v1';
      let id = localStorage.getItem(slot);
      if (!uuid.test(id || '')) {
        id = crypto.randomUUID();
        localStorage.setItem(slot, id);
      }
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(service + ':' + id));
      return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
    })().catch(() => null); // Storage blocked: count the event without a user.

    function clean(props) {
      const out = {};
      for (const [k, v] of Object.entries(props || {})) {
        if (!/^[a-z][a-z0-9_]{0,39}$/.test(k)) continue;
        if (typeof v === 'boolean' || Number.isFinite(v)) out[k] = v;
        else if (typeof v === 'string' && /^[A-Za-z0-9_./-]{1,100}$/.test(v)) out[k] = v;
      }
      return out;
    }

    function flush(leaving) {
      clearTimeout(timer);
      timer = undefined;
      if (optedOut()) pending = []; // Switched off in another tab.
      if (!pending.length) return;
      const body = JSON.stringify({ key, events: pending.splice(0, 50) });
      try {
        if (leaving && navigator.sendBeacon?.(endpoint, new Blob([body], { type: 'text/plain' }))) return;
        fetch(endpoint, {
          method: 'POST', mode: 'cors', credentials: 'omit', referrerPolicy: 'no-referrer', keepalive: true,
          headers: { 'Content-Type': 'text/plain' }, body, signal: AbortSignal.timeout?.(5000),
        }).catch(() => {});
      } catch {}
    }

    async function track(event, props) {
      try {
        if (!/^[a-z][a-z0-9_]{1,47}$/.test(event)) return;
        const entry = { event, props: clean(props), ts: Date.now() };
        const hash = await userHash;
        if (hash) entry.user_hash = hash;
        pending.push(entry);
        if (document.visibilityState === 'hidden') flush(true);
        else if (pending.length >= 20) flush(false);
        else timer ??= setTimeout(() => flush(false), 1000);
      } catch {}
    }

    // Paths that are too long, non-ASCII or look like an id (draft previews) collapse to "/other".
    const path = location.pathname;
    const fixed = /^\/[a-z0-9_./-]{0,99}$/i.test(path) && !/[0-9a-f]{16}|[0-9a-f]{8}-[0-9a-f]{4}-/i.test(path);

    window.serviceMetrics = { track };
    document.addEventListener('click', (event) => {
      try {
        const el = event.target.closest?.('[data-metrics-event]');
        if (el) track(el.dataset.metricsEvent, JSON.parse(el.dataset.metricsProps || '{}'));
      } catch {}
    }, true);
    addEventListener('pagehide', () => flush(true));
    document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') flush(true); });
    track('page_view', { page: fixed ? path : '/other' });
  } catch {}
})();
