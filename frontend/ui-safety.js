(function exposeUiSafety(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.PokerUiSafety = api;
})(typeof globalThis !== "undefined" ? globalThis : self, function createUiSafety() {
  "use strict";

  const MESSAGES = Object.freeze({
    conflict: "That action conflicts with another table update. Wait for it to finish, then retry.",
    unfinished: "This hand is still in progress. Confirm before starting a new session.",
    capacity: "Training tables are busy. Your current table is unchanged; try again shortly.",
    ai: "Bot action is temporarily unavailable. Your current table is unchanged; retry when ready.",
    review: "Review is temporarily unavailable. Try again shortly.",
    service: "The training service is temporarily unavailable. Try again shortly.",
    offlineTable: "You are offline. Your current table remains on screen; reconnect to continue.",
    offlineCloud: "You are offline. Cloud coaching will be available when your connection returns.",
    network: "The connection was interrupted. Your current view is unchanged; try again.",
    timeout: "The request took too long. Your current view is unchanged; try again.",
    badRequest: "That request could not be completed. Check the current table and try again.",
    notFound: "That training item is no longer available. Refresh and try again.",
    quota: "This review limit has been reached. Template feedback remains available.",
    unknown: "Something went wrong. Your current view is unchanged; try again.",
  });

  const ERROR_CODES = Object.freeze({
    incompleteHandConflict: "INCOMPLETE_HAND_CONFLICT",
  });
  const PUBLIC_ERROR_CODES = new Set(Object.values(ERROR_CODES));

  function allowPublicErrorCode(value) {
    return PUBLIC_ERROR_CODES.has(value) ? value : null;
  }

  function classifyApiFailure({ status = 0, path = "", code = null, network = false, offline = false, timeout = false } = {}) {
    const cloud = path.startsWith("/v1/");
    const publicCode = allowPublicErrorCode(code);
    if (timeout) return { kind: "timeout", message: MESSAGES.timeout, retryable: true };
    if (network || status === 0) {
      const message = offline ? (cloud ? MESSAGES.offlineCloud : MESSAGES.offlineTable) : MESSAGES.network;
      return { kind: offline ? "offline" : "network", message, retryable: true };
    }
    if (status === 409) {
      const incompleteHand = path === "/api/new-game"
        && publicCode === ERROR_CODES.incompleteHandConflict;
      return {
        kind: "conflict",
        message: incompleteHand ? MESSAGES.unfinished : MESSAGES.conflict,
        retryable: true,
        publicCode,
      };
    }
    if (status === 503) return { kind: "capacity", message: MESSAGES.capacity, retryable: true };
    if (status === 500) {
      const isAi = path === "/api/ai-act";
      const isReview = path === "/api/coach" || path.startsWith("/v1/reviews");
      return {
        kind: isAi ? "ai" : (isReview ? "review" : "service"),
        message: isAi ? MESSAGES.ai : (isReview ? MESSAGES.review : MESSAGES.service),
        retryable: true,
      };
    }
    if (status === 429) return { kind: "quota", message: MESSAGES.quota, retryable: false };
    if (status === 404) return { kind: "not_found", message: MESSAGES.notFound, retryable: true };
    if (status === 400) return { kind: "bad_request", message: MESSAGES.badRequest, retryable: true };
    return { kind: "unknown", message: MESSAGES.unknown, retryable: true };
  }

  function shouldConfirmAbandon(tableState) {
    return Boolean(tableState && !["hand_over", "showdown"].includes(tableState.street));
  }

  function buildNewGameBody({ opponents, playerCount, abandonCurrentHand = false }) {
    return {
      opponents,
      player_count: playerCount,
      train_mode: playerCount === 6,
      abandon_current_hand: Boolean(abandonCurrentHand),
    };
  }

  function shouldRecoverIncompleteHand({ status = 0, publicCode = null, hasState = false } = {}) {
    return status === 409
      && allowPublicErrorCode(publicCode) === ERROR_CODES.incompleteHandConflict
      && !hasState;
  }

  function selectToastReturnTarget({ dialogTarget, returnFocus, gameTarget, fallbackTarget }, isUsable) {
    return [dialogTarget, returnFocus, gameTarget, fallbackTarget].find(target => target && isUsable(target)) || null;
  }

  function shouldFollowLog({ scrollTop = 0, scrollHeight = 0, clientHeight = 0, threshold = 32 } = {}) {
    const top = Math.max(0, Number(scrollTop) || 0);
    const height = Math.max(0, Number(scrollHeight) || 0);
    const viewport = Math.max(0, Number(clientHeight) || 0);
    const limit = Math.max(0, Number(threshold) || 0);
    return height <= viewport || height - viewport - top <= limit;
  }

  return Object.freeze({
    MESSAGES,
    ERROR_CODES,
    allowPublicErrorCode,
    classifyApiFailure,
    shouldConfirmAbandon,
    buildNewGameBody,
    shouldRecoverIncompleteHand,
    selectToastReturnTarget,
    shouldFollowLog,
  });
});
