// Opt-out switch for service metrics. The cookie is shared by every *.dohyeon.kr site;
// clients/web/metrics.js (dohyeon-kr/metrics) reads it before sending anything.
(() => {
  const status = document.querySelector("[data-records-status]");
  const button = document.querySelector("[data-records-toggle]");
  if (!status || !button) return;

  const isOff = () => /(?:^|;\s*)metrics_optout=1(?:;|$)/.test(document.cookie);
  const write = (off) => {
    const domain = location.hostname === "dohyeon.kr" ? "; Domain=dohyeon.kr; Secure" : "";
    document.cookie = `metrics_optout=${off ? 1 : ""}; Path=/; Max-Age=${off ? 34560000 : 0}; SameSite=Lax${domain}`;
  };
  const render = () => {
    const off = isOff();
    status.textContent = off ? "이 브라우저에서는 방문 기록이 꺼져 있어요." : "이 브라우저에서는 방문 기록이 켜져 있어요.";
    button.textContent = off ? "방문 기록 다시 켜기" : "방문 기록 끄기";
  };

  if (isOff()) write(true); // Renew, so the choice does not expire for returning visitors.
  button.hidden = false;
  button.addEventListener("click", () => {
    const next = !isOff();
    write(next);
    render();
    if (isOff() !== next) status.textContent = "쿠키가 막혀 있어 설정을 저장하지 못했어요. 브라우저에서 쿠키를 허용한 뒤 다시 눌러 주세요.";
  });
  render();
})();
