# 移动端产品化设计文档（草稿）

> *Draft. 这是一份讨论用的设计文档，不是路线图。在真正动手前用来对齐方案与取舍。*
> *日期：2026-05-21 · 适用版本：当前 main 分支（LLM 驱动版）*

---

## 0. 当前状态摘要

现在的 `poker_trainer` 是一个**纯 LLM 驱动**的桌面工具：

- 每个对手是一次独立的 Anthropic / OpenAI API 调用
- 每手大约 2–5 次 LLM 调用，加教练复盘 +1 次
- 实测成本：约 **$0.10–$0.15 / 手**（按 Claude Opus 4 定价）
- 体验：决策延迟 1–3 秒/次，依赖网络
- 上线形态：本地起 FastAPI + 浏览器，零分发

这套架构作为**桌面单机训练工具 / 开源项目**很好；作为**对外推广的移动端产品**有几个根本矛盾：

| 维度 | 当前形态的问题 | 移动端用户的期望 |
|---|---|---|
| **成本** | 100 手要花 $10-15，谁都付不起 | 月付 $5 极限了，免费版几乎不能花钱 |
| **延迟** | 一手 5-15 秒（多次 API 串行） | 通勤场景 < 1 秒每次决策 |
| **网络** | 离线即不可用 | 地铁、机场、飞机模式都得能玩 |
| **隐私** | 牌局发到第三方 | 用户期望本地，尤其涉及"赌博相关" |
| **审核** | API key + 联网 LLM 让 App Store 审核更严 | 离线无内购的纯本地 App 最容易过审 |

**结论**：要做 to-C 移动端产品，**对手决策必须能离线跑**。LLM 不能消失（教练复盘等高价值场景仍需要），但要从"对手"位置退到"教练顾问"位置，并且变成可选/付费。

---

## 1. 几条候选技术路线

### 路线 A：纯规则机 + 难度档

每个对手是手写函数：preflop 查 range 表 + postflop 查启发式规则。

**优点**：
- 完全离线，零成本，毫秒响应
- 决策可复现，调试方便
- App 极小（< 5MB 逻辑代码）
- 商店审核最顺
- 没有"赌博 + AI"的合规风险

**缺点**：
- preflop range 可能 100+ 行 if-else，postflop 更难（要考虑 board texture / pot odds / equity）
- "性格"靠手写，不如 LLM 自然
- **没有"思路解释"侧栏**——这是当前产品的核心特色之一
- 写起来不优雅，但有技术债可控范围

### 路线 B：预计算 GTO 解算器表 + 难度扰动

GTO solver（PioSolver / GTOWizard / OpenSpiel）已经把 100bb 3-handed 的所有 preflop / 翻牌策略算好。把这些查表存进 SQLite/JSON，对手 = "查表 + 难度概率扰动"。

**优点**：
- 离线、低成本
- 决策真实接近顶级牌手水平
- 难度调节有清晰数学含义（偏离 GTO N%）

**缺点**：
- ⚠️ **解算器输出可能有版权问题**——商业分发要谨慎
- 数据体积大：preflop 表 ~1MB，含 postflop 可能 10–50MB
- 仍然没有"思路解释"
- 需要解算器知识来调整数据
- 实现复杂度比 A 高一个量级

### 路线 C：A/B 离线打牌 + LLM 仅在主动触发时介入

99% 决策走离线规则机/解算器表。只在两个场景调云端 LLM：

1. 用户主动点 **「请教练复盘」** —— 一手一次，可控
2. 用户开 **「专家对手」高级订阅模式** —— 付费用户才有 LLM 对手

**优点**：
- 免费用户体验完整（牌局、模板复盘）
- 付费收入覆盖 LLM 成本
- 体积/延迟问题都解决
- 教练复盘已有本地缓存机制（同一手再点不花钱）
- 商业模式清晰

**缺点**：
- 需要账户系统、订阅、IAP / 服务端 API 网关
- 需要后端：用户管理、配额限制、token 中转
- 工程量从"App 上架"上升到"完整 SaaS"

### 路线 D：端侧小模型推理

Llama 3.2 3B 量化（Q4_K_M ~1.8GB）在 iPhone 15+ / 中高端 Android 上可跑。用专门微调过的小模型当对手 —— 离线、零 token 成本、保留 LLM 风格。

**优点**：
- 完美离线 + LLM 风格 + 零运营成本
- 一旦做成，形成壁垒（其他人很难复现微调质量）

**缺点**：
- ⚠️ 模型文件 1.5–2GB，下载劝退新用户
- 老设备（iPhone 12 以下、低端 Android）跑不动或 5+ 秒/次
- 推理速度即使在新机仍 0.5–2s/次
- 需要训练数据（你目前没有；得先用 LLM 跑几千手生成对话数据集）
- 商店审核对端侧模型在变严（尤其涉及金钱/赌博相关）
- Apple Intelligence / Gemini Nano 在 iOS 18+/Android 14+ 提供原生 API，未来 1-2 年是好选项，现在还不够稳

---

## 2. 推荐路径：A 起步 → C 升级

### MVP（前 3 个月）：纯路线 A

目标：**能在 React Native / Flutter App 上离线跑完整产品**。

**对手设计**：4 种 personality × 3 档难度 = 12 个画像。

| 风格 | 简单 | 中等 | 困难 |
|---|---|---|---|
| **Nit** | preflop range 极窄、postflop 顶 pair 都怕 | 标准 nit range、不 hero call | 智能 fold（认知 board texture） |
| **GTO** | 偏理论值，但 sizing 单一 | 接近 GTO，sizing 分 1/3-2/3 pot | 完全 mixed strategy + bluff combo |
| **LAG** | 频繁 raise 但不会 barrel | 双桶 polarized 进攻 | 三桶 bluff + 4-bet light |
| **Station** | 看到 pair 都 call | call 任何 draw 到河 | 偶尔 raise value（balanced station） |

设计原则：
- 难度差异 = **进攻意愿 + 翻牌后 fold 阈值** 这两个旋钮调出来
- 简单档 = 玩家有明显 exploit 路径（站长怕加注、Nit 怕大注）
- 困难档 = 接近 solver，玩家必须真懂 GTO 才能赢

### MVP 付费版（订阅 / 一次性 IAP）：升级路线 C

打通后端代理 + 鉴权后，给付费用户解锁：

1. **AI 教练深度复盘**：当前 LLM 教练（200 字结构化分析），免费用户每天 1 次，付费无限
2. **AI 高级对手**：纯 LLM 驱动的"自适应对手"——会根据你前 50 手的 stats 调整策略压你弱点
3. **手牌历史 export / 跨设备同步**：服务端账户

---

## 3. 离线对手怎么写：架构骨架

### 3.1 决策模块的数据流

```
GameState (你 + 对手当前状态)
         │
         ▼
┌────────────────────┐
│  preflop module    │  ← 只在 preflop 这条街用
│  (range_lookup.py) │     range_table[position][personality][difficulty]
└────────┬───────────┘
         │ 决定 fold/call/raise + sizing
         ▼
┌────────────────────────────┐
│  postflop module            │  ← flop/turn/river 用
│  (heuristic_decide.py)      │
│  - 估算 hand strength      │
│  - 估算 pot odds           │
│  - 查 personality 阈值     │
│  - 查 difficulty 噪声      │
└────────────┬───────────────┘
             ▼
       Action(type, amount)
```

### 3.2 关键模块伪代码

**preflop range 查表**：

```python
# rules/preflop_ranges.py
RANGES = {
    "nit": {
        "BTN": {"easy": ["AA","KK","QQ","JJ","TT","99","AKs","AKo","AQs"],
                "medium": [...],  # 加 88-77, AJs, KQs
                "hard": [...]},   # 加更多 suited
        "SB": {...},
        "BB": {...},
    },
    "gto": {...},
    "lag": {...},
    "station": {...},
}

def preflop_decide(personality, position, difficulty, hand, action_history):
    range_ = RANGES[personality][position][difficulty]
    facing_raise = any(a.action == "raise" for a in action_history)
    facing_3bet = sum(1 for a in action_history if a.action == "raise") >= 2

    if facing_3bet:
        # 看 personality 的 3bet defend range（更窄）
        return _decide_vs_3bet(personality, hand, difficulty)
    if facing_raise:
        return _decide_vs_open(personality, position, hand, difficulty)
    # first-in
    if hand_in_range(hand, range_):
        return ("raise", _open_size(personality, position, difficulty))
    return ("fold", 0)
```

**postflop 启发式**：

```python
# rules/postflop_decide.py
def postflop_decide(personality, difficulty, board, hand, pot, to_call, action_history):
    strength = estimate_hand_strength(hand, board)  # 0-1, 用蒙卡或预计算表
    fold_threshold = THRESHOLDS[personality][difficulty]
    pot_odds = to_call / (pot + to_call) if to_call > 0 else 0

    if to_call > 0:
        # 跟还是弃
        if strength > fold_threshold + pot_odds:
            return ("call", to_call)
        if personality == "lag" and random.random() < BLUFF_RAISE_FREQ[difficulty]:
            return ("raise", _raise_size(pot, difficulty))
        return ("fold", 0)
    else:
        # 现在可以 check 或 bet
        if strength > VALUE_BET_THRESHOLD[personality][difficulty]:
            return ("bet", _value_size(pot, strength, difficulty))
        if personality == "lag" and random.random() < BLUFF_BET_FREQ[difficulty]:
            return ("bet", _bluff_size(pot, difficulty))
        return ("check", 0)
```

**hand strength 估算**（不用 LLM、不用解算器）：

- preflop：直接用 169 起手牌的预计算胜率表（标准数据，无版权问题）
- postflop：蒙特卡洛 200-500 次（在手机上 1-5ms）；或者用更轻的 hand category lookup（已经在 `game.py:best_hand` 实现）

这套写下来大约 800-1500 行代码，可控。

---

## 4. 教练复盘的模板化方案

LLM 教练效果好，但**可以用模板覆盖大部分情形**。已有的数据可以驱动模板：

```python
# 已有：stats.compute_hand_stats() 给出每手贡献
# 已有：game.best_hand() 给出最终成牌
# 新增：detect_decision_points(state, you) → 列出关键决策点

def template_coach(state, you):
    decisions = detect_decision_points(state, you)
    # 找最关键的一个
    key = max(decisions, key=lambda d: d.severity)

    if key.kind == "preflop_open_too_loose":
        return f"BTN 用 {key.hand} open 偏离了健康范围。{personality_advice(...)}"
    if key.kind == "fold_to_3bet_with_premium":
        return f"被 3-bet 后 fold 了 {key.hand}，但这手在 ... 范围里应该 4-bet 或跟..."
    if key.kind == "missed_value_bet":
        return f"river 拿 {key.hand} 在 {key.board} 上 check 给出去——对手 range 里有 ..."
    # ... 20-30 个模板
```

**模板覆盖率估计**：80% 的决策模式集中在 5-10 种典型漏洞（loose open / no defend / over-fold to 3bet / no value bet on river / spew bluff）。模板写完免费用户体验已经够用。

**LLM 复盘** 留给：
- 模板 confidence 低的复杂场景
- 用户主动点击「深度分析」
- 付费用户

---

## 5. 移动端打包路线

### 5.1 三种栈对比

| 栈 | 工程量 | 性能 | 团队要求 | 商店上架 |
|---|---|---|---|---|
| **PWA（不上架）** | 1-2 天（只需调 CSS / 加 manifest）| 略次原生 | JS 即可 | 不进商店、加桌面 |
| **React Native** | 1-2 周（重写引擎到 TS）| 接近原生 | TS / React 经验 | iOS+Android 商店 |
| **Flutter** | 1-2 周（重写引擎到 Dart）| 与 RN 类似 | Dart 经验 | 同上 |
| **原生 Swift+Kotlin 双写** | 4-8 周 | 最佳 | 需要两套技能 | 同上 |

### 5.2 推荐：先 PWA 后 RN

**Phase 1（立刻可做）：PWA 优化**

把当前 web 版做成可安装到主屏幕的 PWA：

- 加 `manifest.json`（icon, name, start_url, display: standalone）
- 加 service worker：缓存静态资源 + 离线 fallback 页
- CSS 适配 viewport：现在的 320x90px 桌面布局在 iPhone 6.1" 屏幕需要重布局
- 触屏交互：把 hover 状态去掉，按钮加大到 44pt 最小触控区
- 加上 "Add to Home Screen" 引导

**好处**：你的 LLM 后端不变（私有部署给小范围测试用户），先验证移动端使用习惯有没有人买账。

**Phase 2（验证有需求后）：React Native 重写**

把 `backend/game.py` + `backend/stats.py` + 新的 `backend/rules/*` 翻译到 TypeScript（Python → TS 直译大约 2-3 天）。前端 UI 大部分逻辑已经在 vanilla JS 里，迁到 RN 需要的改动是：DOM API → RN 组件，这部分约 5-7 天。

总工程量 1-2 周，如果你有 RN 经验。

---

## 6. 技术取舍记录

我们这一版聊出来的几个判断，写下来供以后参考：

1. **LLM 不该消失**——它在桌面版、教练复盘、研发数据生成上仍有不可替代的作用。但它从"产品主角"位置退到"高级功能/工具"位置。
2. **规则机不是降级**——3-handed NLHE 100bb 是相对充分研究的博弈，规则机加 GTO 表能逼近商业训练软件的水平。Pluribus（CMU 6 人桌 AI）打败职业前 100 也只用了启发式 + CFR，没用 LLM。
3. **难度分档比"对手画像"更重要**——用户感知的"难"不是来自 personality 是 Nit 还是 LAG，而是来自对手是否有 bug。所以"困难档 GTO"和"困难档 LAG"差异比"简单档 LAG"和"困难档 LAG"小得多。
4. **教练复盘是真正的护城河**——对手再好其他 App 也能做，但**结构化中文教练 + 引擎算好的 ground truth**这套体验，目前没看到对标产品。这条要保留 LLM 强化，是产品差异化点。
5. **不要太早做账户系统**——付费功能可以靠"端侧解锁码 + IAP"实现，不需要服务端鉴权。等真有 1000+ 用户再上账户。

---

## 7. 风险 & 未决问题

- **赌博类 App 商店审核**：Apple/Google 都有"无真钱玩法"豁免，但描述、截图、关键词要避开 "casino / gambling / real money"。可能需要法律咨询。
- **中国大陆 App Store**：扑克类几乎一律拒绝。如果想做国内分发要走 H5/小程序。
- **GTO 解算器数据版权**：用商业 solver 跑出来的数据再分发可能侵权。要么用开源 OpenSpiel + 自己跑，要么完全靠规则机。
- **训练数据生成**：如果走端侧小模型路线 D，需要先用 LLM 模式跑几千局形成 (state, action, reasoning) 数据集，这是个独立子项目。
- **手机端隐私合规**：iOS 14+ ATT、Android 13+ Privacy Sandbox。如果完全离线就基本不用关心，一旦联网就要写隐私政策。
- **PvP 联机扩展**：当前架构假设你 vs AI。如果以后想做 PvP，对手互相不可见牌的服务端逻辑需要重新设计。

---

## 8. 下一步

如果你看完这份设计认同方向，可能的下一步顺序（不一定一次全做）：

1. 先在桌面版**写一个 Nit 简单档对手作为概念验证**（200-400 行 Python，不动现有 LLM 模式，在 personality 选择器加一个 "Nit · 离线规则版"）
2. 跑 50 手对比体验：规则机 vs LLM 版的差异在哪里
3. 写**模板教练**覆盖最高频的 5-10 种决策漏洞，看模板覆盖率到不到 60%
4. 决定要不要继续：做完 4 种 × 3 难度
5. 同步开始 PWA 优化（现有 web 直接套，工作量小）
6. PWA 跑起来后看用户数据再决定 RN 化

---

## 附录：参考资料

- Pluribus paper (Brown & Sandholm, 2019)：6-max NLHE AI 用启发式 + 抽样 CFR 击败职业
- OpenSpiel：DeepMind 开源博弈框架，含 Hold'em 解算
- PokerStars Solver Studio / GTOWizard：商业解算器，可以参考输出格式
- React Native Reanimated 3：高性能动画框架，做牌桌动画必需
- Capacitor：Web → 原生 App 套壳框架，PWA 升级到商店上架的过渡选项
