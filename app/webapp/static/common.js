const tg = window.Telegram ? window.Telegram.WebApp : null;
if (tg) {
  tg.expand();
  tg.ready();
}

async function fetchConfig() {
  const res = await fetch("/api/config");
  return res.json();
}

// The API rejects /api/trips and /api/demand without Telegram's signed initData
// (see app/webapp/deps.py verify_webapp_auth) — this attaches it automatically so
// every page that lists trips or demand data doesn't have to remember to.
async function apiFetch(url, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (tg && tg.initData) {
    headers["X-Telegram-Init-Data"] = tg.initData;
  }
  return fetch(url, Object.assign({}, options, { headers }));
}

function loadYandexMaps(apiKey) {
  return new Promise((resolve, reject) => {
    if (window.ymaps) {
      window.ymaps.ready(resolve);
      return;
    }
    const script = document.createElement("script");
    script.src = `https://api-maps.yandex.ru/2.1/?apikey=${apiKey}&lang=en_US`;
    script.onload = () => window.ymaps.ready(resolve);
    script.onerror = reject;
    document.head.appendChild(script);
  });
}

function sendToBot(payload) {
  if (tg) {
    tg.sendData(JSON.stringify(payload));
    tg.close();
  } else {
    console.log("web_app_data", payload);
    alert("Ma'lumot yuborildi (dev mode):\n" + JSON.stringify(payload, null, 2));
  }
}

function fmtPrice(n) {
  return Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

function qs(name) {
  return new URLSearchParams(window.location.search).get(name);
}
