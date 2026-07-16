// ===== state =====
let state = null;
let aiLoopBusy = false;
let lastAiSeenLogIndex = -1;
let _nPlayers = 8;
let dashboardData = null;
let lastSessionsData = null;
let lastHistoryData = null;
let lastStatsData = null;
let activeDrill = JSON.parse(localStorage.getItem("poker_active_drill") || "null");
let newGameBusy = false;
let tableMutationBusy = false;
const requestFlights = new Map();
const {
  t,
  init: initI18n,
  locale: currentLocale,
  localeForIntl,
} = PokerI18n;
const {
  MESSAGES: UI_MESSAGES,
  allowPublicErrorCode,
  classifyApiFailure,
  shouldConfirmAbandon,
  buildNewGameBody,
  shouldRecoverIncompleteHand,
  selectToastReturnTarget,
  shouldFollowLog,
} = PokerUiSafety;

initI18n();

function failureMessage(failure) {
  if (failure?.publicCode === "INCOMPLETE_HAND_CONFLICT") return t("errors.unfinished");
  const keys = {
    conflict: "errors.conflict", capacity: "errors.capacity", ai: "errors.ai",
    review: "errors.review", service: "errors.service", offline: "errors.offlineTable",
    network: "errors.network", timeout: "errors.timeout", bad_request: "errors.badRequest",
    not_found: "errors.notFound", quota: "errors.quota", unknown: "errors.unknown",
  };
  if (failure?.kind === "offline" && failure.message === UI_MESSAGES.offlineCloud) {
    return t("errors.offlineCloud");
  }
  return t(keys[failure?.kind] || "errors.unknown");
}

class SafeApiError extends Error {
  constructor(failure, status = 0) {
    super(failureMessage(failure));
    this.name = "SafeApiError";
    this.status = status;
    this.kind = failure.kind;
    this.retryable = failure.retryable;
    this.publicMessage = failureMessage(failure);
    this.publicCode = allowPublicErrorCode(failure.publicCode);
  }
}

const INSTALLATION_ID = (() => {
  let value = localStorage.getItem("poker_installation_id");
  if (!value) {
    value = `web-${crypto.randomUUID()}`;
    localStorage.setItem("poker_installation_id", value);
  }
  return value;
})();

// Default lineups
const DEFAULT_4 = ["nit", "gto", "lag"];
const DEFAULT_6 = ["live_lag", "live_station", "live_nit",
                   "live_lag", "live_station"];
const DEFAULT_8 = ["live_lag_rules", "live_station_rules", "live_nit_rules", "gto_rules",
                   "lag_rules", "station_rules", "nit_rules"];

// ===== utility =====
const SUIT_GLYPH = { s: "♠", h: "♥", d: "♦", c: "♣" };
const SUIT_COLOR = { s: "black", c: "black", h: "red", d: "red" };

function cardEl(cardStr, { community = false } = {}) {
  const div = document.createElement("div");
  div.className = "card";
  if (community) div.classList.add("community-card");
  if (!cardStr) {
    div.classList.add("back");
    return div;
  }
  const rank = cardStr[0];
  const suit = cardStr[1];
  div.classList.add(SUIT_COLOR[suit]);
  div.innerHTML = `
    <div class="rank">${rank === "T" ? "10" : rank}</div>
    <div class="suit">${SUIT_GLYPH[suit]}</div>
    <div class="rank-bottom">${rank === "T" ? "10" : rank}</div>
  `;
  return div;
}

function miniCard(cardStr) {
  const c = cardEl(cardStr);
  c.style.width = "30px";
  c.style.height = "42px";
  return c;
}

function $(sel, root = document) { return root.querySelector(sel); }
function $$(sel, root = document) { return [...root.querySelectorAll(sel)]; }
function syncModalOpenState() {
  document.body.classList.toggle("modal-open", Boolean($(".modal:not(.hidden)")));
}
function bb(chips) {
  const blind = state?.big_blind || 20;
  const value = Number(chips || 0) / blind;
  return `${Number.isInteger(value) ? value : value.toFixed(1)} BB`;
}

const toastFocus = { token: 0, returnFocus: null };

function canReceiveFocus(element) {
  if (!element?.isConnected || element.disabled || element.getAttribute?.("aria-hidden") === "true") return false;
  const style = window.getComputedStyle(element);
  if (style.display === "none" || style.visibility === "hidden" || element.getClientRects().length === 0) return false;
  return element.matches("button, a[href], input, select, textarea, [tabindex]")
    && element.getAttribute("tabindex") !== "-1";
}

function visibleModalFocusTarget() {
  const visibleModal = $$(".modal:not(.hidden)").find(modal => modal.getClientRects().length > 0);
  if (!visibleModal) return null;
  const scope = $("[role='dialog']", visibleModal) || $(".modal-content", visibleModal);
  return $$(`button, a[href], input, select, textarea, [tabindex]`, scope)
    .find(canReceiveFocus) || null;
}

function hideToast({ restoreFocus = false, respectFocus = false, token = toastFocus.token } = {}) {
  const toast = $("#runtime-toast");
  if (token !== toastFocus.token) return;
  if (respectFocus && toast.contains(document.activeElement)) return;
  clearTimeout(showToast._timer);
  const focusWasInToast = toast.contains(document.activeElement);
  toast.classList.add("hidden");
  if (restoreFocus && focusWasInToast) {
    const gameView = !$("#game-view").classList.contains("hidden") ? $("#game-view") : null;
    const target = selectToastReturnTarget({
      dialogTarget: visibleModalFocusTarget(),
      returnFocus: toastFocus.returnFocus,
      gameTarget: gameView,
      fallbackTarget: $("#nav-home"),
    }, element => {
      if (element === gameView) {
        return element?.isConnected && element.getClientRects().length > 0;
      }
      return canReceiveFocus(element);
    });
    target?.focus();
  }
  toastFocus.returnFocus = null;
}

function showToast(message, { tone = "info", duration = 7000, returnFocus = null } = {}) {
  const toast = $("#runtime-toast");
  const token = ++toastFocus.token;
  const activeElement = document.activeElement;
  toastFocus.returnFocus = returnFocus
    || (toast.contains(activeElement) ? toastFocus.returnFocus : activeElement);
  $("#runtime-toast-message").textContent = String(message).slice(0, 240);
  toast.dataset.tone = tone;
  toast.classList.remove("hidden");
  clearTimeout(showToast._timer);
  if (duration > 0) {
    showToast._timer = setTimeout(() => hideToast({ token, respectFocus: true }), duration);
  }
}

function showApiError(error, { returnFocus = null } = {}) {
  const message = error instanceof SafeApiError ? error.publicMessage : t("errors.unknown");
  showToast(message, { tone: "error", returnFocus });
  return message;
}

const abandonDialog = (() => {
  let pending = null;
  let previousFocus = null;

  const modal = () => $("#abandon-modal");
  const confirmButton = () => $("#btn-confirm-abandon");
  const cancelButton = () => $("#btn-cancel-abandon");
  const closeButton = () => $("#btn-close-abandon");
  const errorRegion = () => $("#abandon-error");
  const errorMessage = () => $("#abandon-error-message");
  const dismissErrorButton = () => $("#btn-dismiss-abandon-error");

  function focusable() {
    return $$("button", modal()).filter(canReceiveFocus);
  }

  function clearError() {
    errorMessage().textContent = "";
    errorRegion().classList.add("hidden");
  }

  function showError(error) {
    errorMessage().textContent = error instanceof SafeApiError
      ? error.publicMessage
      : t("errors.unknown");
    errorRegion().classList.remove("hidden");
  }

  function close(result) {
    if (!pending) return;
    const current = pending;
    pending = null;
    modal().classList.add("hidden");
    syncModalOpenState();
    clearError();
    confirmButton().disabled = false;
    confirmButton().textContent = t("abandon.discard");
    cancelButton().disabled = false;
    closeButton().disabled = false;
    if (previousFocus?.isConnected) previousFocus.focus();
    current.resolve(result);
  }

  async function confirm() {
    if (!pending || pending.busy) return;
    pending.busy = true;
    clearError();
    confirmButton().disabled = true;
    confirmButton().textContent = t("abandon.starting");
    cancelButton().disabled = true;
    closeButton().disabled = true;
    try {
      await pending.action();
      close(true);
    } catch (error) {
      pending.busy = false;
      confirmButton().disabled = false;
      confirmButton().textContent = t("abandon.retry");
      cancelButton().disabled = false;
      closeButton().disabled = false;
      showError(error);
      confirmButton().focus();
    }
  }

  function cancel() {
    if (!pending?.busy) close(false);
  }

  function open(action) {
    if (pending) return pending.promise;
    previousFocus = document.activeElement;
    let resolvePromise;
    const promise = new Promise(resolve => { resolvePromise = resolve; });
    pending = { action, busy: false, promise, resolve: resolvePromise };
    clearError();
    modal().classList.remove("hidden");
    syncModalOpenState();
    requestAnimationFrame(() => cancelButton().focus());
    return promise;
  }

  confirmButton().addEventListener("click", confirm);
  cancelButton().addEventListener("click", cancel);
  closeButton().addEventListener("click", cancel);
  dismissErrorButton().addEventListener("click", event => {
    event.stopPropagation();
    clearError();
    confirmButton().focus();
  });
  modal().addEventListener("click", event => {
    if (event.target === modal()) cancel();
  });
  document.addEventListener("keydown", event => {
    if (!pending) return;
    if (event.key === "Escape") {
      event.preventDefault();
      cancel();
      return;
    }
    if (event.key !== "Tab") return;
    const items = focusable();
    if (!items.length) return;
    const first = items[0];
    const last = items.at(-1);
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  return Object.freeze({ open });
})();

const paywallDialog = (() => {
  let returnFocus = null;

  const modal = () => $("#paywall-modal");
  const dialog = () => $(".paywall-modal", modal());
  const closeButton = () => $("#btn-close-paywall");

  function focusable() {
    return $$("button, a[href], input, select, textarea, [tabindex]", dialog())
      .filter(canReceiveFocus);
  }

  function open(trigger = document.activeElement) {
    if (modal().classList.contains("hidden")) returnFocus = trigger;
    modal().classList.remove("hidden");
    syncModalOpenState();
    requestAnimationFrame(() => closeButton().focus());
  }

  function close() {
    if (modal().classList.contains("hidden")) return;
    modal().classList.add("hidden");
    syncModalOpenState();
    const target = canReceiveFocus(returnFocus) ? returnFocus : $("#nav-home");
    returnFocus = null;
    target.focus();
  }

  closeButton().addEventListener("click", close);
  modal().addEventListener("click", event => {
    if (event.target === modal()) close();
  });
  document.addEventListener("keydown", event => {
    if (modal().classList.contains("hidden")) return;
    if (event.key === "Escape") {
      event.preventDefault();
      close();
      return;
    }
    if (event.key !== "Tab") return;
    const items = focusable();
    if (!items.length) return;
    const first = items[0];
    const last = items.at(-1);
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  return Object.freeze({ open, close });
})();

function applyTableMode(playerCount) {
  const layoutCount = playerCount <= 4 ? 4 : (playerCount <= 6 ? 6 : 8);
  if ([4, 6, 8].includes(playerCount)) _nPlayers = playerCount;
  const table = document.querySelector(".table");
  if (!table) return;
  table.classList.remove("max-4", "max-6", "max-8");
  table.classList.add(`max-${layoutCount}`);
}

// ===== render =====
function render({ skipEffects = false } = {}) {
  if (!state) return;
  applyTableMode(state.player_count || state.players?.length || 4);

  $("#action-log-title").textContent = t("table.handLog", { number: `#${state.hand_number}` });
  const displayedPot = state.street === "hand_over"
    ? (state.winners || []).reduce((total, winner) => total + (winner.amount || 0), 0)
    : state.pot;
  $("#pot-amount").textContent = bb(displayedPot);
  $("#street-label").textContent = streetLabel(state.street);

  // training mode indicator
  const toolbarSub = $(".game-toolbar .sub");
  if (toolbarSub) toolbarSub.textContent = t(state.train_mode ? "table.directedLab" : "table.offlineBots", { count: state.players.length });
  const drillChip = $("#active-drill-chip");
  if (drillChip) {
    drillChip.classList.toggle("hidden", !activeDrill);
    if (activeDrill) {
      const leakId = activeDrill.template_id || activeDrill.leak_id;
      const targetName = leakId ? t(`leaks.${leakId}.title`) : (activeDrill.title || t("dashboard.drill"));
      $(".drill-name", drillChip).textContent = targetName;
      const accessibleTarget = t("dashboard.target", { target: targetName });
      drillChip.setAttribute("aria-label", accessibleTarget);
      drillChip.title = accessibleTarget;
    } else {
      drillChip.removeAttribute("aria-label");
      drillChip.removeAttribute("title");
    }
  }

  // community cards
  const community = $("#community");
  community.innerHTML = "";
  state.board.forEach(c => community.appendChild(cardEl(c, { community: true })));
  // pad with backs to keep layout stable when fewer than 5
  for (let i = state.board.length; i < 5; i++) {
    const ph = document.createElement("div");
    ph.className = "card community-card";
    ph.style.visibility = "hidden";
    community.appendChild(ph);
  }

  const isHandOver = state.street === "hand_over";

  // seats
  for (let seatNum = 0; seatNum < 8; seatNum++) {
    $(`#seat-${seatNum}`)?.classList.toggle("seat-unused", seatNum >= state.players.length);
  }
  state.players.forEach(p => {
    const seat = $(`#seat-${p.seat}`);
    if (!seat) return;
    seat.classList.toggle("to-act", p.is_to_act);
    seat.classList.toggle("folded", p.folded);

    const persTag = p.personality ? `<span class="pers-tag">${p.personality}</span>` : "";
    $(".player-name", seat).innerHTML = `${p.is_human ? t("table.you") : p.name}${persTag}`;
    $(".player-stack", seat).textContent = bb(p.stack) + (p.all_in ? ` · ${t("table.allIn")}` : "");

    const cardsBox = $(".player-cards", seat);
    cardsBox.innerHTML = "";
    if (isHandOver && !p.is_human && p.hole_cards) {
      // hand over: show card backs + peek button. Click to flip.
      cardsBox.appendChild(cardEl(null));
      cardsBox.appendChild(cardEl(null));
      cardsBox.dataset.holeCards = JSON.stringify(p.hole_cards);
      cardsBox.dataset.revealed = "false";
    } else if (p.folded) {
      // mid-hand: folded opponent, no cards
    } else if (p.hole_cards) {
      p.hole_cards.forEach(c => cardsBox.appendChild(cardEl(c)));
    } else {
      // hidden — show backs
      cardsBox.appendChild(cardEl(null));
      cardsBox.appendChild(cardEl(null));
    }

    const betBox = $(".player-bet", seat);
    betBox.textContent = bb(p.invested_total);
    betBox.classList.add("has-bet");

    $(".dealer-button", seat).classList.toggle("hidden", !p.is_button);

    // peek button: visible during hand_over for AI seats
    const peekBtn = $(".peek-btn", seat);
    if (peekBtn) {
      if (isHandOver && !p.is_human && p.hole_cards) {
        peekBtn.classList.remove("hidden");
        peekBtn.classList.toggle("revealed", false);
        peekBtn.onclick = () => togglePeek(seat.id, p.seat);
      } else {
        peekBtn.classList.add("hidden");
      }
    }
  });

  // action log
  const log = $("#action-log");
  const followNewestAction = shouldFollowLog(log);
  const previousActionScrollTop = log.scrollTop;
  log.innerHTML = "";
  let lastStreet = null;
  state.history.forEach(h => {
    if (h.street !== lastStreet) {
      const div = document.createElement("div");
      div.className = "street-divider";
      div.textContent = streetLabel(h.street);
      log.appendChild(div);
      lastStreet = h.street;
    }
    const e = document.createElement("div");
    e.className = "entry";
    let amt = "";
    if (["call", "bet", "raise", "post-sb", "post-bb"].includes(h.action)) {
      amt = bb(h.amount);
    }
    e.innerHTML = `<span class="who">${h.seat === 0 ? t("table.you") : h.name}</span><span class="what">${actionLabel(h.action)}</span><span class="amt">${amt}</span>`;
    log.appendChild(e);
  });
  log.scrollTop = followNewestAction ? log.scrollHeight : previousActionScrollTop;

  // AI reasoning
  const reasoningBox = $("#ai-reasoning");
  reasoningBox.innerHTML = "";
  const reasons = state.ai_reasoning || {};
  const reasonKeys = state.ai_reasoning_keys || {};
  Object.keys(reasons).sort((a, b) => +a - +b).forEach(idx => {
    const h = state.history[+idx];
    if (!h) return;
    const div = document.createElement("div");
    div.className = "quote";
    const street = streetLabel(h.street);
    const act = actionLabel(h.action);
    const reasonKey = reasonKeys[idx];
    const reason = reasonKey && t(reasonKey) ? t(reasonKey) : reasons[idx];
    div.innerHTML = `<span class="who">${h.seat === 0 ? t("table.you") : h.name}</span> · ${street} · ${act}<br>"${reason}"`;
    reasoningBox.appendChild(div);
  });
  reasoningBox.scrollTop = reasoningBox.scrollHeight;

  // action bar
  renderActionBar();

  // hand-over: show review panel (左下角常驻面板，取代弹窗)
  if (state.street === "hand_over") {
    updateReviewPanel({ skipEffects });
    $("#btn-next-hand").disabled = false;
  } else {
    hideReviewPanel();
    $("#btn-next-hand").disabled = true;
  }
}

function streetLabel(street) { return t(`street.${street}`) || String(street || "").toUpperCase(); }
function actionLabel(action) { return t(`action.${action}`) || String(action || "").toUpperCase(); }

function renderActionBar() {
  const bar = $("#action-bar");
  const you = (state.players || []).find(p => p.is_human);

  // if human is busted, show rebuy bar and hide normal controls
  const rebuyBar = $("#rebuy-bar");
  const normalBar = $("#normal-bar");
  if (you && you.stack === 0 && state.street !== "hand_over" && state.street !== "showdown") {
    normalBar.classList.add("hidden");
    rebuyBar.classList.remove("hidden");
    bar.classList.remove("disabled");
    return;
  }
  // normal flow
  rebuyBar.classList.add("hidden");
  normalBar.classList.remove("hidden");

  const buttons = $$("#action-bar .action-buttons button");
  buttons.forEach(b => b.disabled = true);
  $(".raise-controls").classList.add("hidden");

  const legal = state.your_legal_actions;
  if (!legal || state.street === "hand_over" || state.street === "showdown") {
    bar.classList.add("disabled");
    return;
  }
  bar.classList.remove("disabled");

  const types = {};
  legal.actions.forEach(a => types[a.type] = a);

  // fold
  if (types.fold) $("[data-action='fold']").disabled = false;

  // check vs call
  if (types.check) {
    const btn = $("[data-action='check']");
    btn.disabled = false;
    btn.classList.remove("hidden");
    $("[data-action='call']").classList.add("hidden");
  } else {
    $("[data-action='check']").classList.add("hidden");
    if (types.call) {
      const btn = $("[data-action='call']");
      btn.disabled = false;
      btn.classList.remove("hidden");
      $(".sub-amt", btn).textContent = bb(types.call.amount);
    }
  }

  // bet vs raise
  const raiseBtn = $("[data-action='raise']");
  if (types.bet) {
    raiseBtn.disabled = false;
    $(".action-copy", raiseBtn).textContent = t("table.bet");
    $(".sub-amt", raiseBtn).textContent = "";
    raiseBtn.dataset.actionType = "bet";
    raiseBtn.dataset.minTo = types.bet.min;
    raiseBtn.dataset.maxTo = types.bet.max;
  } else if (types.raise) {
    raiseBtn.disabled = false;
    $(".action-copy", raiseBtn).textContent = t("table.raise");
    $(".sub-amt", raiseBtn).textContent = t("table.raiseTo", { amount: bb(types.raise.min_to) });
    raiseBtn.dataset.actionType = "raise";
    raiseBtn.dataset.minTo = types.raise.min_to;
    raiseBtn.dataset.maxTo = types.raise.max_to;
  }
}

// ===== review panel (左下角常驻) =====
let _lastReviewedHand = -1;

function updateReviewPanel({ skipEffects = false } = {}) {
  const panel = $("#review-panel");
  panel.classList.remove("hidden");
  // 新一手结束时重置教练区，并保持展开
  const isNewHand = state.hand_number !== _lastReviewedHand;
  if (isNewHand) {
    _lastReviewedHand = state.hand_number;
    panel.classList.remove("collapsed");
    $("#review-toggle").textContent = "−";
    const note = $("#coach-note");
    note.textContent = "";
    note.classList.add("hidden");
    $("#btn-coach").disabled = false;
    $("#btn-coach").textContent = t("review.deep");
    if (!skipEffects) {
      track("hand_completed", { session_id: state.session_id, hand_number: state.hand_number });
      loadDashboard().catch(showApiError);
    }
  }

  $("#review-title-text").textContent = t("review.completeTitle", { number: state.hand_number });

  const reveal = $("#reveal-cards");
  reveal.innerHTML = "";
  let anyShown = false;
  state.players.forEach(p => {
    if (p.folded || !p.hole_cards) return;
    anyShown = true;
    const row = document.createElement("div");
    row.className = "reveal-row";
    const nm = document.createElement("div");
    nm.className = "name";
    nm.textContent = p.is_human ? t("table.you") : p.name;
    const cards = document.createElement("div");
    cards.className = "mini-cards";
    p.hole_cards.forEach(c => cards.appendChild(cardEl(c)));
    row.append(nm, cards);
    reveal.appendChild(row);
  });
  if (!anyShown) {
    reveal.innerHTML = `<div style="font-size:11px;color:var(--text-dim);">${t("review.noShowdown")}</div>`;
  }

  const w = $("#winners-list");
  w.innerHTML = (state.winners || []).map(x => `🏆 ${winnerText(x)}`).join("<br>");
}

function winnerText(winner) {
  const names = (winner.seats || []).map(seat => {
    const player = state.players?.find(item => item.seat === seat);
    return player?.is_human ? t("table.you") : (player?.name || "");
  }).filter(Boolean).join(", ");
  const amount = bb(winner.amount || 0);
  if (winner.outcome === "folded") return t("winner.folded", { name: names, amount });
  if (winner.outcome === "showdown" && winner.rank_key) {
    return t("winner.showdown", { name: names, amount, rank: t(`rank.${winner.rank_key}`) });
  }
  return winner.reason || "";
}

function hideReviewPanel() {
  $("#review-panel").classList.add("hidden");
}

function toggleReviewPanel() {
  const panel = $("#review-panel");
  panel.classList.toggle("collapsed");
  $("#review-toggle").textContent = panel.classList.contains("collapsed") ? "+" : "−";
}

function togglePeek(seatId, seatNum) {
  const seat = $(`#${seatId}`);
  const cardsBox = $(".player-cards", seat);
  const peekBtn = $(".peek-btn", seat);
  const revealed = cardsBox.dataset.revealed === "true";
  if (revealed) {
    cardsBox.innerHTML = "";
    cardsBox.appendChild(cardEl(null));
    cardsBox.appendChild(cardEl(null));
    cardsBox.dataset.revealed = "false";
    peekBtn.classList.remove("revealed");
  } else {
    const holeCards = JSON.parse(cardsBox.dataset.holeCards || "[]");
    cardsBox.innerHTML = "";
    holeCards.forEach(c => cardsBox.appendChild(cardEl(c)));
    cardsBox.dataset.revealed = "true";
    peekBtn.classList.add("revealed");
  }
}

// ===== stats modal =====
async function openStats() {
  const modal = $("#stats-modal");
  modal.classList.remove("hidden");
  const body = $("#stats-body");
  body.style.color = "";
  body.innerHTML = `<div style='color:var(--text-dim);font-size:13px;'>${t("history.loading")}</div>`;
  try {
    // 先拉 sessions 填下拉框，再拉默认 session 的 stats
    await populateSessionSelect();
    await loadStatsForSelected();
  } catch (e) {
    const message = showApiError(e);
    body.textContent = message;
    body.style.color = "var(--danger)";
  }
}

async function populateSessionSelect() {
  const data = await api("/api/sessions");
  lastSessionsData = data;
  renderSessionSelect(data);
}

function renderSessionSelect(data) {
  const sel = $("#session-select");
  const sessions = data.sessions || [];
  const current = data.current;
  sel.innerHTML = "";

  if (sessions.length === 0) {
    const opt = document.createElement("option");
    opt.value = ""; opt.textContent = t("history.noHands");
    opt.disabled = true; opt.selected = true;
    sel.appendChild(opt);
    return;
  }

  sessions.forEach(s => {
    const opt = document.createElement("option");
    opt.value = s.id;
    const date = new Date(s.started_at).toLocaleString(localeForIntl(), { hour12: false });
    const opps = (s.opponents || []).join(" + ");
    const chips = s.you_chips_won;
    const sign = chips > 0 ? "+" : "";
    const isCurrent = s.id === current ? ` · ${t("history.current")}` : "";
    opt.textContent = `#${s.id} · ${date} · ${opps} · ${t("history.hands", { count: s.hand_count })} · ${sign}${bb(chips)}${isCurrent}`;
    if (s.id === current) opt.selected = true;
    sel.appendChild(opt);
  });
  // default to the topmost (most recent) if no current
  if (current == null && sel.options.length > 0) sel.options[0].selected = true;
}

async function loadStatsForSelected() {
  const sel = $("#session-select");
  const sid = sel.value;
  const url = sid ? `/api/stats?session_id=${sid}` : "/api/stats";
  const data = await api(url);
  renderStats(data);
}

// ===== history modal =====
async function openHistory() {
  const modal = $("#history-modal");
  modal.classList.remove("hidden");
  await renderHistory();
}

async function renderHistory() {
  const list = $("#history-list");
  list.style.color = "";
  list.innerHTML = `<div class="chart-empty">${t("history.loading")}</div>`;
  let data;
  try {
    data = await api("/api/sessions");
  } catch (e) {
    const message = showApiError(e);
    list.textContent = message;
    list.style.color = "var(--danger)";
    return;
  }
  lastHistoryData = data;
  renderHistoryData(data);
}

function renderHistoryData(data) {
  const list = $("#history-list");
  const sessions = data.sessions || [];
  const current = data.current;

  if (sessions.length === 0) {
    list.innerHTML = `<div class="chart-empty">${t("history.empty")}</div>`;
    return;
  }

  list.innerHTML = "";
  sessions.forEach(s => list.appendChild(renderHistoryCard(s, current)));
}

function renderHistoryCard(s, current) {
  const card = document.createElement("div");
  card.className = "history-card";
  if (s.id === current) card.classList.add("current");
  if (s.hand_count === 0) card.classList.add("empty");

  const stacks = sessionStackEntries(s);
  const allBusted = stacks.length > 0 && stacks.every(item => item.stack === 0);
  if (allBusted) card.classList.add("busted");

  // header line
  const date = new Date(s.started_at).toLocaleString(localeForIntl(), { hour12: false });
  const opps = (s.opponents || []).join(" + ");
  const chips = s.you_chips_won;
  const sign = chips > 0 ? "+" : "";
  const chipsClass = chips > 0 ? "hc-pos" : chips < 0 ? "hc-neg" : "";

  const isCurrent = s.id === current ? `<span class="hc-current-tag">${t("history.current")}</span>` : "";

  let stacksLine = "";
  if (stacks.length > 0) {
    stacksLine = `<div class="hc-stacks">${t("history.lastStacks")} ` +
      stacks.map(item => `<span>S${item.seat} ${item.name} ${bb(item.stack)}</span>`).join("") +
      `</div>`;
  } else {
    stacksLine = `<div class="hc-stacks" style="font-style:italic;">${t("history.noHands")}</div>`;
  }

  card.innerHTML = `
    <div class="hc-meta">
      <div class="hc-title">
        <span class="hc-id">#${s.id}</span>
        <span>${opps}</span>
        ${isCurrent}
      </div>
      <div class="hc-row">
        ${date} · ${t("history.hands", { count: s.hand_count })} ·
        <span class="${chipsClass}">${sign}${bb(chips)}</span>
      </div>
      ${stacksLine}
    </div>
    <div class="hc-actions">
      <button class="hc-view ghost">${t("history.view")}</button>
      <button class="hc-resume primary" ${allBusted || s.id === current ? "disabled" : ""}>${t("history.resume")}</button>
      <button class="hc-delete danger" ${s.id === current ? "disabled" : ""}>${t("history.delete")}</button>
    </div>
  `;

  card.querySelector(".hc-view").addEventListener("click", () => {
    $("#history-modal").classList.add("hidden");
    openStatsForSession(s.id).catch(showApiError);
  });
  card.querySelector(".hc-resume").addEventListener("click", () => resumeSession(s));
  card.querySelector(".hc-delete").addEventListener("click", () => deleteSessionFlow(s));

  return card;
}

function sessionStackEntries(s) {
  const stacks = s.last_stacks;
  if (!stacks) return [];
  if (Array.isArray(stacks)) return stacks;
  // Compatibility with sessions returned by older running backends.
  return Object.entries(stacks).map(([name, stack], seat) => ({ seat, name, stack }));
}

async function openStatsForSession(sessionId) {
  await openStats();
  const sel = $("#session-select");
  sel.value = String(sessionId);
  await loadStatsForSelected();
}

async function resumeSession(s) {
  if (state && !["hand_over", "showdown"].includes(state.street)) {
    showToast(t("history.finishCurrent"), { tone: "error" });
    return;
  }
  const opps = (s.opponents || []).join(" + ");
  const stackEntries = sessionStackEntries(s);
  const stacksStr = stackEntries.length
    ? stackEntries.map(item => `S${item.seat} ${item.name} ${bb(item.stack)}`).join(", ")
    : t("history.eachPlayer", { amount: bb(s.starting_stack) });
  const ok = confirm(t("history.resumeConfirm", { id: s.id, opponents: opps, stacks: stacksStr }));
  if (!ok) return;
  try {
    state = await api(`/api/sessions/${s.id}/resume`, { method: "POST" });
    $("#history-modal").classList.add("hidden");
    render();
    driveAI();
  } catch (e) {
    showApiError(e);
  }
}

async function deleteSessionFlow(s) {
  const opps = (s.opponents || []).join(" + ");
  const ok = confirm(t("history.deleteConfirm", {
    id: s.id, opponents: opps, hands: t("history.hands", { count: s.hand_count }),
  }));
  if (!ok) return;
  try {
    await api(`/api/sessions/${s.id}`, { method: "DELETE" });
    await renderHistory();
  } catch (e) {
    showApiError(e);
  }
}

function renderStats(data) {
  lastStatsData = data;
  const players = data.players || [];
  const meta = $("#stats-meta");
  const charts = $("#stats-charts");
  const body = $("#stats-body");

  if (players.length === 0) {
    meta.textContent = t("stats.noHands");
    charts.innerHTML = "";
    body.innerHTML =
      `<div class="chart-empty">${t("stats.unlock")}</div>`;
    return;
  }
  const totalHands = Math.max(...players.map(p => p.hands));
  meta.textContent = t("stats.completed", { count: totalHands });

  // sort: You first, then by personality
  const order = { human: 0, gto: 1, lag: 2, nit: 3, station: 4 };
  players.sort((a, b) => (order[a.personality] ?? 9) - (order[b.personality] ?? 9));

  // ---- charts (You only) ----
  charts.innerHTML = "";
  const you = players.find(p => p.personality === "human");
  const timeline = data.timeline || [];
  if (you && timeline.length >= 1) {
    charts.appendChild(buildChipsChart(you, timeline));
    charts.appendChild(buildVpipPfrChart(you, timeline));
  } else {
    charts.innerHTML = `<div class="chart-empty" style="grid-column: 1 / -1;">${t("stats.unlockTrends")}</div>`;
  }

  body.innerHTML = "";
  players.forEach(p => body.appendChild(playerStatsCard(p)));
}

// ---- chart builders ----
function buildChipsChart(you, timeline) {
  const card = document.createElement("div");
  card.className = "chart-card";
  const points = timeline.map(t => ({
    x: t.hand,
    y: (t.snapshots[you.key] || {}).chips_won ?? 0,
  }));
  const cur = you.chips_won;
  const sign = cur > 0 ? "+" : "";
  const cls = cur > 0 ? "pos" : cur < 0 ? "neg" : "";
  card.innerHTML = `
    <div class="chart-title">
      <span>${t("stats.stackTrend")}</span>
      <span class="chart-current ${cls}">${sign}${bb(cur)}</span>
    </div>
    ${renderLineChart(points, { fill: true, baseline: 0, color: "var(--good)", colorNeg: "var(--danger)" })}
  `;
  return card;
}

function buildVpipPfrChart(you, timeline) {
  const card = document.createElement("div");
  card.className = "chart-card";
  const vpipPts = timeline.map(t => ({ x: t.hand, y: (t.snapshots[you.key] || {}).vpip ?? null }));
  const pfrPts  = timeline.map(t => ({ x: t.hand, y: (t.snapshots[you.key] || {}).pfr  ?? null }));
  const curVpip = you.vpip == null ? "—" : `${you.vpip}%`;
  const curPfr  = you.pfr  == null ? "—" : `${you.pfr}%`;
  card.innerHTML = `
    <div class="chart-title">
      <span>${t("stats.styleTrend")}</span>
      <span class="chart-current">VPIP ${curVpip} · PFR ${curPfr}</span>
    </div>
    ${renderMultiLine(
      [
        { points: vpipPts, color: "#4a90d9" },
        { points: pfrPts,  color: "#d4a857" },
      ],
      { yMin: 0, yMax: 100 }
    )}
    <div class="chart-legend">
      <span class="legend-item"><span class="legend-swatch" style="background:#4a90d9"></span>VPIP</span>
      <span class="legend-item"><span class="legend-swatch" style="background:#d4a857"></span>PFR</span>
    </div>
  `;
  return card;
}

// pure SVG line chart
function renderLineChart(points, opts = {}) {
  if (points.length < 1) return "";
  const W = 400, H = 140, P = 22; // padding
  const xs = points.map(p => p.x);
  const ys = points.map(p => p.y);
  const xMin = Math.min(...xs), xMax = Math.max(...xs);
  let yMin = opts.yMin ?? Math.min(...ys, opts.baseline ?? Infinity);
  let yMax = opts.yMax ?? Math.max(...ys, opts.baseline ?? -Infinity);
  if (yMin === yMax) { yMin -= 1; yMax += 1; }
  const xSpan = Math.max(1, xMax - xMin);
  const ySpan = yMax - yMin;
  const xToPx = x => P + ((x - xMin) / xSpan) * (W - 2 * P);
  const yToPx = y => H - P - ((y - yMin) / ySpan) * (H - 2 * P);

  // baseline (zero line)
  const baseY = opts.baseline != null ? yToPx(opts.baseline) : null;

  // path
  let d = "";
  points.forEach((p, i) => {
    d += (i === 0 ? "M" : "L") + xToPx(p.x) + "," + yToPx(p.y) + " ";
  });

  let fill = "";
  if (opts.fill && baseY != null) {
    const start = points[0], end = points[points.length - 1];
    fill = `<path d="M${xToPx(start.x)},${baseY} ${d.replace(/^M/, "L")} L${xToPx(end.x)},${baseY} Z"
                  fill="${opts.color}" opacity="0.12"/>`;
  }
  // determine line color (single segment for now; if user is overall in red, use neg color)
  const last = points[points.length - 1];
  let lineColor = opts.color;
  if (opts.colorNeg && opts.baseline != null && last.y < opts.baseline) {
    lineColor = opts.colorNeg;
  }

  // axis labels
  const yLabels = `
    <text x="4" y="${P + 4}"      font-size="9" fill="#888">${Math.round(yMax)}</text>
    <text x="4" y="${H - P + 3}"  font-size="9" fill="#888">${Math.round(yMin)}</text>
  `;
  const xLabels = `
    <text x="${P}" y="${H - 4}"     font-size="9" fill="#888">${t("stats.hand", { number: xMin })}</text>
    <text x="${W - P - 22}" y="${H - 4}" font-size="9" fill="#888">${t("stats.hand", { number: xMax })}</text>
  `;
  const baseline = baseY != null
    ? `<line x1="${P}" y1="${baseY}" x2="${W - P}" y2="${baseY}" stroke="#444" stroke-dasharray="2 3"/>`
    : "";

  return `
    <svg class="chart-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      ${baseline}
      ${fill}
      <path d="${d}" fill="none" stroke="${lineColor}" stroke-width="1.8" stroke-linejoin="round"/>
      ${yLabels}
      ${xLabels}
    </svg>
  `;
}

function renderMultiLine(series, opts = {}) {
  const W = 400, H = 140, P = 22;
  const allX = series.flatMap(s => s.points.map(p => p.x));
  if (allX.length === 0) return "";
  const xMin = Math.min(...allX), xMax = Math.max(...allX);
  const yMin = opts.yMin ?? 0;
  const yMax = opts.yMax ?? 100;
  const xSpan = Math.max(1, xMax - xMin);
  const xToPx = x => P + ((x - xMin) / xSpan) * (W - 2 * P);
  const yToPx = y => H - P - ((y - yMin) / (yMax - yMin)) * (H - 2 * P);

  const paths = series.map(s => {
    let d = "";
    let started = false;
    s.points.forEach(p => {
      if (p.y == null) { started = false; return; }
      d += (started ? "L" : "M") + xToPx(p.x) + "," + yToPx(p.y) + " ";
      started = true;
    });
    if (!d) return "";
    return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="1.6" stroke-linejoin="round"/>`;
  }).join("");

  return `
    <svg class="chart-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none">
      <line x1="${P}" y1="${yToPx(50)}" x2="${W - P}" y2="${yToPx(50)}" stroke="#333" stroke-dasharray="2 3"/>
      ${paths}
      <text x="4" y="${P + 4}"      font-size="9" fill="#888">${yMax}%</text>
      <text x="4" y="${H - P + 3}"  font-size="9" fill="#888">${yMin}%</text>
      <text x="${P}" y="${H - 4}"   font-size="9" fill="#888">${t("stats.hand", { number: xMin })}</text>
      <text x="${W - P - 22}" y="${H - 4}" font-size="9" fill="#888">${t("stats.hand", { number: xMax })}</text>
    </svg>
  `;
}

function playerStatsCard(p) {
  const card = document.createElement("div");
  card.className = "player-stats-card";
  if (p.personality === "human") card.classList.add("you");

  const persLabel = { human: t("table.you"), gto: "GTO", nit: "Nit" }[p.personality] || p.personality;

  // delta
  let deltaClass = "delta-zero";
  let deltaSign = "";
  if (p.chips_won > 0) { deltaClass = "delta-pos"; deltaSign = "+"; }
  if (p.chips_won < 0) { deltaClass = "delta-neg"; }

  const bb100 = p.bb_per_100 == null ? "—" : `${p.bb_per_100 > 0 ? "+" : ""}${p.bb_per_100}`;

  card.innerHTML = `
    <div class="psc-header">
      <div class="psc-name">${p.name}<span class="psc-pers">${persLabel}</span></div>
      <div class="psc-summary">
        ${t("history.hands", { count: p.hands })} ·
        <span class="${deltaClass}">${deltaSign}${bb(p.chips_won)}</span> ·
        <span class="${deltaClass}">${bb100} BB/100</span>
      </div>
    </div>
    <div class="stats-grid">
      ${statCell("VPIP", p.vpip, p.raw.vpip_num, p.hands, healthyVPIP)}
      ${statCell("PFR",  p.pfr,  p.raw.pfr_num,  p.hands, healthyPFR)}
      ${statCell("3Bet", p.three_bet, p.raw.three_bet_num, p.raw.three_bet_opp, healthy3B)}
      ${statCell("F3B",  p.fold_to_three_bet, p.raw.folded_to_three_bet, p.raw.faced_three_bet, healthyF3B)}
      ${statCell("C-bet", p.cbet_flop, p.raw.cbet_flop_num, p.raw.cbet_flop_opp, healthyCBet)}
      ${statCell("WTSD", p.wtsd, p.raw.went_to_showdown, p.raw.saw_flop, healthyWTSD)}
    </div>
  `;
  return card;
}

function statCell(label, pct, num, den, healthFn) {
  let cls = "stat-cell";
  let valTxt = "—";
  if (pct == null) {
    cls += " dim";
  } else {
    valTxt = `${pct}%`;
    const verdict = healthFn(pct, den);
    if (verdict) cls += ` ${verdict}`;
  }
  return `
    <div class="${cls}">
      <div class="stat-label">${label}</div>
      <div class="stat-value">${valTxt}</div>
      <div class="stat-frac">${num}/${den}</div>
    </div>
  `;
}

// Rough HUD heuristics. These are guidance bands, not table-size-specific solver targets.
function healthyVPIP(p, n) { if (n < 5) return ""; if (p < 25) return "low"; if (p > 55) return "high"; return "healthy"; }
function healthyPFR(p, n)  { if (n < 5) return ""; if (p < 18) return "low"; if (p > 45) return "high"; return "healthy"; }
function healthy3B(p, n)   { if (n < 5) return ""; if (p < 4)  return "low"; if (p > 14) return "high"; return "healthy"; }
function healthyF3B(p, n)  { if (n < 3) return ""; if (p < 35) return "low"; if (p > 75) return "high"; return "healthy"; }
function healthyCBet(p, n) { if (n < 3) return ""; if (p < 40) return "low"; if (p > 85) return "high"; return "healthy"; }
function healthyWTSD(p, n) { if (n < 5) return ""; if (p < 20) return "low"; if (p > 38) return "high"; return "healthy"; }

// ===== product dashboard =====
function showView(name) {
  const target = name === "report" ? "report-view" : `${name}-view`;
  $$(".product-view").forEach(view => view.classList.toggle("hidden", view.id !== target));
  $$(".nav-link").forEach(link => link.classList.toggle("active", link.dataset.view === name));
  document.body.classList.toggle("game-open", name === "game");
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (name === "report") renderLeakReport();
  track("view_opened", { view: name });
}

function showRuntimeNotice(notice) {
  if (!notice) return;
  const message = notice.incomplete_hand_discarded === true
    ? t("notice.evicted")
    : t("notice.restarted");
  showToast(message);
}

async function loadTable() {
  state = await api("/api/state");
  render();
  showRuntimeNotice(state.runtime_notice);
  driveAI();
}

async function loadDashboard() {
  dashboardData = await api("/v1/dashboard");
  renderProductDashboard();
}

function renderProductDashboard() {
  if (!dashboardData) return;
  const { profile, plan, entitlement } = dashboardData;
  const sample = profile.sample_size || 0;
  $("#baseline-count").textContent = sample;
  $("#baseline-dial").style.setProperty("--progress", Math.min(1, sample / profile.baseline_target));
  $("#decisions-logged").textContent = sample;
  $("#reviews-left").textContent = entitlement.deep_reviews_remaining;
  $("#today-label").textContent = new Date().toLocaleDateString(localeForIntl(), { month: "short", day: "numeric" }).toUpperCase();

  const primary = profile.leak_scores.find(leak => leak.error_count > 0);
  $("#primary-leak-empty").classList.toggle("hidden", Boolean(primary));
  $("#primary-leak").classList.toggle("hidden", !primary);
  if (primary) {
    $("#primary-leak-name").textContent = t(`leaks.${primary.leak_id}.name`) || primary.name;
    $("#primary-leak-severity").textContent = String(primary.severity).padStart(2, "0");
    $("#primary-leak-confidence").textContent = primary.confidence >= .75 ? t("dashboard.high") : primary.confidence >= .4 ? t("dashboard.buildingSignal") : t("dashboard.early");
    $("#primary-leak-evidence").textContent = t("dashboard.evidence", { errors: primary.error_count, count: primary.opportunity_count });
    $("#primary-leak-meter").style.width = `${Math.max(4, primary.severity)}%`;
  }
  $(".cta-copy", $("#btn-baseline")).textContent = t(profile.baseline_complete ? "dashboard.openTraining" : "dashboard.startBaseline");

  $("#plan-empty").classList.toggle("hidden", Boolean(plan));
  $("#plan-active").classList.toggle("hidden", !plan);
  if (plan?.drills?.length) {
    const drill = plan.drills[0];
    $("#plan-day").textContent = `D${drill.day}`;
    const target = t(`leaks.${drill.template_id}.short`) || drill.template_id.replaceAll("_", " ").toUpperCase();
    $("#plan-target").textContent = t("dashboard.target", { target });
    $("#plan-title").textContent = t(`leaks.${drill.template_id}.title`) || drill.title;
    $("#plan-focus").textContent = t(`leaks.${drill.template_id}.focus`) || drill.feedback_focus;
    $("#plan-duration").textContent = t("dashboard.minutes", { count: drill.estimated_minutes });
  }
  renderLeakReport();
}

function renderLeakReport() {
  const root = $("#leak-report");
  if (!root || !dashboardData) return;
  root.innerHTML = "";
  dashboardData.profile.leak_scores.forEach((leak, index) => {
    const row = document.createElement("article");
    row.className = "leak-row";
    const name = t(`leaks.${leak.leak_id}.name`) || leak.name;
    const evidence = t("report.evidence", { errors: leak.error_count, count: leak.opportunity_count, confidence: Math.round(leak.confidence * 100) });
    row.innerHTML = `<span class="leak-number">${String(index + 1).padStart(2, "0")}</span><div><h3>${name}</h3><p>${evidence}</p></div><div class="leak-score">${String(leak.severity).padStart(2, "0")}<small>/100</small></div>`;
    root.appendChild(row);
  });
}

async function generateTrainingPlan() {
  const button = $("#btn-generate-plan");
  button.disabled = true;
  button.textContent = t("dashboard.building");
  try {
    const plan = await api("/v1/director/plans", {
      method: "POST",
      body: { player_profile: dashboardData?.profile || null, advanced: false, locale: currentLocale() },
      dedupeKey: "build-plan",
    });
    dashboardData.plan = plan;
    renderProductDashboard();
    track("training_plan_generated", { source: plan.source });
  } catch (error) {
    if (error instanceof SafeApiError && error.status === 429) {
      paywallDialog.open(button);
      showToast(t("errors.quota"), { tone: "error", returnFocus: button });
    }
    else showApiError(error, { returnFocus: button });
  } finally {
    button.disabled = false;
    button.textContent = t("dashboard.buildPlan");
  }
}

async function startBaseline() {
  _nPlayers = 8;
  if (!await newGame(DEFAULT_8)) return;
  activeDrill = null;
  localStorage.removeItem("poker_active_drill");
  render();
  showView("game");
  $("#game-view").focus();
  track("baseline_started", { target_hands: 30 });
}

async function startTodayDrill() {
  const drill = dashboardData?.plan?.drills?.[0];
  if (!drill) return;
  _nPlayers = 8;
  if (!await newGame(DEFAULT_8)) return;
  activeDrill = drill;
  localStorage.setItem("poker_active_drill", JSON.stringify(drill));
  render();
  showView("game");
  $("#game-view").focus();
  track("personalised_drill_started", { template_id: drill.template_id, day: drill.day });
}

function track(name, properties = {}) {
  api("/v1/events/batch", {
    method: "POST",
    body: { events: [{ name, properties, occurred_at: new Date().toISOString() }] },
  }).catch(() => {});
}

// ===== api =====
async function api(path, opts = {}) {
  const method = opts.method || "GET";
  const flightKey = opts.dedupeKey || null;
  if (flightKey && requestFlights.has(flightKey)) return requestFlights.get(flightKey);
  const request = (async () => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), opts.timeoutMs || 30000);
    let response;
    try {
      response = await fetch(path, {
        method,
        headers: { "Content-Type": "application/json", "X-Installation-Id": INSTALLATION_ID },
        body: opts.body ? JSON.stringify(opts.body) : undefined,
        signal: controller.signal,
      });
    } catch (error) {
      const failure = classifyApiFailure({
        path,
        network: true,
        offline: navigator.onLine === false,
        timeout: controller.signal.aborted,
      });
      throw new SafeApiError(failure);
    } finally {
      clearTimeout(timer);
    }
    if (!response.ok) {
      // Drain but deliberately discard the backend body. UI text comes only
      // from the fixed status/path mapping above, never response detail.
      await response.text().catch(() => "");
      throw new SafeApiError(classifyApiFailure({
        status: response.status,
        path,
        code: response.headers.get("X-Poker-Error-Code"),
      }), response.status);
    }
    try {
      return await response.json();
    } catch (error) {
      throw new SafeApiError(classifyApiFailure({ status: 500, path }), 500);
    }
  })();
  if (flightKey) requestFlights.set(flightKey, request);
  try {
    return await request;
  } finally {
    if (flightKey && requestFlights.get(flightKey) === request) requestFlights.delete(flightKey);
  }
}

async function refresh() {
  await loadDashboard();
}

async function newGame(opponents) {
  if (newGameBusy) return false;
  newGameBusy = true;
  const returnFocus = document.activeElement;
  const requestedPlayerCount = _nPlayers;
  const defaults = requestedPlayerCount === 8 ? DEFAULT_8 : (requestedPlayerCount === 6 ? DEFAULT_6 : DEFAULT_4);
  const perform = async abandonCurrentHand => {
    const body = buildNewGameBody({
      opponents: opponents || defaults,
      playerCount: requestedPlayerCount,
      abandonCurrentHand,
    });
    const nextState = await api("/api/new-game", {
      method: "POST",
      body,
      dedupeKey: "new-game",
    });
    hideReviewPanel();
    state = nextState;
    render();
    driveAI();
  };
  try {
    if (shouldConfirmAbandon(state)) return await abandonDialog.open(() => perform(true));
    try {
      await perform(false);
      return true;
    } catch (error) {
      // A dashboard reload intentionally does not fetch /api/state. If the
      // server reports an unfinished table, fetch it only after that 409 and
      // present the same explicit confirmation instead of guessing up front.
      if (!(error instanceof SafeApiError) || !shouldRecoverIncompleteHand({
        status: error.status,
        publicCode: error.publicCode,
        hasState: Boolean(state),
      })) throw error;
      state = await api("/api/state", { dedupeKey: "recover-table-after-conflict" });
      render();
      if (!shouldConfirmAbandon(state)) throw error;
      return await abandonDialog.open(() => perform(true));
    }
  } catch (error) {
    showApiError(error, { returnFocus });
    return false;
  } finally {
    newGameBusy = false;
  }
}

// ===== opponent picker =====
let _personalityCatalog = null;
let _pickedSeats = [null, null, null, null, null, null, null]; // 0-6 for seats 1-7

function personalityText(personality, field) {
  const key = String(personality.key || "");
  const archetype = key.includes("station") ? "station"
    : key.includes("lag") ? "lag"
      : key.includes("gto") ? "gto" : "nit";
  const rules = key.includes("rules");
  if (field === "label") {
    return `${t(`personality.${archetype}.label`)} · ${t(rules ? "personality.engineRules" : "personality.engineLlm")}`;
  }
  return t(`personality.${archetype}.${rules ? "descRules" : "descLlm"}`) || personality.desc;
}

async function openNewGamePicker() {
  const modal = $("#newgame-modal");
  modal.classList.remove("hidden");
  // toggle button state
  $("#btn-mode-4").classList.toggle("active", _nPlayers === 4);
  $("#btn-mode-6").classList.toggle("active", _nPlayers === 6);
  $("#btn-mode-8").classList.toggle("active", _nPlayers === 8);
  if (!_personalityCatalog) {
    try {
      _personalityCatalog = await api("/api/personalities");
    } catch (e) {
      showApiError(e);
      modal.classList.add("hidden");
      return;
    }
  }
  // default to current selection or built-in defaults
  const defaults = _nPlayers === 8 ? DEFAULT_8 : (_nPlayers === 6 ? DEFAULT_6 : DEFAULT_4);
  const cur = _personalityCatalog.current || defaults;
  for (let i = 0; i < 7; i++) _pickedSeats[i] = cur[i] || cur[0];
  renderPicker();
}

function renderPicker() {
  const nOpps = _nPlayers === 8 ? 7 : (_nPlayers === 6 ? 5 : 3);
  // toggle grid column layout
  const grid = document.querySelector(".picker-grid");
  if (grid) { grid.classList.remove("mode-4", "mode-6", "mode-8"); grid.classList.add("mode-" + _nPlayers); }
  // show/hide extra picker columns
  for (let i = 4; i <= 7; i++) {
    const col = document.getElementById("picker-col-" + i);
    if (col) col.style.display = (i <= nOpps) ? "" : "none";
  }
  for (let i = 1; i <= 7; i++) {
    const slot = document.getElementById("picker-seat" + i);
    if (!slot) continue;
    slot.innerHTML = "";
    if (i > nOpps) continue;
    _personalityCatalog.personalities.forEach(p => {
      const div = document.createElement("div");
      div.className = "picker-option";
      if (_pickedSeats[i - 1] === p.key) div.classList.add("selected");
      div.innerHTML = `<div class="po-name">${p.name} <span class="po-tag">${personalityText(p, "label")}</span></div><div class="po-desc">${personalityText(p, "desc")}</div>`;
      div.addEventListener("click", () => {
        _pickedSeats[i - 1] = p.key;
        renderPicker();
      });
      slot.appendChild(div);
    });
  }
  // update hint text
  const hint = document.querySelector(".newgame-hint");
  if (hint) {
    const copy = $("[data-i18n='newgame.hint']", hint);
    if (copy) copy.textContent = _nPlayers === 8 ? t("newgame.hint") : "";
  }
}

async function nextHand() {
  if (tableMutationBusy) return;
  tableMutationBusy = true;
  $("#btn-next-hand").disabled = true;
  hideReviewPanel();
  try {
    state = await api("/api/new-hand", { method: "POST", dedupeKey: "new-hand" });
    render();
    driveAI();
  } catch (error) {
    showApiError(error);
  } finally {
    tableMutationBusy = false;
    render();
  }
}

async function humanAction(action, amount = 0, triggerButton = document.activeElement) {
  if (tableMutationBusy) return;
  tableMutationBusy = true;
  const returnFocus = triggerButton;
  $$("#action-bar button").forEach(button => { button.disabled = true; });
  try {
    state = await api("/api/action", {
      method: "POST",
      body: { action, amount },
      dedupeKey: "table-action",
    });
    render();
    driveAI();
  } catch (error) {
    showApiError(error, { returnFocus });
  } finally {
    tableMutationBusy = false;
    $$("#action-bar .raise-controls button").forEach(button => { button.disabled = false; });
    render();
  }
}

async function driveAI() {
  if (aiLoopBusy) return;
  if (!state || state.ai_to_act === null || state.ai_to_act === undefined) return;
  aiLoopBusy = true;
  try {
    while (state && state.ai_to_act !== null && state.ai_to_act !== undefined) {
      const seat = state.ai_to_act;
      const player = state.players.find(p => p.seat === seat);
      $("#thinking-name").textContent = t("table.aiActing", { name: player.name.toUpperCase() });
      $("#thinking").classList.remove("hidden");
      $("#ai-retry").classList.add("hidden");
      try {
        state = await api("/api/ai-act", { method: "POST", dedupeKey: "ai-act" });
      } catch (e) {
        $("#thinking").classList.add("hidden");
        $("#ai-retry").classList.remove("hidden");
        showApiError(e);
        break;
      }
      $("#thinking").classList.add("hidden");
      $("#ai-retry").classList.add("hidden");
      // bubble showing the action
      if (state.last_ai) {
        showBubble(state.last_ai.seat, state.last_ai);
      }
      render();
      // small delay so the player can read the bubble
      await new Promise(r => setTimeout(r, 600));
    }
  } finally {
    aiLoopBusy = false;
  }
}

function showBubble(seat, ai) {
  const seatEl = $(`#seat-${seat}`);
  if (!seatEl) return;
  const bubble = $(".action-bubble", seatEl);
  let txt = actionLabel(ai.action);
  if (["bet", "raise", "call"].includes(ai.action)) {
    txt += ` ${bb(ai.amount)}`;
  }
  bubble.textContent = txt;
  bubble.classList.add("show");
  setTimeout(() => bubble.classList.remove("show"), 2200);
}

// ===== raise controls =====
function openRaiseControls() {
  const raiseBtn = $("[data-action='raise']");
  const min = parseInt(raiseBtn.dataset.minTo);
  const max = parseInt(raiseBtn.dataset.maxTo);
  const slider = $("#raise-slider");
  const input = $("#raise-input");
  slider.min = min; slider.max = max; slider.value = min;
  input.min = min; input.max = max; input.value = min;
  $(".raise-controls").classList.remove("hidden");
}
function closeRaiseControls() {
  $(".raise-controls").classList.add("hidden");
}

// ===== events =====
$$("#action-bar .action-buttons button").forEach(btn => {
  btn.addEventListener("click", async () => {
    const action = btn.dataset.action;
    if (action === "raise") {
      openRaiseControls();
      return;
    }
    if (action === "call") {
      const legal = state.your_legal_actions;
      const callAct = legal.actions.find(a => a.type === "call");
      await humanAction("call", callAct.amount, btn);
    } else if (action === "fold") {
      await humanAction("fold", 0, btn);
    } else if (action === "check") {
      await humanAction("check", 0, btn);
    }
  });
});

$("#raise-slider").addEventListener("input", e => $("#raise-input").value = e.target.value);
$("#raise-input").addEventListener("input", e => {
  let v = parseInt(e.target.value || "0");
  const slider = $("#raise-slider");
  if (v < +slider.min) v = +slider.min;
  if (v > +slider.max) v = +slider.max;
  slider.value = v;
});

$$("#action-bar .quick-sizes button").forEach(btn => {
  btn.addEventListener("click", () => {
    const frac = btn.dataset.frac;
    const slider = $("#raise-slider");
    const max = +slider.max;
    const me = state.players.find(p => p.is_human);
    const toCall = state.current_bet - me.invested_this_street;
    const potIfCalled = state.pot + toCall;
    let target;
    if (frac === "all") {
      target = max;
    } else {
      // raise size in pot units → total to_amount = current_bet + size
      const size = Math.round(potIfCalled * parseFloat(frac)) + toCall;
      target = me.invested_this_street + size;
    }
    target = Math.max(+slider.min, Math.min(max, target));
    slider.value = target;
    $("#raise-input").value = target;
  });
});

$("#confirm-raise").addEventListener("click", async () => {
  const amt = parseInt($("#raise-input").value);
  closeRaiseControls();
  // raise vs bet — server accepts either as the same logic
  const raiseBtn = $("[data-action='raise']");
  const action = raiseBtn.dataset.actionType || "raise";
  await humanAction(action, amt, raiseBtn);
});
$("#cancel-raise").addEventListener("click", closeRaiseControls);

$("#btn-new-game").addEventListener("click", openNewGamePicker);
$("#btn-cancel-newgame").addEventListener("click", () => $("#newgame-modal").classList.add("hidden"));
// player mode toggle
$("#btn-mode-4").addEventListener("click", () => { _nPlayers = 4; renderPicker(); });
$("#btn-mode-6").addEventListener("click", () => { _nPlayers = 6; renderPicker(); });
$("#btn-mode-8").addEventListener("click", () => { _nPlayers = 8; renderPicker(); });
$("#btn-confirm-newgame").addEventListener("click", async () => {
  const nOpps = _nPlayers === 8 ? 7 : (_nPlayers === 6 ? 5 : 3);
  const started = await newGame(_pickedSeats.slice(0, nOpps));
  if (started) {
    $("#newgame-modal").classList.add("hidden");
    $("#game-view").focus();
  }
});
$("#btn-next-hand").addEventListener("click", nextHand);
$("#btn-retry-ai").addEventListener("click", () => {
  $("#ai-retry").classList.add("hidden");
  driveAI();
});
$("#btn-rebuy").addEventListener("click", async () => {
  const button = $("#btn-rebuy");
  if (button.disabled) return;
  button.disabled = true;
  try {
    state = await api("/api/rebuy", { method: "POST", dedupeKey: "rebuy" });
    render();
    driveAI();
  } catch (e) {
    showApiError(e);
  } finally {
    button.disabled = false;
  }
});
$("#btn-stats").addEventListener("click", openStats);
$("#btn-close-stats").addEventListener("click", () => $("#stats-modal").classList.add("hidden"));
$("#btn-history").addEventListener("click", openHistory);
$("#btn-close-history").addEventListener("click", () => $("#history-modal").classList.add("hidden"));
$("#btn-clear-empty").addEventListener("click", async () => {
  if (!confirm(t("history.clearConfirm"))) return;
  try {
    await api("/api/sessions/clear-empty", { method: "POST", dedupeKey: "clear-empty" });
    await renderHistory();
  } catch (e) {
    showApiError(e);
  }
});
$("#session-select").addEventListener("change", () => {
  loadStatsForSelected().catch(showApiError);
});

// review panel: 整个 header 都可点折叠
$("#review-header").addEventListener("click", e => {
  // 别让 toggle 按钮的点击冒泡过来又翻一次
  if (e.target.closest(".review-toggle")) return;
  toggleReviewPanel();
});
$("#review-toggle").addEventListener("click", toggleReviewPanel);

$("#btn-coach").addEventListener("click", async () => {
  const btn = $("#btn-coach");
  const note = $("#coach-note");
  btn.disabled = true;
  btn.textContent = t("review.reviewing");
  note.classList.remove("hidden");
  note.textContent = t("review.checking");
  try {
    const heroActions = (state.history || []).filter(action => action.seat === 0 && !action.action.startsWith("post-"));
    const lastAction = heroActions.at(-1);
    const targetLeak = dashboardData?.profile?.leak_scores?.find(leak => leak.error_count > 0)?.leak_id || activeDrill?.template_id || null;
    const r = await api("/v1/reviews", {
      method: "POST",
      dedupeKey: "deep-review",
      body: {
        hand: state,
        engine_facts: {
          street: lastAction?.street || "hand",
          hero_action: lastAction?.action || "no voluntary action",
          pot_bb: state.pot / (state.big_blind || 20),
          completed: state.street === "hand_over",
        },
        target_leak: targetLeak,
        deep: true,
        locale: currentLocale(),
      },
    });
    note.textContent = `${r.key_decision}\n\n${r.verdict.toUpperCase()} — ${r.explanation}\n\n${t("review.nextRep")}\n${r.recommendation}`;
    btn.textContent = t(r.cached ? "review.cached" : "review.complete");
    if (dashboardData) dashboardData.entitlement = r.entitlement;
    renderProductDashboard();
    track("deep_review_completed", { cached: r.cached, helpful_prompt_shown: true });
  } catch (e) {
    note.textContent = e instanceof SafeApiError && e.status === 429
      ? t("errors.quota")
      : (e instanceof SafeApiError ? e.publicMessage : t("errors.review"));
    showApiError(e);
    btn.disabled = false;
    btn.textContent = t("review.deep");
  }
});

// product navigation and validation funnel
$$('[data-view]').forEach(button => button.addEventListener("click", () => {
  const view = button.dataset.view;
  showView(view);
  if (view === "game" && !state) {
    loadTable().catch(showApiError);
  }
}));
$("#nav-home").addEventListener("click", () => showView("dashboard"));
$("#nav-reports").addEventListener("click", () => showView("report"));
$("#btn-view-report").addEventListener("click", () => showView("report"));
$("#btn-baseline").addEventListener("click", () => startBaseline().catch(showApiError));
$("#btn-generate-plan").addEventListener("click", generateTrainingPlan);
$("#btn-start-drill").addEventListener("click", () => startTodayDrill().catch(showApiError));
$("#btn-upgrade").addEventListener("click", () => {
  paywallDialog.open($("#btn-upgrade"));
  track("paywall_viewed", { placement: "header" });
});
$("#btn-paywall-intent").addEventListener("click", () => {
  track("pricing_intent_submitted", { plan: "annual", price_usd: 69.99 });
  $("#btn-paywall-intent").textContent = t("paywall.joined");
  $("#btn-paywall-intent").disabled = true;
});
$("#btn-close-toast").addEventListener("click", () => hideToast({ restoreFocus: true }));

document.addEventListener("poker:localechange", () => {
  if (state) render({ skipEffects: true });
  if (dashboardData) renderProductDashboard();
  if (lastStatsData) renderStats(lastStatsData);
  if (lastSessionsData) {
    const selected = $("#session-select").value;
    renderSessionSelect(lastSessionsData);
    if (selected) $("#session-select").value = selected;
  }
  if (lastHistoryData) renderHistoryData(lastHistoryData);
  if (_personalityCatalog && !$("#newgame-modal").classList.contains("hidden")) renderPicker();
});

// keyboard shortcuts
document.addEventListener("keydown", e => {
  if (e.target.tagName === "INPUT") return;
  if (state?.street === "hand_over") return;
  if (e.key === "f") $("[data-action='fold']").click();
  if (e.key === "c") {
    const checkBtn = $("[data-action='check']");
    if (!checkBtn.classList.contains("hidden") && !checkBtn.disabled) checkBtn.click();
    else $("[data-action='call']").click();
  }
  if (e.key === "r") $("[data-action='raise']").click();
});

// boot — set initial table mode
document.querySelector(".table")?.classList.add("max-4");
if ("serviceWorker" in navigator && location.protocol !== "file:") {
  window.addEventListener("load", async () => {
    const upgradingExistingShell = Boolean(navigator.serviceWorker.controller);
    let reloadingForUpgrade = false;
    navigator.serviceWorker.addEventListener("controllerchange", () => {
      if (!upgradingExistingShell || reloadingForUpgrade) return;
      reloadingForUpgrade = true;
      location.reload();
    });
    try {
      const registration = await navigator.serviceWorker.register("/service-worker.js", {
        updateViaCache: "none",
      });
      await registration.update();
    } catch (error) {
      if (navigator.onLine === false) showToast(t("errors.offlineTable"), { tone: "error" });
    }
  });
}
window.addEventListener("offline", () => showToast(t("errors.offlineTable"), { tone: "error", duration: 0 }));
window.addEventListener("online", () => showToast(t("notice.online"), { tone: "success", duration: 3500 }));
track("app_opened", { source: new URLSearchParams(location.search).get("source") || "web" });
refresh().catch(showApiError);
