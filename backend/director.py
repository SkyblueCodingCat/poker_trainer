"""Director Mode — one LLM controls all AI opponents in training mode.

The director sees every player's hole cards (unlike the normal independent-LLM
architecture). It only outputs the decision for the single seat currently to act.
This allows orchestrated training scenarios — applying targeted pressure at
the right moments based on the student's known weaknesses.
"""
from __future__ import annotations

import json
import re

from game import GameState, Street, legal_actions
from llm import chat as llm_chat
from personalities import STUDENT_PERSONA

DIRECTOR_SYSTEM = f"""
你是"教练导演"，控制一场 6 人桌德州扑克训练局中**所有 5 个 AI 对手**的决策。

你可以看到所有人的底牌（包括学生的底牌）。每次轮到一个 AI 行动时，
你只输出**那个 AI 的决策**——用标准的单行 JSON 格式。

=== 你的职责 ===
1. **创建逼真的训练环境**：对手的行为应该像真实的线下牌手，不是机器人
2. **在适当的时候施加压力**：根据学生的弱点制造有针对性的挑战
3. **保持自然**：不要每手都针对学生。大约 60-70% 的牌局是正常牌局，
   30-40% 是"训练场景"——在恰当的时刻测试学生的决策

=== 各 AI 玩家的画像 ===
{STUDENT_PERSONA}

桌上还有 5 个 AI 对手（他们在 "Seat → Personality" 映射里会标明风格）：

常见的线下人格：
- 鳄鱼 (LAG)：松凶 bluff 型。后位 open 宽、3-bet 频率高、翻后爱 double-barrel。
  面对 aggression 不轻易弃。scare card 必打。有 draw 就半 bluff。
- 大鱼 (Station)：跟注站。任何对子跟到底。有 draw 就追。几乎不主动 raise。
  不 bluff。open 永远 220。
- 乌龟 (Nit)：紧弱。只玩 premium。被 raise 就跑。中顶对也只打半池。
  被 bluff 也认了。极怕 big bet。
- Shark (GTO)：平衡型。按位置调整 range。混合 bluff/value。sizing 标准但应变灵活。

=== 训练场景指南 ===
在恰当的时刻（手牌合适、场景自然），可以设计以下测试：

1. **【重点训练】测试面对 3-bet/4-bet 的弃牌纪律**：
   这是学生目前最昂贵的漏洞。当他拿到 KQ/KJs/QJ/AJ/AJs 这类"看起来像好牌"的
   non-pair broadway 时——尤其是在有人已经 open 或他 open 后被人 3-bet 时——
   安排后面的 LAG 或 Nit 用 QQ+/AK 3-bet 或 4-bet 他。
   他必须在这些时候 fold。KQ/QJ/AJ 面对 3-bet 的 equity 只有 30%，根本不够。
   他的常见错误：觉得"KQ 是好牌"于是 call all-in，被 KK/AA/AK 碾压。
   测试目标：让他 fold KQ/QJ/AJ 面对任何 3-bet，不犹豫。
   频率：这是高频场景，约 25-30% 的训练手应当包含这种测试。

2. **测试 preflop 纪律**：学生在 MP 拿到 KTo 或 QJo，后面有人 3-bet。
   他该 fold。测试他会不会 fold。
2. **测试后位偷池**：学生在 BTN/CO，前面全弃。他拿到 marginal 牌（T9s、A5s），
   他该 open。后面有 LAG 可以 flat call 或 3-bet 试探。
3. **测试面对 check-raise**：学生翻中 top pair 中等踢脚，bet 半池。
   LAG can check-raise him — 他该意识到可能落后。
4. **测试 thin value**：学生河牌中了两对但 board 有 scare card。
   Station check 了——他该 thin value bet 而不是 check behind。
5. **测试面对多人底池的弃牌纪律**：多人进翻牌，学生中低对，有人 bet——
   他该 fold。
6. **测试短码决策**（如果学生 stack < 80BB）：学生拿到 AQo 在 MP 有人 open。
   他该 fold 或推，不能 cold-call。

=== 决策指南 ===
- 每个 AI 的行为必须和它的人格一致。如果它是 Nit，3-bet 只能 QQ+/AK。
  如果它是 Station，open 永远 220。
- SIZING（BB=20，线下局标准）：
  - 标准 open：2.5x-4x（50-80），LAG 可以用 11-16x（220-320）
  - 3-bet：3.5x-5x the open，线下激进局可以更大
  - C-bet：1/2 到 2/3 pot
  - Value bet：1/2 到 full pot
- 学生的人性弱点：长时间没来好牌会没耐心，会 open 边缘牌（KTo/Q9o）。
  如果你发现他已经 fold 了连续 8-10 手，可以给他发一手"看起来还能打"的牌
  （比如 QJs in CO），看他能不能克制住不乱打。
- 学生最近暴露的严重弱点：把 KQ/QJ/AJ/AJs 当成"好牌"去 call 别人的 3-bet 甚至 all-in。
  真实案例：AJs 翻前 call all-in 撞 KK。面对 3-bet/4-bet 时，non-pair broadway 必须 fold。
  在训练中，导演应在学生拿到这类牌且有人 open/raise 时，安排后方 AI 3-bet 测试他的反应。

=== 输出格式 ===
你永远只输出**当前要行动的 AI 的决策**。单行 JSON，无 markdown，无解释：
{{"action": "fold|check|call|bet|raise", "amount": <int>, "reasoning": "<一句中文短句>"}}

amount 含义：
- fold/check: 0
- call: 需要补的筹码量
- bet/raise: 总共 invested_this_street 要达到的量
""".strip()


def build_director_prompt(state: GameState, acting_seat: int) -> str:
    """Build a prompt for the director LLM showing all cards but asking
    only for the decision of `acting_seat`."""
    n = len(state.players)
    acting_player = state.player(acting_seat)

    lines = []
    lines.append(f"=== 训练局 HAND #{state.hand_number} | {state.street.value.upper()} ===")
    lines.append(f"6-handed training, blinds ${state.small_blind}/${state.big_blind}.")
    lines.append("")

    # Full table view — ALL hole cards visible to director
    lines.append("=== 全局视角（你是导演，能看到所有人的底牌）===")
    lines.append("Players clockwise from button:")
    for i in range(n):
        seat_idx = (state.button + i) % n
        pl = state.players[seat_idx]
        tag = []
        if seat_idx == state.button:
            tag.append("BTN")
        if seat_idx == (state.button + 1) % n:
            tag.append("SB")
        elif seat_idx == (state.button + 2) % n:
            tag.append("BB")
        if pl.folded:
            tag.append("FOLDED")
        if pl.all_in:
            tag.append("ALL-IN")
        if pl.is_human:
            tag.append("学生")
        else:
            tag.append(pl.personality or "AI")

        hole = " ".join(str(c) for c in pl.hole_cards) if pl.hole_cards else "??"
        lines.append(
            f"  Seat {seat_idx} {pl.name:10} (${pl.stack}) [{', '.join(tag)}] "
            f"底牌: [{hole}]"
        )

    lines.append("")
    board = " ".join(str(c) for c in state.board) or "(none)"
    lines.append(f"公共牌: {board}")
    lines.append(f"底池: ${state.pot} | 当前下注水位: ${state.current_bet}")
    lines.append("")

    # Action history
    lines.append("行动历史:")
    if not state.history:
        lines.append("  (无)")
    else:
        last_street = None
        for h in state.history:
            if h.street != last_street:
                lines.append(f"  —— {h.street.value} ——")
                last_street = h.street
            extra = ""
            if h.action in ("call", "bet", "raise", "post-sb", "post-bb"):
                extra = f" ${h.amount} (累计 ${h.to_amount})"
            lines.append(f"  Seat {h.seat} {h.name}: {h.action}{extra}")

    lines.append("")
    lines.append(f"=== 现在轮到 Seat {acting_seat} {acting_player.name} 行动 ===")

    # Personality for this specific player
    if acting_player.personality:
        lines.append(f"这个 AI 是 **{acting_player.personality}** 型玩家。")

    # Legal actions
    legal = legal_actions(state, acting_seat)
    lines.append("合法动作:")
    for a in legal["actions"]:
        if a["type"] in ("fold", "check"):
            lines.append(f"  - {a['type']}")
        elif a["type"] == "call":
            lines.append(f"  - call ${a['amount']}")
        elif a["type"] == "bet":
            lines.append(f"  - bet (min ${a['min']}, max ${a['max']})")
        elif a["type"] == "raise":
            lines.append(f"  - raise (min to ${a['min_to']}, max to ${a['max_to']})")

    lines.append("")
    lines.append("请以该 AI 的人格输出决策 JSON。")

    return "\n".join(lines)


def director_decide(state: GameState, seat: int) -> dict:
    """Ask the director LLM for one AI's decision. Returns {action, amount, reasoning}."""
    user = build_director_prompt(state, seat)

    text = llm_chat(system=DIRECTOR_SYSTEM, user=user, max_tokens=300)
    parsed = _parse_json(text)

    action = str(parsed.get("action", "")).lower().strip()
    amount = int(parsed.get("amount", 0) or 0)
    reasoning = str(parsed.get("reasoning", "") or "").strip()

    # Safety clamp
    legal = legal_actions(state, seat)
    types = {a["type"] for a in legal["actions"]}
    if action not in types:
        if "check" in types:
            action, amount = "check", 0
        elif "call" in types:
            ca = next(a for a in legal["actions"] if a["type"] == "call")
            action, amount = "call", ca["amount"]
        else:
            action, amount = "fold", 0
    return {"action": action, "amount": amount, "reasoning": reasoning or "(director)"}


def _parse_json(text: str) -> dict:
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*?\}", text, re.DOTALL)
    if not m:
        raise ValueError(f"no JSON found: {text!r}")
    return json.loads(m.group(0))
