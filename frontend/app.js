// 代码来源：学生+AI — 详见 课程提交材料/CODE_SOURCES.md
let latestPlan = null;
let activeRouteIndex = 0;
let amapReady = false;
let amapMap = null;
let mapOverlays = [];
let lastMapConfig = null;

const statusEl = document.getElementById("status");
const routesEl = document.getElementById("routes");
const answerEl = document.getElementById("answer");
const tunedRouteWrap = document.getElementById("tunedRouteWrap");
const mapHint = document.getElementById("mapHint");
const mapPanel = document.getElementById("mapPanel");
const loadingOverlay = document.getElementById("loadingOverlay");
const loaderText = document.getElementById("loaderText");
const permissionModal = document.getElementById("permissionModal");
const permissionSummary = document.getElementById("permissionSummary");
const permissionChecks = document.getElementById("permissionChecks");
const landmarkSteps = document.getElementById("landmarkSteps");
const unifiedFoodLabel = document.getElementById("unifiedFoodLabel");
const unifiedFoodLoader = document.getElementById("unifiedFoodLoader");
const unifiedFoodSummary = document.getElementById("unifiedFoodSummary");
const unifiedFoodList = document.getElementById("unifiedFoodList");
const navToggle = document.getElementById("navToggle");
const navList = document.getElementById("navList");
const routeOverviewPanel = document.getElementById("routeOverviewPanel");
const overviewEmpty = document.getElementById("overviewEmpty");
const overviewContent = document.getElementById("overviewContent");
const planCompareCards = document.getElementById("planCompareCards");
const routeHighlights = document.getElementById("routeHighlights");
const nlInput = document.getElementById("nlInput");
const parseInputBtn = document.getElementById("parseInputBtn");
const parseHint = document.getElementById("parseHint");
const inputWarningBox = document.getElementById("inputWarningBox");
const cityInput = document.getElementById("city");
const startInput = document.getElementById("start");
const keywordsInput = document.getElementById("keywords");

let chartInstances = {};
let inputMismatchActive = false;
const contentTranslations = { en: {}, ja: {}, ko: {} };
const TRANS_CACHE_KEY = "citywalk_content_translations";

function loadTransCacheFromStorage() {
  try {
    const raw = localStorage.getItem(TRANS_CACHE_KEY) || localStorage.getItem("citywalk_place_translations");
    if (!raw) return;
    const saved = JSON.parse(raw);
    for (const lang of ["en", "ja", "ko"]) {
      if (saved[lang]) Object.assign(contentTranslations[lang], saved[lang]);
    }
  } catch {
    /* ignore */
  }
}

function saveTransCacheToStorage() {
  try {
    localStorage.setItem(TRANS_CACHE_KEY, JSON.stringify(contentTranslations));
  } catch {
    /* ignore */
  }
}

loadTransCacheFromStorage();

const uiState = {
  parseHint: null,
  inputWarning: null,
  aiAnswer: "",
  aiShowNoNewRoute: false,
  permissionReport: null,
  lastFoodData: null,
  lastPlanStatus: null,
  lastErrorStatus: "",
  mapSetupHint: "",
  inputOriginals: { city: "", start: "", keywords: "", nlInput: "", question: "" },
};

function displayInputValue(zhText) {
  if (!zhText) return "";
  return I18n.getLanguage() === "zh" ? zhText : tx(zhText);
}

function syncInputOriginalsFromFields() {
  uiState.inputOriginals.city = cityInput.value.trim();
  uiState.inputOriginals.start = startInput.value.trim();
  uiState.inputOriginals.keywords = keywordsInput.value.trim();
  uiState.inputOriginals.nlInput = nlInput.value.trim();
  const questionEl = document.getElementById("question");
  if (questionEl) uiState.inputOriginals.question = questionEl.value.trim();
}

function setInputField(field, zhValue) {
  const val = (zhValue || "").trim();
  uiState.inputOriginals[field] = val;
  const map = {
    city: cityInput,
    start: startInput,
    keywords: keywordsInput,
    nlInput: nlInput,
    question: document.getElementById("question"),
  };
  const el = map[field];
  if (el) el.value = displayInputValue(val);
}

function refreshInputFieldsDisplay() {
  setInputField("city", uiState.inputOriginals.city);
  setInputField("start", uiState.inputOriginals.start);
  setInputField("keywords", uiState.inputOriginals.keywords);
  setInputField("nlInput", uiState.inputOriginals.nlInput);
  setInputField("question", uiState.inputOriginals.question);
}

function getApiInputPayload() {
  return {
    city: uiState.inputOriginals.city || cityInput.value.trim(),
    start: uiState.inputOriginals.start || startInput.value.trim(),
    keywords: uiState.inputOriginals.keywords || keywordsInput.value.trim(),
  };
}

function collectInputOriginalTexts() {
  return Object.values(uiState.inputOriginals || {}).filter((v) => v && String(v).trim());
}

function tx(text) {
  if (!text) return text;
  const lang = I18n.getLanguage();
  if (lang === "zh") return text;
  return contentTranslations[lang]?.[text] || text;
}

const pn = tx;

function addTextToSet(set, value) {
  if (typeof value === "string" && value.trim()) set.add(value.trim());
}

function collectTranslatableTexts(plan, foodData = null, extras = [], mode = "all") {
  const texts = new Set();
  const wantHigh = mode === "all" || mode === "high";
  const wantLow = mode === "all" || mode === "low";
  const includePermission =
    wantLow && uiState.permissionReport && !permissionModal.classList.contains("hidden");

  for (const item of extras) addTextToSet(texts, item);

  if (plan) {
    const routes = [...(plan.routes || [])];
    if (plan.tunedRoute) routes.push(plan.tunedRoute);

    if (wantHigh) {
      for (const key of ["start_address", "city"]) addTextToSet(texts, plan[key]);
      for (const reply of plan.text_replies || []) addTextToSet(texts, reply);
      for (const route of routes) {
        addTextToSet(texts, route.start);
        addTextToSet(texts, route.tagline);
        addTextToSet(texts, route.tuned_reason);
        for (const poi of route.poi_list || []) addTextToSet(texts, poi.name);
      }
      for (const item of plan.user_insights?.plan_compare || []) {
        addTextToSet(texts, item.tagline);
        addTextToSet(texts, item.label);
      }
    }

    if (wantLow) {
      for (const route of routes) {
        for (const poi of route.poi_list || []) addTextToSet(texts, poi.address);
      }
    }
  }

  if (foodData) {
    if (wantHigh) addTextToSet(texts, foodData.summary);
    for (const item of foodData.items || []) {
      if (wantHigh) addTextToSet(texts, item.name);
      if (wantLow) addTextToSet(texts, item.address);
    }
  }

  if (wantHigh) {
    collectInputOriginalTexts().forEach((v) => addTextToSet(texts, v));
    if (uiState.parseHint?.note) addTextToSet(texts, uiState.parseHint.note);
    if (uiState.inputWarning?.message) addTextToSet(texts, uiState.inputWarning.message);
    if (uiState.aiAnswer) addTextToSet(texts, uiState.aiAnswer);
    if (uiState.lastErrorStatus) addTextToSet(texts, uiState.lastErrorStatus);
    if (uiState.mapSetupHint) addTextToSet(texts, uiState.mapSetupHint);

    const warning = uiState.inputWarning;
    if (warning?.city_candidates) {
      for (const item of warning.city_candidates) {
        if (typeof item === "string") addTextToSet(texts, item);
        else {
          addTextToSet(texts, item.city);
          if (wantLow) addTextToSet(texts, item.formatted_address);
        }
      }
    }
  }

  if (includePermission) {
    const perm = uiState.permissionReport;
    addTextToSet(texts, perm.summary);
    for (const check of perm.checks || []) {
      addTextToSet(texts, check.name);
      addTextToSet(texts, check.detail);
    }
    for (const step of perm.landmark_steps || []) addTextToSet(texts, step);
  }

  return [...texts];
}

async function loadContentTranslations(plan, foodData = null, extras = [], mode = "all") {
  const lang = I18n.getLanguage();
  if (lang === "zh") return false;

  if (!contentTranslations[lang]) contentTranslations[lang] = {};
  const bucket = contentTranslations[lang];
  const missing = collectTranslatableTexts(plan, foodData, extras, mode).filter((text) => text && !bucket[text]);
  if (!missing.length) return false;

  try {
    const resp = await fetch("/api/translate-texts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lang, texts: missing }),
    });
    const result = await resp.json();
    if (result.ok && result.data?.translations) {
      Object.assign(bucket, result.data.translations);
      saveTransCacheToStorage();
      return true;
    }
    missing.forEach((text) => {
      bucket[text] = text;
    });
  } catch {
    missing.forEach((text) => {
      bucket[text] = text;
    });
  }
  return false;
}

async function loadContentTranslationsProgressive(plan, foodData = null, extras = []) {
  const updatedHigh = await loadContentTranslations(plan, foodData, extras, "high");
  if (updatedHigh) refreshAllContentDisplays();
  loadContentTranslations(plan, foodData, [], "low").then((updatedLow) => {
    if (updatedLow) refreshAllContentDisplays();
  });
  return updatedHigh;
}

function refreshParseHintDisplay() {
  if (!uiState.parseHint) return;
  const { note, source } = uiState.parseHint;
  const noteText = note ? tx(note) : t("parse.filled");
  const suffix = source === "ai" ? t("parse.ai") : source === "local" ? t("parse.local") : "";
  parseHint.textContent = noteText + suffix;
}

function refreshAnswerDisplay() {
  if (!uiState.aiAnswer && !uiState.aiShowNoNewRoute) {
    answerEl.textContent = "";
    return;
  }
  let text = uiState.aiAnswer ? tx(uiState.aiAnswer) : "";
  if (uiState.aiShowNoNewRoute) {
    text += `${text ? "\n\n" : ""}${t("adjust.noNewRoute")}`;
  }
  answerEl.textContent = text;
}

function refreshPlanStatusDisplay() {
  if (uiState.lastPlanStatus) {
    const { cached, start, count } = uiState.lastPlanStatus;
    setStatus(
      (cached ? t("status.cached") : t("status.generated")) +
        t("status.planOk", { start: tx(start), count })
    );
    return;
  }
  if (uiState.lastErrorStatus) {
    setStatus(tx(uiState.lastErrorStatus), true);
  }
}

function refreshPermissionReportDisplay() {
  const data = uiState.permissionReport;
  if (!data) return;
  permissionSummary.textContent = tx(data.summary || "");
  permissionChecks.innerHTML = (data.checks || [])
    .map(
      (item) => `
      <li class="${item.ok ? "ok" : "fail"}">
        <span class="check-icon">${item.ok ? "✓" : "✗"}</span>
        <div>
          <strong>${tx(item.name)}</strong>
          <p>${tx(item.detail)}</p>
        </div>
      </li>
    `
    )
    .join("");
  landmarkSteps.innerHTML = (data.landmark_steps || [])
    .map((step) => `<li>${tx(step)}</li>`)
    .join("");
}

function refreshAllContentDisplays() {
  refreshParseHintDisplay();
  refreshAnswerDisplay();
  refreshPlanStatusDisplay();
  refreshPermissionReportDisplay();
  refreshInputFieldsDisplay();

  if (uiState.inputWarning) showInputWarning(uiState.inputWarning);

  if (uiState.lastFoodData) renderUnifiedFood(uiState.lastFoodData);

  if (latestPlan?.routes?.length) {
    renderRoutes(latestPlan);
    if (latestPlan.tunedRoute) renderTunedRoute(latestPlan.tunedRoute);
    renderRouteOverview(latestPlan);
    const route = getRouteByIndex(activeRouteIndex, latestPlan.tunedRouteActive);
    if (route && amapReady && amapMap) {
      renderAmapRoute(route).catch(() => {});
    }
  } else if (!uiState.lastPlanStatus && !uiState.lastErrorStatus) {
    mapHint.textContent = uiState.mapSetupHint ? tx(uiState.mapSetupHint) : t("map.hintDefault");
  }
}

function applyContentTranslationsInBackground(plan, foodData = null, extras = []) {
  loadContentTranslationsProgressive(plan, foodData, extras);
}

function updateGenerateButtonState() {
  const btn = document.getElementById("generateBtn");
  btn.disabled = inputMismatchActive;
  btn.title = inputMismatchActive ? t("btn.genMismatchTitle") : "";
}

function showInputWarning(warning) {
  if (!warning?.message) {
    uiState.inputWarning = null;
    inputWarningBox.classList.add("hidden");
    inputWarningBox.innerHTML = "";
    inputMismatchActive = false;
    updateGenerateButtonState();
    return;
  }
  uiState.inputWarning = warning;
  inputMismatchActive = true;
  inputWarningBox.classList.remove("hidden");

  const localized = I18n.localizeWarning(warning);
  const isCityClarify = warning.type === "needs_city_clarification";
  const suffix = isCityClarify ? t("warn.needCitySuffix") : t("warn.fixSuffix");

  let candidatesHtml = "";
  const candidates = warning.city_candidates || [];
  if (candidates.length) {
    candidatesHtml = `
      <div class="city-candidates">
        ${candidates
          .map((item) => {
            const city = item.city || item;
            const label = item.formatted_address
              ? `${tx(city)} · ${tx(item.formatted_address)}`
              : tx(city);
            return `<button type="button" class="city-pick-btn" data-city="${city}">${label}</button>`;
          })
          .join("")}
      </div>
      <p class="city-pick-hint">${t("warn.cityPickHint")}</p>`;
  }

  inputWarningBox.innerHTML =
    `<strong>${localized.title || t("warn.checkInput")}</strong>${tx(localized.message)}${suffix}${candidatesHtml}`;

  inputWarningBox.querySelectorAll(".city-pick-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      setInputField("city", btn.dataset.city || "");
      validateInputFields();
    });
  });

  updateGenerateButtonState();
}

function hideInputWarning() {
  inputWarningBox.classList.add("hidden");
  inputWarningBox.innerHTML = "";
  inputMismatchActive = false;
  updateGenerateButtonState();
}

async function validateInputFields() {
  const { city, start } = getApiInputPayload();
  if (!city && !start) {
    hideInputWarning();
    return null;
  }
  try {
    const resp = await fetch("/api/validate-input", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ city, start }),
    });
    const result = await resp.json();
    if (!result.ok) {
      const rawMessage = result.input_warning?.message || result.error || t("warn.validateFail");
      if (result.input_warning) {
        const warning = I18n.localizeWarning(result.input_warning);
        showInputWarning(warning);
        applyContentTranslationsInBackground(latestPlan, uiState.lastFoodData, [rawMessage]);
        return warning;
      }
      // 后端服务/网络错误，不应当成“输入不匹配”锁死生成按钮
      hideInputWarning();
      setStatus(t("status.fail", { msg: tx(rawMessage) }), true);
      applyContentTranslationsInBackground(latestPlan, uiState.lastFoodData, [rawMessage]);
      return null;
    }
    hideInputWarning();
    if (result.data?.resolved_city && !uiState.inputOriginals.city) {
      setInputField("city", result.data.resolved_city);
    }
    if (result.data?.resolved_start && result.data.resolved_start !== start) {
      setInputField("start", result.data.resolved_start);
    }
    return null;
  } catch {
    return null;
  }
}

async function parseNaturalLanguage() {
  if (I18n.getLanguage() === "zh") syncInputOriginalsFromFields();
  const text = uiState.inputOriginals.nlInput || nlInput.value.trim();
  if (!text) {
    parseHint.textContent = t("parse.empty");
    return;
  }
  parseInputBtn.disabled = true;
  parseHint.textContent = t("parse.running");
  try {
    const resp = await fetch("/api/parse-input", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const result = await resp.json();
    if (!result.ok) throw new Error(result.error || "解析失败");
    const data = result.data || {};
    if (data.city) setInputField("city", data.city);
    if (data.start) setInputField("start", data.start);
    if (data.keywords) setInputField("keywords", data.keywords);
    uiState.parseHint = {
      note: data.parse_note || "",
      source: data.source || "",
    };
    refreshParseHintDisplay();
    applyContentTranslationsInBackground(latestPlan, uiState.lastFoodData, [data.parse_note, data.location_note].filter(Boolean));
    if (data.needs_city_clarification) {
      showInputWarning({
        type: data.warning_type || "needs_city_clarification",
        title: data.warning_title || t("warn.needCityTitle"),
        message: data.location_note || data.parse_note || t("warn.needCityMsg"),
        city_candidates: data.city_candidates || [],
      });
    } else {
      await validateInputFields();
    }
  } catch (err) {
    uiState.parseHint = null;
    parseHint.textContent = t("parse.fail", { msg: tx(err.message) });
    applyContentTranslationsInBackground(latestPlan, uiState.lastFoodData, [err.message]);
  } finally {
    parseInputBtn.disabled = false;
  }
}

function setStatus(text, isError = false) {
  statusEl.textContent = text;
  statusEl.style.color = isError ? "#d92956" : "#344b9b";
}

function showLoading(show, message) {
  loaderText.textContent = message || t("loading.default");
  loadingOverlay.classList.toggle("hidden", !show);
}

function scrollToSection(sectionId) {
  const el = document.getElementById(sectionId);
  if (!el) return;
  navList.classList.add("hidden");
  navToggle.setAttribute("aria-expanded", "false");
  el.scrollIntoView({ behavior: "smooth", block: "start" });
}

function formatPrice(price) {
  if (!Number.isFinite(price) || price <= 0) return t("price.free");
  return `￥${price.toFixed(0)}`;
}

function planVariantName(variant) {
  const key = `variant.${variant}`;
  const translated = t(key);
  return translated !== key ? translated : t("variant.default");
}

function categoryLabel(cat) {
  const key = `cat.${cat || "其他"}`;
  const translated = t(key);
  if (translated !== key) return translated;
  return t("cat.其他");
}

function categoryEmoji(poi, isStart = false) {
  if (isStart) return "🗺️";
  const text = `${poi.category || ""} ${poi.name || ""} ${poi.type || ""}`;
  if (poi.category === "餐饮" || /餐|饭|吃|美食|小吃/.test(text)) return "🍴";
  if (poi.category === "商业" || /商场|购物|商业|步行街/.test(text)) return "🛍️";
  if (poi.category === "景点" || /公园|古迹|博物|广场|寺|风景/.test(text)) return "🏛️";
  if (poi.category === "文艺" || /咖啡|书店|文创|艺术|画廊/.test(text)) return "☕";
  if (poi.category === "亲子" || /亲子|儿童|游乐/.test(text)) return "🎠";
  return "📍";
}

function destroyCharts() {
  Object.values(chartInstances).forEach((chart) => chart.destroy());
  chartInstances = {};
}

function buildCategoryStats(route) {
  const stats = route?.category_stats;
  if (stats && Object.keys(stats).length) return stats;
  const fallback = {};
  for (const poi of route?.poi_list || []) {
    const cat = poi.category || "其他";
    fallback[cat] = (fallback[cat] || 0) + 1;
  }
  return fallback;
}

const VIBE_CHART_COLORS = ["#4a59ff", "#ed8936", "#38b2ac", "#805ad5", "#ecc94b", "#d92956"];

function renderPlanCompareCards(plan) {
  const items = plan?.user_insights?.plan_compare || (plan?.routes || []).map((route, i) => ({
    label: t("overview.planLabel", { n: i + 1, name: planVariantName(route.variant) }),
    tagline: route.tagline || "",
    distance_km: route.total_distance_km,
    duration_text: route.total_duration_text,
    poi_count: route.poi_count,
    avg_score: route.poi_list?.length
      ? (route.poi_list.reduce((s, p) => s + (p.score || 0), 0) / route.poi_list.length).toFixed(1)
      : "—",
  }));

  planCompareCards.innerHTML = items
    .map(
      (item) => `
      <div class="plan-compare-card">
        <div class="plan-compare-title">${item.label}</div>
        <div class="plan-compare-tag">${item.tagline ? pn(item.tagline) : t("overview.planDefault")}</div>
        <div class="plan-compare-metrics">
          <span>${t("overview.walkKm", { km: item.distance_km })}</span>
          <span>${t("overview.duration", { time: item.duration_text || "—" })}</span>
          <span>${t("overview.poiStats", { count: item.poi_count, score: item.avg_score })}</span>
        </div>
      </div>
    `
    )
    .join("");
}

function renderRouteVibeChart(route) {
  const ctx = document.getElementById("routeVibeChart");
  if (!ctx || !window.Chart) return;
  const stats = buildCategoryStats(route);
  const entries = Object.entries(stats).sort((a, b) => b[1] - a[1]);
  if (!entries.length) return;

  const labels = entries.map(([k]) => categoryLabel(k));
  const values = entries.map(([, v]) => v);
  const colors = entries.map((_, i) => VIBE_CHART_COLORS[i % VIBE_CHART_COLORS.length]);

  chartInstances.vibe = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels,
      datasets: [
        {
          label: t("chart.places"),
          data: values,
          backgroundColor: colors,
          borderColor: "#fff",
          borderWidth: 2,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "52%",
      plugins: {
        legend: {
          display: true,
          position: "bottom",
          labels: {
            boxWidth: 12,
            padding: 12,
            font: { size: 12 },
          },
        },
        tooltip: {
          callbacks: {
            label: (item) => {
              const total = values.reduce((sum, n) => sum + n, 0);
              const count = item.raw;
              const pct = total ? Math.round((count / total) * 100) : 0;
              return t("chart.tooltip", { count, pct });
            },
          },
        },
      },
    },
  });
}

function renderRouteHighlights(route) {
  const pois = [...(route?.poi_list || [])].sort((a, b) => (b.score || 0) - (a.score || 0)).slice(0, 3);
  if (!pois.length) {
    routeHighlights.innerHTML = `<li>${t("overview.noHighlights")}</li>`;
    return;
  }
  routeHighlights.innerHTML = pois
    .map(
      (poi, i) => `
      <li>
        <strong>${categoryEmoji(poi)} ${i + 1}. ${pn(poi.name)}</strong>
        <span>${t("overview.score", { score: poi.score.toFixed(1), cat: categoryLabel(poi.category || "其他") })}</span>
      </li>
    `
    )
    .join("");
}

function renderRouteOverview(plan) {
  if (!plan?.routes?.length) {
    routeOverviewPanel.classList.add("hidden");
    overviewEmpty.classList.remove("hidden");
    overviewContent.classList.add("hidden");
    destroyCharts();
    return;
  }

  routeOverviewPanel.classList.remove("hidden");
  overviewEmpty.classList.add("hidden");
  overviewContent.classList.remove("hidden");

  destroyCharts();
  renderPlanCompareCards(plan);

  const activeRoute = getRouteByIndex(
    activeRouteIndex >= 0 ? activeRouteIndex : 0,
    plan.tunedRouteActive
  );
  const routeForOverview = activeRoute || plan.routes[0];
  renderRouteHighlights(routeForOverview);

  requestAnimationFrame(() => {
    renderRouteVibeChart(routeForOverview);
    chartInstances.vibe?.resize();
  });
}

function buildRouteCardHtml(route, idx, options = {}) {
  const { isTuned = false, active = false } = options;
  const poiCount = route.poi_count || (route.poi_list || []).length;
  const pois = (route.poi_list || [])
    .map(
      (poi, i) => `
      <div class="poi-item">
        ${categoryEmoji(poi)} ${i + 1}. ${pn(poi.name)} · ${categoryLabel(poi.category || "其他")} · ${poi.score.toFixed(1)}
        <br/>
        ${pn(poi.address)}
      </div>
    `
    )
    .join("");

  const cats = Object.entries(route.category_stats || {})
    .map(([k, v]) => `${categoryLabel(k)}${v}`)
    .join(" / ");

  const title = isTuned
    ? t("route.tuned")
    : t("route.plan", { n: idx + 1, name: planVariantName(route.variant) });
  const startName = pn(route.start || latestPlan?.start_address || route.city);
  const durationPart = route.total_duration_text
    ? ` ｜ ${t("route.duration", { time: route.total_duration_text })}`
    : "";

  return `
    <div class="route-card ${active ? "active" : ""}" data-idx="${idx}" data-tuned="${isTuned}">
      <h3>${title}</h3>
      <p>${t("route.from", { start: startName })} ｜ ${t("route.poiCount", { count: poiCount })} ｜ ${t("route.walkKm", { km: route.total_distance_km })}${durationPart}</p>
      ${route.tagline ? `<p class="route-meta">${pn(route.tagline)}</p>` : ""}
      <p class="route-meta">${t("route.mainTypes", { types: cats || t("route.noTypes") })}</p>
      ${route.tuned_reason ? `<p class="route-meta">${t("route.tunedReason", { reason: tx(route.tuned_reason) })}</p>` : ""}
      ${pois}
      <div class="route-actions">
        <button type="button" class="map-view-btn" data-route-idx="${idx}" data-is-tuned="${isTuned}">${t("route.viewMap")}</button>
      </div>
    </div>
  `;
}

function resetUnifiedFood() {
  uiState.lastFoodData = null;
  unifiedFoodLabel.textContent = t("food.label");
  unifiedFoodLoader.classList.add("hidden");
  unifiedFoodSummary.classList.add("hidden");
  unifiedFoodSummary.textContent = "";
  unifiedFoodList.classList.add("hidden");
  unifiedFoodList.innerHTML = "";
}

function renderUnifiedFood(data) {
  unifiedFoodLoader.classList.add("hidden");
  unifiedFoodSummary.textContent = pn(data.summary || "");
  unifiedFoodSummary.classList.remove("hidden");
  unifiedFoodList.classList.remove("hidden");

  const items = data.items || [];
  if (!items.length) {
    unifiedFoodList.innerHTML = `<p class="empty-tip">${t("food.empty")}</p>`;
    unifiedFoodLabel.textContent = t("food.none");
    return;
  }

  unifiedFoodLabel.textContent = t("food.count", { n: items.length });
  unifiedFoodList.innerHTML = items
    .map(
      (item, i) => `
      <div class="food-item">
        <div class="food-title">🍴 ${i + 1}. ${pn(item.name)}</div>
        <div class="food-meta">${t("food.meta", { score: item.score.toFixed(1), price: formatPrice(item.price), dist: item.distance_m })}</div>
        <div class="food-addr">${pn(item.address)}</div>
        ${item.tel ? `<div class="food-tel">${t("food.tel", { tel: item.tel })}</div>` : ""}
      </div>
    `
    )
    .join("");
}

async function loadUnifiedFood() {
  const route = getRouteByIndex(activeRouteIndex, latestPlan?.tunedRouteActive);
  if (!route || !latestPlan?.city) {
    resetUnifiedFood();
    return;
  }

  unifiedFoodLabel.textContent = t("food.loadingLabel");
  unifiedFoodLoader.classList.remove("hidden");
  unifiedFoodSummary.classList.add("hidden");
  unifiedFoodList.classList.add("hidden");
  unifiedFoodList.innerHTML = "";

  try {
    const resp = await fetch("/api/nearby-food", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ city: latestPlan.city, route }),
    });
    const result = await resp.json();
    if (!result.ok) throw new Error(result.error || "检索失败");
    uiState.lastFoodData = result.data;
    loadContentTranslationsProgressive(latestPlan, result.data);
    renderUnifiedFood(result.data);
  } catch (err) {
    unifiedFoodLoader.classList.add("hidden");
    unifiedFoodSummary.textContent = t("food.searchFail", { msg: tx(err.message) });
    unifiedFoodSummary.classList.remove("hidden");
    unifiedFoodLabel.textContent = t("food.failLabel");
  }
}

function bindRouteCardEvents(container) {
  container.querySelectorAll(".map-view-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const isTuned = btn.dataset.isTuned === "true";
      focusRoute(Number(btn.dataset.routeIdx), isTuned);
    });
  });
}

function renderRoutes(data) {
  const routes = data.routes || [];
  routesEl.innerHTML = routes
    .map((route, idx) => buildRouteCardHtml(route, idx, { active: idx === activeRouteIndex && !data.tunedRouteActive }))
    .join("");

  bindRouteCardEvents(routesEl);
  loadUnifiedFood();
  renderRouteOverview(data);
}

function renderTunedRoute(route) {
  if (!route) {
    tunedRouteWrap.innerHTML = "";
    return;
  }
  tunedRouteWrap.innerHTML = buildRouteCardHtml(route, -1, { isTuned: true, active: !!latestPlan?.tunedRouteActive });
  bindRouteCardEvents(tunedRouteWrap);
  loadUnifiedFood();
  if (latestPlan) renderRouteOverview(latestPlan);
}

function getRouteByIndex(idx, isTuned = false) {
  if (isTuned) return latestPlan?.tunedRoute || null;
  return latestPlan?.routes?.[idx] || null;
}

async function ensureAmapLoaded() {
  if (amapReady && window.AMap) return;
  const resp = await fetch("/api/map-config");
  const cfg = await resp.json();
  if (!cfg.ok) throw new Error(cfg.error || "地图配置加载失败");
  lastMapConfig = cfg;

  if (cfg.setup_hint) {
    uiState.mapSetupHint = cfg.setup_hint;
    mapHint.textContent = tx(cfg.setup_hint);
  } else if (!cfg.security_configured) {
    mapHint.textContent = t("map.securityHint");
  }

  if (cfg.security_js_code) {
    window._AMapSecurityConfig = {
      securityJsCode: cfg.security_js_code,
    };
  }

  await new Promise((resolve, reject) => {
    if (window.AMap) {
      resolve();
      return;
    }
    const script = document.createElement("script");
    script.src = `https://webapi.amap.com/maps?v=2.0&key=${encodeURIComponent(cfg.key)}`;
    script.onload = resolve;
    script.onerror = () => reject(new Error("高德地图脚本加载失败，请检查 Key 是否开通 Web端(JS API)"));
    document.head.appendChild(script);
  });
  amapReady = true;
}

function initAmapIfNeeded() {
  if (amapMap) return Promise.resolve();
  return new Promise((resolve) => {
    amapMap = new AMap.Map("amapContainer", {
      zoom: 15,
      viewMode: "2D",
      resizeEnable: true,
      features: ["bg", "road", "building", "point"],
    });
    AMap.plugin(["AMap.Scale", "AMap.ToolBar"], () => {
      amapMap.addControl(new AMap.Scale());
      amapMap.addControl(new AMap.ToolBar({ position: "RB" }));
      resolve();
    });
  });
}

function clearMapOverlays() {
  if (!amapMap || !mapOverlays.length) return;
  amapMap.remove(mapOverlays);
  mapOverlays = [];
}

function createEmojiMarker(lng, lat, emoji, name) {
  const shortName = name.length > 8 ? `${name.slice(0, 8)}…` : name;
  const content = document.createElement("div");
  content.className = "emoji-marker";
  content.innerHTML = `<div class="emoji-icon">${emoji}</div><div class="emoji-name">${shortName}</div>`;
  return new AMap.Marker({
    position: [lng, lat],
    content,
    offset: new AMap.Pixel(-22, -48),
    title: name,
  });
}

async function renderAmapRoute(route) {
  if (!route?.poi_list?.length || !latestPlan) return;

  showLoading(true, t("loading.map"));
  try {
    await ensureAmapLoaded();
    await initAmapIfNeeded();
    clearMapOverlays();

    const pathResp = await fetch("/api/route-path", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        route,
        start_lng: latestPlan.start_lng,
        start_lat: latestPlan.start_lat,
      }),
    });
    const pathResult = await pathResp.json();
    if (!pathResult.ok) throw new Error(pathResult.error || "路径绘制失败");

    const amapPath = (pathResult.data.polyline || []).map((p) => [p[1], p[0]]);
    if (amapPath.length >= 2) {
      mapOverlays.push(
        new AMap.Polyline({
          path: amapPath,
          strokeColor: "#4a59ff",
          strokeWeight: 7,
          strokeOpacity: 0.92,
          lineJoin: "round",
          lineCap: "round",
          showDir: true,
        })
      );
    }

    mapOverlays.push(
      createEmojiMarker(
        latestPlan.start_lng,
        latestPlan.start_lat,
        categoryEmoji({}, true),
        pn(latestPlan.start_address) || t("route.start")
      )
    );

    route.poi_list.forEach((poi) => {
      mapOverlays.push(createEmojiMarker(poi.lng, poi.lat, categoryEmoji(poi), pn(poi.name)));
    });

    amapMap.add(mapOverlays);
    amapMap.setFitView(mapOverlays, false, [50, 50, 50, 50]);
    const currentZoom = amapMap.getZoom();
    if (currentZoom < 15) {
      amapMap.setZoom(15);
    }
    if (lastMapConfig?.setup_hint) {
      mapHint.textContent = tx(lastMapConfig.setup_hint);
    } else if (lastMapConfig?.security_configured === false || lastMapConfig?.using_js_key === false) {
      mapHint.textContent = t("map.jsKeyHint");
    } else {
      mapHint.textContent = t("map.loaded", { n: route.poi_list.length });
    }
  } finally {
    showLoading(false);
  }
}

async function focusRoute(idx, isTuned = false) {
  const route = getRouteByIndex(idx, isTuned);
  if (!route) return;

  activeRouteIndex = isTuned ? -1 : idx;
  latestPlan.tunedRouteActive = isTuned;
  renderRoutes(latestPlan);
  applyContentTranslationsInBackground(latestPlan);
  if (latestPlan.tunedRoute) renderTunedRoute(latestPlan.tunedRoute);
  renderRouteOverview(latestPlan);

  mapPanel.scrollIntoView({ behavior: "smooth", block: "start" });
  try {
    await renderAmapRoute(route);
  } catch (err) {
    mapHint.textContent = t("map.loadFail", { msg: tx(err.message) });
  }
}

async function generatePlan() {
  const btn = document.getElementById("generateBtn");
  if (btn.disabled) {
    if (inputMismatchActive) {
      setStatus(t("status.fixMismatch"), true);
    }
    return;
  }

  const payload = {
    ...getApiInputPayload(),
    route_count: 3,
  };
  if (!payload.city && !payload.start) {
    setStatus(t("status.needCityOrStart"), true);
    return;
  }

  const mismatch = await validateInputFields();
  if (mismatch) {
    setStatus(t("status.fixMismatch"), true);
    return;
  }

  btn.disabled = true;
  showLoading(true, t("loading.plan"));
  setStatus(t("status.planning"));
  try {
    const resp = await fetch("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await resp.json();
    if (!result.ok) throw new Error(result.error || "规划失败");

    latestPlan = result.data;
    latestPlan.tunedRoute = null;
    latestPlan.tunedRouteActive = false;
    activeRouteIndex = 0;
    uiState.aiAnswer = "";
    uiState.aiShowNoNewRoute = false;
    uiState.lastPlanStatus = null;
    uiState.lastErrorStatus = "";
    answerEl.textContent = "";
    tunedRouteWrap.innerHTML = "";

    uiState.lastPlanStatus = {
      cached: !!result.cached,
      start: latestPlan.start_address || payload.city,
      count: latestPlan.routes.length,
    };
    await loadContentTranslations(latestPlan, null, [], "high");
    refreshAllContentDisplays();
    loadContentTranslations(latestPlan, uiState.lastFoodData, [], "low").then((updated) => {
      if (updated) refreshAllContentDisplays();
    });
    if (latestPlan.routes?.length) {
      await renderAmapRoute(latestPlan.routes[0]);
    } else {
      uiState.lastFoodData = null;
      resetUnifiedFood();
    }
    refreshPlanStatusDisplay();
  } catch (err) {
    uiState.lastPlanStatus = null;
    uiState.lastErrorStatus = err.message;
    setStatus(t("status.fail", { msg: tx(err.message) }), true);
    applyContentTranslationsInBackground(latestPlan, uiState.lastFoodData, [err.message]);
  } finally {
    showLoading(false);
    updateGenerateButtonState();
  }
}

async function askQuestion() {
  const questionEl = document.getElementById("question");
  if (I18n.getLanguage() === "zh") syncInputOriginalsFromFields();
  const question = uiState.inputOriginals.question || questionEl.value.trim();
  if (!question) {
    answerEl.textContent = t("adjust.needQuestion");
    scrollToSection("adjustPanel");
    return;
  }
  if (!latestPlan?.routes?.length) {
    answerEl.textContent = t("adjust.needPlan");
    return;
  }

  showLoading(true, t("loading.adjust"));
  answerEl.textContent = "";
  uiState.aiAnswer = "";
  uiState.aiShowNoNewRoute = false;
  try {
    const resp = await fetch("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        question,
        plan: latestPlan,
        route_index: activeRouteIndex >= 0 ? activeRouteIndex : 0,
      }),
    });
    const result = await resp.json();
    if (!result.ok) throw new Error(result.error || "调整失败");

    uiState.aiAnswer = result.data.answer || "";
    uiState.aiShowNoNewRoute = false;
    await loadContentTranslations(latestPlan, uiState.lastFoodData, [uiState.aiAnswer], "high");
    refreshAnswerDisplay();
    if (result.data.tuned_route?.poi_list?.length) {
      latestPlan.tunedRoute = result.data.tuned_route;
      latestPlan.tunedRouteActive = true;
      renderTunedRoute(latestPlan.tunedRoute);
      refreshAllContentDisplays();
      await renderAmapRoute(latestPlan.tunedRoute);
    } else {
      latestPlan.tunedRoute = null;
      latestPlan.tunedRouteActive = false;
      latestPlan.tunedRouteActive = false;
      tunedRouteWrap.innerHTML = "";
      uiState.aiShowNoNewRoute = true;
      refreshAnswerDisplay();
    }
    scrollToSection("adjustPanel");
  } catch (err) {
    uiState.aiAnswer = "";
    uiState.aiShowNoNewRoute = false;
    uiState.lastErrorStatus = err.message;
    answerEl.textContent = t("adjust.fail", { msg: tx(err.message) });
    applyContentTranslationsInBackground(latestPlan, uiState.lastFoodData, [err.message]);
  } finally {
    showLoading(false);
  }
}

function renderPermissionReport(data) {
  uiState.permissionReport = data;
  refreshPermissionReportDisplay();
  permissionModal.classList.remove("hidden");
  applyContentTranslationsInBackground(latestPlan, uiState.lastFoodData);
}

async function runStartupPermissionCheck() {
  try {
    const resp = await fetch("/api/permission-check?quick=1");
    const result = await resp.json();
    if (!result.ok) return;
    renderPermissionReport(result.data);
    loadContentTranslations(null, null, [], "low");
  } catch {
    uiState.permissionReport = null;
    permissionSummary.textContent = t("perm.fail");
    permissionModal.classList.remove("hidden");
  }
}

navToggle.addEventListener("click", () => {
  const expanded = navList.classList.toggle("hidden") === false;
  navToggle.setAttribute("aria-expanded", expanded ? "true" : "false");
});

navList.querySelectorAll("button[data-target]").forEach((btn) => {
  btn.addEventListener("click", () => scrollToSection(btn.dataset.target));
});

document.getElementById("unifiedFoodToggle").addEventListener("click", () => {
  const wrap = document.getElementById("unifiedFoodWrap");
  const btn = document.getElementById("unifiedFoodToggle");
  const expanded = wrap.classList.toggle("expanded");
  btn.setAttribute("aria-expanded", expanded ? "true" : "false");
});

document.getElementById("generateBtn").addEventListener("click", generatePlan);
document.getElementById("parseInputBtn").addEventListener("click", parseNaturalLanguage);
document.getElementById("askBtn").addEventListener("click", askQuestion);
document.getElementById("closePermissionModal").addEventListener("click", () => {
  permissionModal.classList.add("hidden");
});
permissionModal.addEventListener("click", (e) => {
  if (e.target === permissionModal) permissionModal.classList.add("hidden");
});
cityInput.addEventListener("blur", () => {
  if (I18n.getLanguage() === "zh") syncInputOriginalsFromFields();
  validateInputFields();
});
startInput.addEventListener("blur", () => {
  if (I18n.getLanguage() === "zh") syncInputOriginalsFromFields();
  validateInputFields();
});
keywordsInput.addEventListener("blur", () => {
  if (I18n.getLanguage() === "zh") syncInputOriginalsFromFields();
});
nlInput.addEventListener("blur", () => {
  if (I18n.getLanguage() === "zh") syncInputOriginalsFromFields();
});
document.getElementById("question")?.addEventListener("blur", () => {
  if (I18n.getLanguage() === "zh") syncInputOriginalsFromFields();
});

window.addEventListener("citywalk:beforelangchange", (e) => {
  if (e.detail?.prevLang === "zh") syncInputOriginalsFromFields();
});

function ensureInputOriginalsSeeded() {
  const hasOriginal = Object.values(uiState.inputOriginals).some((v) => String(v || "").trim());
  if (hasOriginal) return;
  if (cityInput.value.trim() || startInput.value.trim() || keywordsInput.value.trim() || nlInput.value.trim()) {
    syncInputOriginalsFromFields();
  }
}

async function refreshUIAfterLangChange() {
  I18n.applyPage();
  updateGenerateButtonState();
  ensureInputOriginalsSeeded();
  refreshAllContentDisplays();

  if (I18n.getLanguage() === "zh") return;

  const updated = await loadContentTranslations(latestPlan, uiState.lastFoodData, collectInputOriginalTexts(), "high");
  if (updated) refreshAllContentDisplays();
  loadContentTranslations(latestPlan, uiState.lastFoodData, [], "low").then((done) => {
    if (done) refreshAllContentDisplays();
  });
}

setTimeout(runStartupPermissionCheck, 1500);

window.addEventListener("citywalk:langchange", refreshUIAfterLangChange);
