// Parchi kiosk. Phase 1: health badge + language picker; voice flow lands in Phase 3.
(() => {
  const badge = document.getElementById("mode-badge");
  const hospital = document.getElementById("hospital");
  const status = document.getElementById("status");
  let lang = null;

  async function loadHealth() {
    try {
      const res = await fetch("/api/health");
      const h = await res.json();
      hospital.textContent = h.hospital;
      badge.hidden = false;
      if (h.llm_enabled) {
        badge.textContent = "LLM on";
        badge.classList.add("ok");
      } else {
        badge.textContent = "LLM key not set — using offline mode";
      }
    } catch {
      badge.hidden = false;
      badge.textContent = "Server not reachable";
    }
  }

  document.querySelectorAll(".lang-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".lang-btn").forEach((b) => b.classList.remove("selected"));
      btn.classList.add("selected");
      lang = btn.dataset.lang;
      status.textContent = btn.textContent;
    });
  });

  document.getElementById("mic").addEventListener("click", () => {
    status.textContent = "Voice registration jald aa raha hai…";
  });

  loadHealth();
})();
