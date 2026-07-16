(function exposePokerI18n(root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.PokerI18n = api;
})(typeof globalThis !== "undefined" ? globalThis : self, function createPokerI18n() {
  "use strict";

  const STORAGE_KEY = "poker_locale";
  const SUPPORTED = Object.freeze(["en", "zh-CN"]);

  const EN = {
    "meta.title": "Poker Trainer AI · Your private training lab",
    "meta.description": "A private AI poker training lab that finds leaks, assigns drills, and verifies improvement.",
    "language.label": "Language",
    "toast.dismiss": "Dismiss message",
    "nav.homeAria": "Open training dashboard",
    "nav.primaryAria": "Primary navigation",
    "nav.dashboard": "Dashboard",
    "nav.train": "Train",
    "nav.reports": "Reports",
    "nav.history": "History",
    "nav.historyAria": "Hand history",
    "nav.stats": "Stats",
    "nav.statsAria": "Session statistics",
    "dashboard.log": "PERSONAL TRAINING LOG /",
    "dashboard.today": "TODAY",
    "dashboard.heroHtml": "Find the leak.<br><em>Train the decision.</em>",
    "dashboard.intro": "A private 8-max live cash lab that watches your patterns—not your results—and builds the next drill around what costs you most.",
    "dashboard.handsSuffix": "/ 30 hands",
    "dashboard.baseline": "BASELINE",
    "dashboard.nextSignal": "NEXT SIGNAL",
    "dashboard.notEnough": "Not enough decisions yet.",
    "dashboard.buildBaseline": "Build your baseline",
    "dashboard.baselineHelp": "Play 30 hands so the coach can separate costly patterns from one-off mistakes.",
    "dashboard.startBaseline": "START 8-MAX BASELINE",
    "dashboard.openTraining": "OPEN QUICK TRAINING",
    "dashboard.todayWork": "TODAY'S WORK",
    "dashboard.noPlan": "No plan assigned",
    "dashboard.planHelp": "Generate a seven-day plan from the decisions already on file.",
    "dashboard.buildPlan": "BUILD MY PLAN",
    "dashboard.building": "BUILDING…",
    "dashboard.target": "TARGET / {target}",
    "dashboard.minutes": "{count} MIN",
    "dashboard.startDrill": "START TODAY'S DRILL",
    "dashboard.proof": "PROOF OF WORK",
    "dashboard.decisions": "DECISIONS LOGGED",
    "dashboard.leaks": "LEAKS TRACKED",
    "dashboard.reviews": "DEEP REVIEWS LEFT",
    "dashboard.openReport": "OPEN WEEKLY REPORT →",
    "dashboard.loop": "THE LOOP",
    "dashboard.observe": "Observe",
    "dashboard.diagnose": "Diagnose",
    "dashboard.drill": "Drill",
    "dashboard.retest": "Retest",
    "dashboard.safety": "Training decisions only. No real money. No live-game assistance.",
    "dashboard.early": "EARLY SIGNAL",
    "dashboard.buildingSignal": "BUILDING SIGNAL",
    "dashboard.high": "HIGH CONFIDENCE",
    "dashboard.evidence": "{errors} flagged across {count} observed decisions",
    "dashboard.evidenceEmpty": "0 errors across 0 decisions",
    "dashboard.targetDefault": "TARGET / PREFLOP",
    "dashboard.durationDefault": "6 MIN",
    "report.eyebrow": "WEEKLY REVIEW / PRIVATE",
    "report.title": "Your decision profile",
    "report.subtitle": "Confidence grows with opportunities, not wins or losses.",
    "report.back": "BACK TO DASHBOARD",
    "report.evidence": "{errors} flags / {count} opportunities · {confidence}% confidence",
    "table.training": "8-MAX TRAINING",
    "table.offlineBots": "{count}-MAX · 150 BB · OFFLINE BOTS",
    "table.offlineBotsDefault": "8-MAX · 150 BB · OFFLINE BOTS",
    "table.directedLab": "{count}-MAX · 150 BB · DIRECTED LAB",
    "table.targetPrefix": "TARGET /",
    "table.newSession": "NEW SESSION",
    "table.nextHand": "NEXT HAND →",
    "table.pot": "POT",
    "table.aiActing": "{name} IS ACTING…",
    "table.aiActingDefault": "AI IS ACTING…",
    "table.aiPaused": "Bot action paused. Your table is unchanged.",
    "table.retryBot": "RETRY BOT",
    "table.rebuy": "RESET TO 150 BB",
    "table.fold": "FOLD",
    "table.check": "CHECK",
    "table.call": "CALL",
    "table.bet": "BET",
    "table.raise": "RAISE",
    "table.raiseTo": "TO {amount}+",
    "table.allIn": "ALL-IN",
    "table.confirm": "CONFIRM",
    "table.cancel": "CANCEL",
    "table.handLog": "HAND {number} · ACTION LOG",
    "table.handLogDefault": "HAND #1 · ACTION LOG",
    "table.actionLogAria": "Hand action log",
    "table.opponentNotes": "OPPONENT NOTES",
    "table.opponentNotesAria": "Opponent notes",
    "table.reveal": "Reveal cards",
    "table.you": "You",
    "street.preflop": "PREFLOP",
    "street.flop": "FLOP",
    "street.turn": "TURN",
    "street.river": "RIVER",
    "street.showdown": "SHOWDOWN",
    "street.hand_over": "COMPLETE",
    "action.fold": "FOLD",
    "action.check": "CHECK",
    "action.call": "CALL",
    "action.bet": "BET",
    "action.raise": "RAISE",
    "action.post-sb": "POST SB",
    "action.post-bb": "POST BB",
    "reason.open": "Inside the opening range; take the initiative.",
    "reason.fold": "Outside the opening range; release the hand.",
    "reason.threeBet": "Strong or polarised enough to 3-bet.",
    "reason.call": "The range and price support continuing.",
    "reason.foldBet": "Not enough equity to continue versus this bet.",
    "reason.cbet": "Use the range or board advantage for a continuation bet.",
    "reason.value": "Bet for value against worse continuing hands.",
    "reason.check": "Check to control the pot or retain equity.",
    "reason.overbet": "Apply late-position pressure with an overbet.",
    "reason.polarizedRaise": "Apply pressure with a polarised raise.",
    "reason.barrel": "Continue applying pressure on this street.",
    "reason.parseFallback": "The proposed action was invalid, so a safe fallback was used.",
    "reason.safeFallback": "The bot used a safe legal fallback action.",
    "reason.silent": "No additional opponent note was provided.",
    "winner.folded": "{name} wins {amount} (others folded)",
    "winner.showdown": "{name} wins {amount} with {rank}",
    "rank.high_card": "High Card",
    "rank.one_pair": "One Pair",
    "rank.two_pair": "Two Pair",
    "rank.three_of_a_kind": "Three of a Kind",
    "rank.straight": "Straight",
    "rank.flush": "Flush",
    "rank.full_house": "Full House",
    "rank.four_of_a_kind": "Four of a Kind",
    "rank.straight_flush": "Straight Flush",
    "review.lastHand": "Last hand",
    "review.completeTitle": "HAND {number} · COMPLETE",
    "review.collapse": "Collapse or expand",
    "review.deep": "DEEP REVIEW",
    "review.request": "Request deep review",
    "review.reviewing": "REVIEWING…",
    "review.checking": "Checking engine facts and the target decision…",
    "review.cached": "CACHED REVIEW",
    "review.complete": "REVIEW COMPLETE",
    "review.nextRep": "NEXT REP",
    "review.noShowdown": "Opponents folded preflop. No showdown.",
    "modal.close": "Close",
    "paywall.titleHtml": "Train the leak<br>until it disappears.",
    "paywall.feature1": "Full adaptive 7-day plans",
    "paywall.feature2": "30 deep AI reviews every month",
    "paywall.feature3": "Advanced opponent direction",
    "paywall.feature4": "Private weekly progress reports",
    "paywall.yearly": "YEARLY · $5.83/MO",
    "paywall.best": "BEST VALUE",
    "paywall.monthly": "MONTHLY",
    "paywall.join": "JOIN THE EARLY ACCESS LIST",
    "paywall.joined": "YOU'RE ON THE LIST",
    "paywall.preview": "Validation preview only. No payment will be collected.",
    "history.title": "Training history",
    "history.hint": "Each reset creates one local session. Review, resume, or delete it here.",
    "history.clearEmpty": "Clear empty sessions",
    "history.loading": "Loading…",
    "history.empty": "No training sessions yet.",
    "history.noHands": "No completed hands",
    "history.current": "CURRENT",
    "history.lastStacks": "Last stacks:",
    "history.hands": "{count} hands",
    "history.view": "View data",
    "history.resume": "Resume",
    "history.delete": "Delete",
    "history.finishCurrent": "Finish the current hand before resuming another session.",
    "history.eachPlayer": "Each player {amount}",
    "history.resumeConfirm": "Resume session #{id} ({opponents})?\n\nNext-hand stacks:\n{stacks}",
    "history.deleteConfirm": "Delete session #{id} ({opponents}, {hands})?\n\nIts hands, actions and reviews will be permanently deleted.",
    "history.clearConfirm": "Delete all empty sessions? Sessions with hands will remain.",
    "newgame.title": "Start an 8-max session",
    "newgame.hint": "You + seven local training bots.",
    "newgame.seat1": "Seat 1 · lower left",
    "newgame.seat2": "Seat 2 · left",
    "newgame.seat3": "Seat 3 · upper left",
    "newgame.seat4": "Seat 4 · top",
    "newgame.seat5": "Seat 5 · upper right",
    "newgame.seat6": "Seat 6 · right",
    "newgame.seat7": "Seat 7 · lower right",
    "newgame.start": "Start session",
    "newgame.cancel": "Cancel",
    "abandon.close": "Cancel and close",
    "abandon.eyebrow": "UNFINISHED HAND / CHECKPOINT",
    "abandon.title": "Leave this hand?",
    "abandon.description": "The current unfinished hand will be discarded. Completed history stays saved, and this hand will not count toward your baseline.",
    "abandon.preservedAria": "What is preserved",
    "abandon.completed": "COMPLETED HANDS",
    "abandon.safe": "SAFE",
    "abandon.credit": "BASELINE CREDIT",
    "abandon.notCounted": "NOT COUNTED",
    "abandon.dismiss": "Dismiss",
    "abandon.keep": "Keep playing",
    "abandon.discard": "Discard hand & start",
    "abandon.starting": "STARTING…",
    "abandon.retry": "Retry discard & start",
    "stats.title": "Decision statistics",
    "stats.session": "Session:",
    "stats.hint": "Use history to resume or delete a session.",
    "stats.explain": "What do these metrics mean?",
    "stats.vpip": "is the share of hands voluntarily entered preflop, excluding forced blinds.",
    "stats.pfr": "is preflop raise rate. A large VPIP gap often signals excess limp/call.",
    "stats.threeBet": "measures reraises facing an open and needs position and sample context.",
    "stats.f3b": "is fold-to-3-bet rate.",
    "stats.cbet": "is flop continuation-bet rate as the preflop aggressor.",
    "stats.wtsd": "is the share of flop-seen hands reaching showdown.",
    "stats.bb100": "is big blinds won or lost per 100 hands.",
    "stats.noHands": "No completed hands",
    "stats.unlock": "Complete one hand to unlock statistics →",
    "stats.completed": "{count} hands completed",
    "stats.unlockTrends": "Complete one hand to unlock trends →",
    "stats.stackTrend": "STACK TREND (BB)",
    "stats.styleTrend": "DECISION STYLE TREND",
    "stats.hand": "HAND {number}",
    "errors.conflict": "That action conflicts with another table update. Wait for it to finish, then retry.",
    "errors.unfinished": "This hand is still in progress. Confirm before starting a new session.",
    "errors.capacity": "Training tables are busy. Your current table is unchanged; try again shortly.",
    "errors.ai": "Bot action is temporarily unavailable. Your current table is unchanged; retry when ready.",
    "errors.review": "Review is temporarily unavailable. Try again shortly.",
    "errors.service": "The training service is temporarily unavailable. Try again shortly.",
    "errors.offlineTable": "You are offline. Your current table remains on screen; reconnect to continue.",
    "errors.offlineCloud": "You are offline. Cloud coaching will be available when your connection returns.",
    "errors.network": "The connection was interrupted. Your current view is unchanged; try again.",
    "errors.timeout": "The request took too long. Your current view is unchanged; try again.",
    "errors.badRequest": "That request could not be completed. Check the current table and try again.",
    "errors.notFound": "That training item is no longer available. Refresh and try again.",
    "errors.quota": "This review limit has been reached. Template feedback remains available.",
    "errors.unknown": "Something went wrong. Your current view is unchanged; try again.",
    "notice.evicted": "Your idle table was reset and its unfinished hand was discarded. Completed hands are preserved.",
    "notice.restarted": "Your table was restarted. Completed hands are preserved.",
    "notice.online": "Connection restored.",
    "personality.nit.label": "Risk-averse nit", "personality.nit.descLlm": "Premium-heavy range, low bluff frequency, and disciplined folds.", "personality.nit.descRules": "Offline premium-heavy rule bot that folds readily to pressure.",
    "personality.gto.label": "Balanced GTO", "personality.gto.descLlm": "Balanced range, mixed bluff/value lines, and sizing adapted to the board.", "personality.gto.descRules": "Offline balanced rule bot with deterministic, zero-latency decisions.",
    "personality.lag.label": "Loose-aggressive", "personality.lag.descLlm": "Wide entries, frequent pressure, barrels, and occasional overbets.", "personality.lag.descRules": "Offline loose-aggressive rule bot with wide entries and relentless pressure.",
    "personality.station.label": "Calling station", "personality.station.descLlm": "Continues with pairs and draws, rarely bluffs, and calls too widely.", "personality.station.descRules": "Offline calling-station rule bot that calls wide and rarely bluffs.",
    "personality.engineLlm": "LLM", "personality.engineRules": "offline rules",
    "leaks.excessive_limp.name": "Passive preflop entries", "leaks.excessive_limp.short": "Over-limping", "leaks.excessive_limp.title": "Raise or release", "leaks.excessive_limp.focus": "Enter unopened pots with initiative.",
    "leaks.loose_ep_open.name": "Loose early-position opens", "leaks.loose_ep_open.short": "Loose EP opens", "leaks.loose_ep_open.title": "Early-position discipline", "leaks.loose_ep_open.focus": "Protect your range when the whole table remains.",
    "leaks.late_under_open.name": "Missed late-position opens", "leaks.late_under_open.short": "Under-opening late", "leaks.late_under_open.title": "Claim the late seats", "leaks.late_under_open.focus": "Recognise profitable unopened late-position spots.",
    "leaks.cold_call_open.name": "Cold-calling opens too often", "leaks.cold_call_open.short": "Cold-calling", "leaks.cold_call_open.title": "No comfortable middle", "leaks.cold_call_open.focus": "Choose a clear 3-bet or fold response.",
    "leaks.call_three_bet.name": "Calling 3-bets too wide", "leaks.call_three_bet.short": "Wide 3-bet calls", "leaks.call_three_bet.title": "Respect the re-raise", "leaks.call_three_bet.focus": "Defend versus a 3-bet with a disciplined range.",
    "leaks.overfold_three_bet.name": "Over-folding versus 3-bets", "leaks.overfold_three_bet.short": "3-bet over-fold", "leaks.overfold_three_bet.title": "Defend enough", "leaks.overfold_three_bet.focus": "Keep robust hands in your continue range.",
    "leaks.excessive_flop_cbet.name": "C-betting too many flops", "leaks.excessive_flop_cbet.short": "Excessive c-bet", "leaks.excessive_flop_cbet.title": "Check the wrong boards", "leaks.excessive_flop_cbet.focus": "Use board and range interaction before c-betting.",
    "leaks.missed_flop_cbet.name": "Missing profitable flop c-bets", "leaks.missed_flop_cbet.short": "Missed c-bet", "leaks.missed_flop_cbet.title": "Take the clean stab", "leaks.missed_flop_cbet.focus": "Identify high-fold-equity single-raised pots.",
    "leaks.overcall_big_bet.name": "Calling large bets too often", "leaks.overcall_big_bet.short": "Big-bet overcall", "leaks.overcall_big_bet.title": "Big bet, narrow range", "leaks.overcall_big_bet.focus": "Compare bluff-catchers with pot odds and blockers.",
    "leaks.river_under_value.name": "Missing river value", "leaks.river_under_value.short": "River under-value", "leaks.river_under_value.title": "One more street", "leaks.river_under_value.focus": "Find thin value against worse made hands.",
    "leaks.multiway_bluff.name": "Bluffing too often multiway", "leaks.multiway_bluff.short": "Multiway bluffing", "leaks.multiway_bluff.title": "Multiway honesty", "leaks.multiway_bluff.focus": "Reduce bluffs as ranges multiply.",
    "leaks.station_sizing.name": "Betting too small versus calling stations", "leaks.station_sizing.short": "Station sizing", "leaks.station_sizing.title": "Charge the caller", "leaks.station_sizing.focus": "Use larger value sizes versus inelastic callers."
  };

  const ZH = {
    ...EN,
    "meta.title": "Poker Trainer AI · 你的私人训练实验室",
    "meta.description": "私人AI扑克训练实验室：识别漏洞、安排专项训练并验证进步。",
    "language.label": "语言",
    "toast.dismiss": "关闭消息",
    "nav.homeAria": "打开训练仪表盘",
    "nav.primaryAria": "主导航",
    "nav.dashboard": "仪表盘", "nav.train": "训练", "nav.reports": "报告", "nav.history": "历史", "nav.historyAria": "手牌历史", "nav.stats": "统计", "nav.statsAria": "会话统计",
    "dashboard.log": "个人训练日志 /", "dashboard.today": "今天", "dashboard.heroHtml": "找到漏洞。<br><em>练对决策。</em>", "dashboard.intro": "一个私人的8人桌现场现金局训练实验室：关注你的决策模式，而不是输赢，并围绕最昂贵的错误安排下一项专项训练。", "dashboard.handsSuffix": "/ 30 手牌", "dashboard.baseline": "基线测试", "dashboard.nextSignal": "下一信号", "dashboard.notEnough": "决策样本还不够。", "dashboard.buildBaseline": "建立你的基线", "dashboard.baselineHelp": "完成30手牌，让教练区分持续性漏洞与偶发失误。", "dashboard.startBaseline": "开始8人桌基线测试", "dashboard.openTraining": "打开快速训练", "dashboard.todayWork": "今日训练", "dashboard.noPlan": "尚未生成计划", "dashboard.planHelp": "根据已记录的决策生成七天训练计划。", "dashboard.buildPlan": "生成训练计划", "dashboard.building": "生成中…", "dashboard.target": "目标 / {target}", "dashboard.minutes": "{count} 分钟", "dashboard.startDrill": "开始今日专项训练", "dashboard.proof": "训练成果", "dashboard.decisions": "已记录决策", "dashboard.leaks": "跟踪漏洞", "dashboard.reviews": "剩余深度复盘", "dashboard.openReport": "打开周报 →", "dashboard.loop": "训练闭环", "dashboard.observe": "观察", "dashboard.diagnose": "诊断", "dashboard.drill": "专项训练", "dashboard.retest": "复测", "dashboard.safety": "仅用于决策训练。不涉及真钱，不提供实时牌局辅助。", "dashboard.early": "早期信号", "dashboard.buildingSignal": "信号形成中", "dashboard.high": "高置信度", "dashboard.evidence": "在{count}次观察决策中标记{errors}次", "dashboard.evidenceEmpty": "0次错误 / 0次决策", "dashboard.targetDefault": "目标 / 翻牌前", "dashboard.durationDefault": "6 分钟",
    "report.eyebrow": "每周复盘 / 私密", "report.title": "你的决策画像", "report.subtitle": "置信度来自足够的决策机会，而不是输赢结果。", "report.back": "返回仪表盘", "report.evidence": "{errors}次标记 / {count}次机会 · 置信度{confidence}%",
    "table.training": "8人桌训练", "table.offlineBots": "{count}人桌 · 150 BB · 本地机器人", "table.offlineBotsDefault": "8人桌 · 150 BB · 本地机器人", "table.directedLab": "{count}人桌 · 150 BB · 导演训练", "table.targetPrefix": "目标 /", "table.newSession": "新建会话", "table.nextHand": "下一手 →", "table.pot": "底池", "table.aiActing": "{name} 正在行动…", "table.aiActingDefault": "机器人正在行动…", "table.aiPaused": "机器人行动已暂停，当前牌桌未改变。", "table.retryBot": "重试机器人", "table.rebuy": "重置为150 BB", "table.fold": "弃牌", "table.check": "过牌", "table.call": "跟注", "table.bet": "下注", "table.raise": "加注", "table.raiseTo": "加到 {amount}+", "table.allIn": "全下", "table.confirm": "确认", "table.cancel": "取消", "table.handLog": "手牌 {number} · 行动记录", "table.handLogDefault": "手牌 #1 · 行动记录", "table.actionLogAria": "手牌行动记录", "table.opponentNotes": "对手笔记", "table.opponentNotesAria": "对手笔记", "table.reveal": "查看底牌", "table.you": "你",
    "street.preflop": "翻牌前", "street.flop": "翻牌", "street.turn": "转牌", "street.river": "河牌", "street.showdown": "摊牌", "street.hand_over": "已完成",
    "action.fold": "弃牌", "action.check": "过牌", "action.call": "跟注", "action.bet": "下注", "action.raise": "加注", "action.post-sb": "下小盲", "action.post-bb": "下大盲",
    "reason.open": "牌力位于开池范围内，主动争夺底池。", "reason.fold": "牌力不在开池范围内，选择弃牌。", "reason.threeBet": "牌力或极化范围足以进行3-bet。", "reason.call": "范围与当前价格支持继续跟注。", "reason.foldBet": "面对该下注没有足够胜率继续。", "reason.cbet": "利用范围或牌面优势进行持续下注。", "reason.value": "向更差且会继续的牌做价值下注。", "reason.check": "过牌以控制底池或保留权益。", "reason.overbet": "在后位用超池下注施加压力。", "reason.polarizedRaise": "用极化加注持续施压。", "reason.barrel": "在当前街继续施加压力。", "reason.parseFallback": "原行动无效，已改用安全的后备行动。", "reason.safeFallback": "机器人已采用安全且合法的后备行动。", "reason.silent": "对手没有提供额外笔记。",
    "winner.folded": "{name}赢得{amount}（其他玩家均弃牌）", "winner.showdown": "{name}以{rank}赢得{amount}",
    "rank.high_card": "高牌", "rank.one_pair": "一对", "rank.two_pair": "两对", "rank.three_of_a_kind": "三条", "rank.straight": "顺子", "rank.flush": "同花", "rank.full_house": "葫芦", "rank.four_of_a_kind": "四条", "rank.straight_flush": "同花顺",
    "review.lastHand": "上一手牌", "review.completeTitle": "手牌 {number} · 已完成", "review.collapse": "折叠或展开", "review.deep": "深度复盘", "review.request": "请求深度复盘", "review.reviewing": "复盘中…", "review.checking": "正在核对引擎事实与关键决策…", "review.cached": "已读取缓存复盘", "review.complete": "复盘完成", "review.nextRep": "下一次训练", "review.noShowdown": "对手均在翻牌前弃牌，没有摊牌。",
    "modal.close": "关闭", "paywall.titleHtml": "反复训练漏洞，<br>直到它消失。", "paywall.feature1": "完整自适应七天计划", "paywall.feature2": "每月30次AI深度复盘", "paywall.feature3": "高级对手导演模式", "paywall.feature4": "私密每周进度报告", "paywall.yearly": "年付 · 每月$5.83", "paywall.best": "最划算", "paywall.monthly": "月付", "paywall.join": "加入抢先体验名单", "paywall.joined": "已加入名单", "paywall.preview": "仅用于产品验证，不会收取任何费用。",
    "history.title": "训练历史", "history.hint": "每次重置会创建一个本地会话，可在此查看、恢复或删除。", "history.clearEmpty": "清理空会话", "history.loading": "加载中…", "history.empty": "还没有训练会话。", "history.noHands": "尚无已完成手牌", "history.current": "当前", "history.lastStacks": "上次筹码：", "history.hands": "{count}手牌", "history.view": "查看数据", "history.resume": "恢复", "history.delete": "删除", "history.finishCurrent": "请先完成当前手牌，再恢复其他会话。", "history.eachPlayer": "每位玩家 {amount}", "history.resumeConfirm": "恢复会话 #{id}（{opponents}）？\n\n下一手筹码：\n{stacks}", "history.deleteConfirm": "删除会话 #{id}（{opponents}，{hands}）？\n\n其中的手牌、行动和复盘将被永久删除。", "history.clearConfirm": "删除所有空会话？已有手牌的会话会保留。",
    "newgame.title": "开始8人桌会话", "newgame.hint": "你和七名本地训练机器人。", "newgame.seat1": "座位1 · 左下", "newgame.seat2": "座位2 · 左侧", "newgame.seat3": "座位3 · 左上", "newgame.seat4": "座位4 · 顶部", "newgame.seat5": "座位5 · 右上", "newgame.seat6": "座位6 · 右侧", "newgame.seat7": "座位7 · 右下", "newgame.start": "开始会话", "newgame.cancel": "取消",
    "abandon.close": "取消并关闭", "abandon.eyebrow": "未完成手牌 / 检查点", "abandon.title": "放弃当前手牌？", "abandon.description": "当前未完成手牌将被丢弃；已完成历史会继续保留，本手牌也不会计入基线测试。", "abandon.preservedAria": "保留内容", "abandon.completed": "已完成手牌", "abandon.safe": "已保留", "abandon.credit": "基线测试计数", "abandon.notCounted": "不计入", "abandon.dismiss": "关闭提示", "abandon.keep": "继续当前手牌", "abandon.discard": "丢弃手牌并开始", "abandon.starting": "正在开始…", "abandon.retry": "重试丢弃并开始",
    "stats.title": "决策统计", "stats.session": "会话：", "stats.hint": "可在训练历史中恢复或删除会话。", "stats.explain": "这些指标是什么意思？", "stats.vpip": "表示翻牌前主动入池的手牌比例，不含强制盲注。", "stats.pfr": "表示翻牌前加注率；VPIP与PFR差距过大通常意味着跟入或跟注过多。", "stats.threeBet": "衡量面对开池时再加注的频率，需要结合位置和样本量。", "stats.f3b": "表示面对3-bet的弃牌率。", "stats.cbet": "表示翻牌前进攻者在翻牌持续下注的频率。", "stats.wtsd": "表示看到翻牌后进入摊牌的比例。", "stats.bb100": "表示每100手赢得或输掉的大盲数。", "stats.noHands": "尚无已完成手牌", "stats.unlock": "完成一手牌即可解锁统计 →", "stats.completed": "已完成{count}手牌", "stats.unlockTrends": "完成一手牌即可解锁趋势 →", "stats.stackTrend": "筹码趋势（BB）", "stats.styleTrend": "决策风格趋势", "stats.hand": "手牌 {number}",
    "errors.conflict": "当前操作与另一项牌桌更新冲突，请等待完成后重试。", "errors.unfinished": "当前手牌仍未完成，请确认后再开始新会话。", "errors.capacity": "训练桌当前繁忙；你的现有牌桌未改变，请稍后重试。", "errors.ai": "机器人行动暂时不可用；你的牌桌未改变，可以稍后重试。", "errors.review": "复盘暂时不可用，请稍后重试。", "errors.service": "训练服务暂时不可用，请稍后重试。", "errors.offlineTable": "当前处于离线状态；牌桌仍保留在屏幕上，联网后可继续。", "errors.offlineCloud": "当前处于离线状态，联网后可继续使用云端教练。", "errors.network": "连接中断；当前页面未改变，请重试。", "errors.timeout": "请求超时；当前页面未改变，请重试。", "errors.badRequest": "该请求无法完成，请检查当前牌桌后重试。", "errors.notFound": "该训练内容已不可用，请刷新后重试。", "errors.quota": "本期复盘额度已用完，仍可使用模板反馈。", "errors.unknown": "发生错误；当前页面未改变，请重试。",
    "notice.evicted": "闲置牌桌已重置，未完成手牌已丢弃；已完成手牌仍保留。", "notice.restarted": "牌桌已重新启动；已完成手牌仍保留。", "notice.online": "连接已恢复。",
    "personality.nit.label": "谨慎紧手", "personality.nit.descLlm": "以强牌为主，诈唬频率低，面对压力时严格弃牌。", "personality.nit.descRules": "离线紧手规则机器人，强牌为主且容易被压力逼退。",
    "personality.gto.label": "GTO平衡型", "personality.gto.descLlm": "范围平衡，混合诈唬与价值线，并根据牌面调整尺寸。", "personality.gto.descRules": "离线平衡型规则机器人，决策确定且零延迟。",
    "personality.lag.label": "松凶型", "personality.lag.descLlm": "入池范围宽，频繁施压、连续开火并偶尔超池下注。", "personality.lag.descRules": "离线松凶规则机器人，宽范围入池并持续施压。",
    "personality.station.label": "跟注站", "personality.station.descLlm": "用对子和听牌继续，极少诈唬且跟注范围过宽。", "personality.station.descRules": "离线跟注站规则机器人，跟注宽且极少诈唬。",
    "personality.engineLlm": "LLM", "personality.engineRules": "离线规则",
    "leaks.excessive_limp.name": "翻牌前被动入池", "leaks.excessive_limp.short": "跟入过多", "leaks.excessive_limp.title": "加注或弃牌", "leaks.excessive_limp.focus": "在无人入池时主动争夺底池。",
    "leaks.loose_ep_open.name": "前位开池过松", "leaks.loose_ep_open.short": "前位开池过松", "leaks.loose_ep_open.title": "前位纪律", "leaks.loose_ep_open.focus": "身后玩家众多时保护你的开池范围。",
    "leaks.late_under_open.name": "后位错过开池", "leaks.late_under_open.short": "后位开池不足", "leaks.late_under_open.title": "争夺后位", "leaks.late_under_open.focus": "识别后位无人入池时的盈利机会。",
    "leaks.cold_call_open.name": "冷跟开池过多", "leaks.cold_call_open.short": "冷跟过多", "leaks.cold_call_open.title": "不要停在中间", "leaks.cold_call_open.focus": "在3-bet和弃牌之间做出明确选择。",
    "leaks.call_three_bet.name": "跟3-bet范围过宽", "leaks.call_three_bet.short": "宽跟3-bet", "leaks.call_three_bet.title": "尊重再加注", "leaks.call_three_bet.focus": "用有纪律的范围应对3-bet。",
    "leaks.overfold_three_bet.name": "面对3-bet弃牌过多", "leaks.overfold_three_bet.short": "对3-bet过度弃牌", "leaks.overfold_three_bet.title": "充分防守", "leaks.overfold_three_bet.focus": "让足够强的牌留在继续范围中。",
    "leaks.excessive_flop_cbet.name": "翻牌持续下注过多", "leaks.excessive_flop_cbet.short": "C-bet过多", "leaks.excessive_flop_cbet.title": "在不利牌面过牌", "leaks.excessive_flop_cbet.focus": "C-bet前先判断牌面与双方范围的互动。",
    "leaks.missed_flop_cbet.name": "错过盈利的翻牌C-bet", "leaks.missed_flop_cbet.short": "错过C-bet", "leaks.missed_flop_cbet.title": "抓住清晰下注机会", "leaks.missed_flop_cbet.focus": "识别弃牌率高的单加注底池。",
    "leaks.overcall_big_bet.name": "大注跟注过多", "leaks.overcall_big_bet.short": "过度跟大注", "leaks.overcall_big_bet.title": "大注对应窄范围", "leaks.overcall_big_bet.focus": "结合底池赔率和阻断牌比较抓诈唬牌。",
    "leaks.river_under_value.name": "河牌价值下注不足", "leaks.river_under_value.short": "河牌少取价值", "leaks.river_under_value.title": "再取一街价值", "leaks.river_under_value.focus": "从更差的成手牌中寻找薄价值。",
    "leaks.multiway_bluff.name": "多人底池诈唬过多", "leaks.multiway_bluff.short": "多人池诈唬", "leaks.multiway_bluff.title": "多人底池更诚实", "leaks.multiway_bluff.focus": "参与范围增多时降低诈唬频率。",
    "leaks.station_sizing.name": "面对跟注站下注过小", "leaks.station_sizing.short": "对跟注站尺寸", "leaks.station_sizing.title": "向跟注者收费", "leaks.station_sizing.focus": "面对不敏感的跟注者使用更大的价值尺寸。"
  };

  const DICTIONARIES = Object.freeze({ en: Object.freeze(EN), "zh-CN": Object.freeze(ZH) });

  function normalizeLocale(value) {
    const locale = String(value || "").trim().toLowerCase();
    return locale === "zh" || locale.startsWith("zh-") ? "zh-CN" : "en";
  }

  function detectLocale({ stored = null, languages = [] } = {}) {
    if (stored && SUPPORTED.includes(stored)) return stored;
    const preferred = Array.isArray(languages) ? languages.find(Boolean) : languages;
    return normalizeLocale(preferred);
  }

  function readStoredLocale() {
    try { return localStorage.getItem(STORAGE_KEY); } catch (_) { return null; }
  }

  let currentLocale = detectLocale({
    stored: typeof localStorage === "undefined" ? null : readStoredLocale(),
    languages: typeof navigator === "undefined" ? [] : (navigator.languages || [navigator.language]),
  });

  function interpolate(value, params) {
    return String(value).replace(/\{([A-Za-z0-9_]+)\}/g, (_, key) => (
      Object.prototype.hasOwnProperty.call(params, key) ? String(params[key]) : ""
    ));
  }

  function t(key, params = {}, locale = currentLocale) {
    const selected = DICTIONARIES[normalizeLocale(locale)] || DICTIONARIES.en;
    const value = selected[key] ?? DICTIONARIES.en[key] ?? "";
    return interpolate(value, params);
  }

  function apply(rootNode) {
    if (typeof document === "undefined") return;
    const root = rootNode || document;
    document.documentElement.lang = currentLocale;
    document.documentElement.dataset.locale = currentLocale;
    document.title = t("meta.title");
    const description = document.querySelector('meta[name="description"]');
    if (description) description.content = t("meta.description");
    root.querySelectorAll?.("[data-i18n]").forEach(node => { node.textContent = t(node.dataset.i18n); });
    root.querySelectorAll?.("[data-i18n-html]").forEach(node => { node.innerHTML = t(node.dataset.i18nHtml); });
    root.querySelectorAll?.("[data-i18n-aria]").forEach(node => { node.setAttribute("aria-label", t(node.dataset.i18nAria)); });
    root.querySelectorAll?.("[data-i18n-title]").forEach(node => { node.title = t(node.dataset.i18nTitle); });
    document.querySelectorAll("button[data-locale]").forEach(button => {
      const active = button.dataset.locale === currentLocale;
      button.setAttribute("aria-pressed", String(active));
      button.classList.toggle("active", active);
    });
  }

  function setLocale(locale, { persist = true, notify = true } = {}) {
    const next = normalizeLocale(locale);
    const changed = next !== currentLocale;
    currentLocale = next;
    if (persist) {
      try { localStorage.setItem(STORAGE_KEY, next); } catch (_) {}
    }
    apply();
    if (changed && notify && typeof document !== "undefined") {
      document.dispatchEvent(new CustomEvent("poker:localechange", { detail: { locale: next } }));
    }
    return next;
  }

  function init() {
    if (typeof document === "undefined") return;
    apply();
    document.querySelectorAll("button[data-locale]").forEach(button => {
      if (button.dataset.i18nBound === "true") return;
      button.dataset.i18nBound = "true";
      button.addEventListener("click", () => setLocale(button.dataset.locale));
    });
  }

  function locale() { return currentLocale; }
  function localeForIntl() { return currentLocale === "zh-CN" ? "zh-CN" : "en-US"; }

  return Object.freeze({
    STORAGE_KEY, SUPPORTED, dictionaries: DICTIONARIES,
    normalizeLocale, detectLocale, t, apply, setLocale, init, locale, localeForIntl,
  });
});
