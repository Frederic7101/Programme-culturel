(function () {
  "use strict";

  const API_BASE = "";

  const loadingEl = document.getElementById("loading");
  const errorEl = document.getElementById("error");
  const timelineSection = document.getElementById("timeline-section");
  const titleDateEl = document.getElementById("title-date");
  const timelineEl = document.getElementById("timeline");
  const datePicker = document.getElementById("date-picker");
  const popup = document.getElementById("popup");
  const popupBody = document.getElementById("popup-body");
  const popupClose = document.querySelector(".popup-close");
  const popupBackdrop = document.querySelector(".popup-backdrop");
  const dayCache = {};
  let currentDateStr = null;

  /* Soirée uniquement : 21h à 1h (25h en 24h) */
  const DAY_START_HOUR = 21;
  const DAY_END_HOUR = 25;
  const TOTAL_MINUTES = (DAY_END_HOUR - DAY_START_HOUR) * 60;

  function formatDateInput(d) {
    return d.toISOString().slice(0, 10);
  }

  function setToday() {
    const d = new Date();
    datePicker.value = formatDateInput(d);
  }

  function showLoading(show) {
    loadingEl.style.display = show ? "block" : "none";
    if (show) errorEl.hidden = true;
  }

  function showError(msg) {
    errorEl.textContent = msg;
    errorEl.hidden = false;
    timelineSection.hidden = true;
  }

  function parseISODate(s) {
    if (!s) return null;
    const d = new Date(s);
    return isNaN(d.getTime()) ? null : d;
  }

  function positionPercent(isoDateTime) {
    const d = parseISODate(isoDateTime);
    if (!d) return 0;
    let hours = d.getHours() + d.getMinutes() / 60 + d.getSeconds() / 3600;
    if (hours < 12) hours += 24;
    if (hours < DAY_START_HOUR) return 0;
    if (hours >= DAY_END_HOUR) return 100;
    return ((hours - DAY_START_HOUR) / (DAY_END_HOUR - DAY_START_HOUR)) * 100;
  }

  function durationPercent(durationMinutes) {
    if (!durationMinutes || durationMinutes <= 0) return 2;
    return Math.min(100, (durationMinutes / TOTAL_MINUTES) * 100);
  }

  function formatTime(isoStr) {
    const d = parseISODate(isoStr);
    if (!d) return "";
    return d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  }

  function renderTimeline(data) {
    const dateStr = data.date || "";
    const channels = data.channels || [];
    titleDateEl.textContent = "Programme du " + (dateStr ? new Date(dateStr + "T12:00:00").toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" }) : "jour");
    timelineEl.innerHTML = "";

    channels.forEach(function (ch) {
      const row = document.createElement("div");
      row.className = "channel-row";

      const label = document.createElement("div");
      label.className = "channel-label";
      const link = document.createElement("a");
      link.href = "channel.html?id=" + encodeURIComponent(ch.id) + "&date=" + encodeURIComponent(dateStr);
      link.title = "Voir le détail de la chaîne";
      if (ch.logo) {
        const img = document.createElement("img");
        img.src = ch.logo;
        img.alt = "";
        link.appendChild(img);
      }
      const span = document.createElement("span");
      span.textContent = ch.name || "Chaîne " + ch.id;
      link.appendChild(span);
      label.appendChild(link);
      row.appendChild(label);

      const track = document.createElement("div");
      track.className = "timeline-track";

        (ch.programs || []).forEach(function (prog) {
        const startPc = positionPercent(prog.start);
        const widthPc = Math.max(2, durationPercent(prog.duration_minutes));
        const typeClass = (prog.type || "").toLowerCase().replace(/\s+/g, " ").split(" ")[0] || "";
        const block = document.createElement("div");
        block.className = "program-block";
        block.style.left = startPc + "%";
        block.style.width = widthPc + "%";
        if (typeClass) block.setAttribute("data-type", typeClass);
        const thumb = prog.thumbnail ? "<img class=\"block-thumb\" src=\"" + escapeHtml(prog.thumbnail) + "\" alt=\"\">" : "";
        const resume = (prog.description || "").slice(0, 120) + (prog.description && prog.description.length > 120 ? "…" : "");
        block.innerHTML =
          thumb +
          "<div class=\"block-content\">" +
            "<span class=\"block-time\">" + formatTime(prog.start) + "</span>" +
            "<span class=\"block-title\">" + escapeHtml(prog.title || "") + "</span>" +
            (prog.type ? "<span class=\"block-type\">" + escapeHtml(prog.type) + "</span>" : "") +
            (resume ? "<span class=\"block-resume\">" + escapeHtml(resume) + "</span>" : "") +
          "</div>";
        block.title = (prog.title || "") + (prog.type ? " — " + prog.type : "");
        block.dataset.program = JSON.stringify(prog);
        block.addEventListener("click", function () {
          openPopup(prog);
        });
        track.appendChild(block);
      });

      row.appendChild(track);
      timelineEl.appendChild(row);
    });

    const vod = data.vod || {};
    const netflixData = vod.netflix && vod.netflix.items ? vod.netflix : { logo: "", items: Array.isArray(vod.netflix) ? vod.netflix : [] };
    const primeData = vod.prime && vod.prime.items ? vod.prime : { logo: "", items: Array.isArray(vod.prime) ? vod.prime : [] };
    const hasVod = !!data.vod;
    const sepEl = document.getElementById("vod-sep");
    const sectionEl = document.getElementById("vod-section");
    const netflixEl = document.getElementById("vod-netflix");
    const primeEl = document.getElementById("vod-prime");
    const netflixLogoEl = document.getElementById("vod-netflix-logo");
    const primeLogoEl = document.getElementById("vod-prime-logo");
    if (sepEl) sepEl.hidden = !hasVod;
    if (sectionEl) sectionEl.hidden = !hasVod;
    if (netflixLogoEl) {
      netflixLogoEl.src = netflixData.logo || "";
      netflixLogoEl.style.display = netflixData.logo ? "" : "none";
    }
    if (primeLogoEl) {
      primeLogoEl.src = primeData.logo || "";
      primeLogoEl.style.display = primeData.logo ? "" : "none";
    }
    if (netflixEl) {
      netflixEl.innerHTML = "";
      (netflixData.items || []).forEach(function (p) {
        const card = document.createElement("div");
        card.className = "vod-card";
        card.innerHTML =
          (p.thumbnail ? "<img class=\"vod-card-img\" src=\"" + escapeHtml(p.thumbnail) + "\" alt=\"\">" : "") +
          "<div class=\"vod-card-body\">" +
            "<span class=\"vod-card-date\">" + escapeHtml(p.date || "") + "</span>" +
            "<strong class=\"vod-card-title\">" + escapeHtml(p.title || "") + "</strong>" +
            (p.type ? "<span class=\"vod-card-type\">" + escapeHtml(p.type) + "</span>" : "") +
            (p.description ? "<p class=\"vod-card-desc\">" + escapeHtml(p.description) + "</p>" : "") +
          "</div>";
        if (p.url) {
          card.classList.add("vod-card-clickable");
          card.dataset.program = JSON.stringify(p);
          card.addEventListener("click", function () { openPopup(p); });
        }
        netflixEl.appendChild(card);
      });
      if ((netflixData.items || []).length === 0) {
        const empty = document.createElement("p");
        empty.className = "vod-empty";
        empty.textContent = "Aucune nouveauté pour le moment.";
        netflixEl.appendChild(empty);
      }
    }
    if (primeEl) {
      primeEl.innerHTML = "";
      (primeData.items || []).forEach(function (p) {
        const card = document.createElement("div");
        card.className = "vod-card";
        card.innerHTML =
          (p.thumbnail ? "<img class=\"vod-card-img\" src=\"" + escapeHtml(p.thumbnail) + "\" alt=\"\">" : "") +
          "<div class=\"vod-card-body\">" +
            "<span class=\"vod-card-date\">" + escapeHtml(p.date || "") + "</span>" +
            "<strong class=\"vod-card-title\">" + escapeHtml(p.title || "") + "</strong>" +
            (p.type ? "<span class=\"vod-card-type\">" + escapeHtml(p.type) + "</span>" : "") +
            (p.description ? "<p class=\"vod-card-desc\">" + escapeHtml(p.description) + "</p>" : "") +
          "</div>";
        if (p.url) {
          card.classList.add("vod-card-clickable");
          card.dataset.program = JSON.stringify(p);
          card.addEventListener("click", function () { openPopup(p); });
        }
        primeEl.appendChild(card);
      });
      if ((primeData.items || []).length === 0) {
        const empty = document.createElement("p");
        empty.className = "vod-empty";
        empty.textContent = "Aucune nouveauté pour le moment.";
        primeEl.appendChild(empty);
      }
    }

    // Préchargement en tâche de fond des détails pour toutes les URLs de la page (TV + VOD)
    const urlsToPrefetch = [];
    (data.channels || []).forEach(function (ch) {
      (ch.programs || []).forEach(function (prog) {
        if (prog.url) urlsToPrefetch.push(prog.url);
      });
    });
    (netflixData.items || []).forEach(function (p) {
      if (p.url) urlsToPrefetch.push(p.url);
    });
    (primeData.items || []).forEach(function (p) {
      if (p.url) urlsToPrefetch.push(p.url);
    });
    urlsToPrefetch.forEach(function (u) {
      prefetchDetail(u);
    });

    timelineSection.hidden = false;
  }

  function escapeHtml(s) {
    const div = document.createElement("div");
    div.textContent = s;
    return div.innerHTML;
  }

  const detailCache = {};

  function prefetchDetail(url) {
    if (!url || detailCache[url]) return;
    fetch(API_BASE + "/api/programme-tv/detail?url=" + encodeURIComponent(url))
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (detail) {
        if (detail && (detail.description || detail.title)) {
          detailCache[url] = detail;
        }
      })
      .catch(function () {
        // en tâche de fond : on ignore les erreurs de préchargement
      });
  }

  function openPopup(prog) {
    const hasTime = prog.start != null;
    const url = prog.url || "";
    const cached = url && detailCache[url] ? detailCache[url] : null;

    let innerHtml = "";
    if (cached && cached.description) {
      const descHtml = escapeHtml(cached.description).replace(/\n/g, "<br>");
      innerHtml = "<p class=\"popup-desc\">" + descHtml + "</p>";
    } else if (prog.description) {
      const descHtml = escapeHtml(prog.description).replace(/\n/g, "<br>");
      innerHtml = "<p class=\"popup-desc\">" + descHtml + "</p>" + (url ? "<p class=\"popup-desc popup-loading\">Chargement du détail…</p>" : "");
    } else if (url) {
      innerHtml = "<p class=\"popup-desc popup-loading\">Chargement du détail…</p>";
    }

    popupBody.innerHTML =
      "<h3>" + escapeHtml(prog.title || "Sans titre") + "</h3>" +
      "<div class=\"popup-meta\">" +
        (hasTime ? formatTime(prog.start) + (prog.end ? " – " + formatTime(prog.end) : "") + (prog.duration_minutes ? " (" + prog.duration_minutes + " min)" : "") : (prog.date ? escapeHtml(prog.date) : "")) +
        (prog.type ? (hasTime || prog.date ? " · " : "") + escapeHtml(prog.type) : "") +
      "</div>" +
      "<div id=\"popup-detail\">" + innerHtml + "</div>";
    popup.removeAttribute("hidden");
    popup.setAttribute("aria-hidden", "false");
    popupClose.focus();

    if (url && !cached) {
      fetch(API_BASE + "/api/programme-tv/detail?url=" + encodeURIComponent(url))
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (detail) {
          const wrap = document.getElementById("popup-detail");
          if (!wrap) return;
          if (detail && (detail.description || detail.title)) {
            detailCache[url] = detail;
            const descHtml = detail.description ? escapeHtml(detail.description).replace(/\n/g, "<br>") : "";
            wrap.innerHTML = (descHtml ? "<p class=\"popup-desc\">" + descHtml + "</p>" : "") +
              (detail.title && detail.title !== (prog.title || "") ? "<p class=\"popup-source-title\">" + escapeHtml(detail.title) + "</p>" : "");
          } else if (prog.description) {
            const descHtml = escapeHtml(prog.description).replace(/\n/g, "<br>");
            wrap.innerHTML = "<p class=\"popup-desc\">" + descHtml + "</p>";
          } else {
            wrap.innerHTML = "<p class=\"popup-desc\">Aucun détail disponible.</p>";
          }
        })
        .catch(function () {
          const wrap = document.getElementById("popup-detail");
          if (wrap) wrap.innerHTML = prog.description ? "<p class=\"popup-desc\">" + escapeHtml(prog.description) + "</p>" : "<p class=\"popup-desc\">Impossible de charger le détail.</p>";
        });
    }
  }

  function closePopup() {
    popup.setAttribute("hidden", "");
    popup.setAttribute("aria-hidden", "true");
  }

  popupClose.addEventListener("click", closePopup);
  popupBackdrop.addEventListener("click", closePopup);
  popup.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closePopup();
  });

  function loadProgramme() {
    const dateVal = datePicker.value || formatDateInput(new Date());
    currentDateStr = dateVal;

    // Si nous avons déjà les données en cache pour cette date, on les réutilise.
    if (dayCache[dateVal]) {
      errorEl.hidden = true;
      showLoading(false);
      renderTimeline(dayCache[dateVal]);
      return;
    }

    showLoading(true);
    fetch(API_BASE + "/api/programme-tv/jour?date_jour=" + encodeURIComponent(dateVal))
      .then(function (r) {
        if (!r.ok) throw new Error(r.status === 502 ? "Service temporairement indisponible." : "Erreur " + r.status);
        return r.json();
      })
      .then(function (data) {
        showLoading(false);
        dayCache[dateVal] = data;
        // On vérifie que la date n'a pas changé entre-temps (clic rapide sur un autre jour).
        if (currentDateStr === dateVal) {
          renderTimeline(data);
        }
      })
      .catch(function (err) {
        showLoading(false);
        showError(err.message || "Impossible de charger le programme.");
      });
  }

  datePicker.addEventListener("change", loadProgramme);
  document.getElementById("btn-today").addEventListener("click", function () {
    setToday();
    loadProgramme();
  });
  document.getElementById("btn-yesterday").addEventListener("click", function () {
    const d = new Date(datePicker.value || formatDateInput(new Date()));
    d.setDate(d.getDate() - 1);
    datePicker.value = formatDateInput(d);
    loadProgramme();
  });
  document.getElementById("btn-tomorrow").addEventListener("click", function () {
    const d = new Date(datePicker.value || formatDateInput(new Date()));
    d.setDate(d.getDate() + 1);
    datePicker.value = formatDateInput(d);
    loadProgramme();
  });
  setToday();
  loadProgramme();
})();
