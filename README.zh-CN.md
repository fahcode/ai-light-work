# ai-light-work

[English README](README.md) · 简体中文

让 AI 时代的日常开发**更轻、更稳**。

| 插件 | 版本 | 一句话 |
|---|---|---|
| [light-work](plugins/light-work) | 0.6.16 | 按分支自动维护改动记录：AI 改代码时自动记下你要什么，像靠谱的同事一样做最小改动，改完按复杂度给你看 review 卡片；需要时手动做冲突检查和可视化报告 |

支持 **Claude Code**、**Codex** 和 **CodeBuddy Code / WorkBuddy**，共用同一份插件、核心钩子和脚本。只依赖 Python 3.8+ 和 Git。

从 0.6.9 起，插件说明和新建改动记录的字段默认使用英文。已有中文改动记录可继续使用。

助手根据对话确定 Review 和 Check 的输出语言，HTML 界面支持英语和简体中文，其他语言回退为英文界面。代码和原始证据保留原样。


---

## 为什么做这个

我的日常是这样的：一个需求一个分支，功能先用其他工具做完；之后大量时间花在**需求变更和 bugfix** 上，而且往往要沟通好几轮、修好几次。这个阶段全靠 vibe coding，于是有四个反复出现的问题：

1. **改一处坏一处**：这次改的东西，把上次（甚至最开始）定下来的行为改掉了
2. **没时间 review**：AI 写得太多、太快，逐行看代码太花时间
3. **自检要自己描述**：想让 AI 检查一遍，还得自己说清楚查什么、注意什么
4. **AI 改得太多**：顺手重构、改名、"优化"，diff 一大片，真正的改动反而被淹没

## 定位

**轻量是结果，不是目标。** 每个功能都要能对应到上面四个问题中的某一个：对应不上的不做；解决问题必需的，再复杂也要做好。比如用脚本算条目之间的冲突，这些实现起来不简单，但都是必需的。反过来，凡是会让你多操作一步、多看一屏、多维护一个文件的东西，都要先证明自己值得。

## 需求和功能对照

| 你的需求 | 由什么实现 | 状态 |
|---|---|---|
| 每天自然地记录，不用主动喊 | 会话启动时提供开发工作流规则，AI 确认要改项目后用 `lw-develop` 从记录推进到 Review | ✓ |
| 一个分支一份，多次沟通、多次修订记成一条 | 开始开发改动时按分支创建或读取记录；同一件事的续改合并成同一条的 R2、R3 | ✓ |
| 以后能查到关联改动和当时的意图 | 记录意图、约束、涉及文件和验证结果，按收尾快照回查各轮差异。需求变更用 `supersedes` 串起来 | ✓ |
| AI 用手术刀改代码，写好注释，不过度修改 | `lw-edit` | ✓ |
| 改一个问题不带出其他问题 | 改前给 AI 相关约束；`lw-edit` 查调用方；`lw-review` 逐条自检；脚本用 git grep 找出删掉却还被引用的函数和"不属于本条的改动" | ✓ |
| 和以前定下的事冲突时让我确认，但要轻 | 只在明确冲突时问一句，回个数字就行 | ✓ |
| 每次改完都有适合人看的 review，复杂的给图和关键代码 | `lw-review` 按 L0~L3 输出聊天卡片，L3 和分支审阅附证据网页 | ✓ |
| 检查时不用我描述查什么 | `lw-check` 根据记录和快照给出检查线索，包括条目之间的回退和热点 | ✓ |
| 审阅最近一次或指定条目的改动 | 手动调用 `lw-review`，可带条目编号 | ✓ |
| 合入前审阅整个分支 | `lw-review branch` 生成分支合入报告 | ✓ |
| 不用我管文件、状态、配置 | 免项目配置。每个分支一份改动记录，按需生成 HTML，Review 完成时保存收尾快照 | ✓ |
| 在 CodeBuddy 里能用 | WorkBuddy 内置的 CodeBuddy CLI 可校验并安装插件 | ⚠ 交互会话中的钩子触发待验证 |
| 排查反复修复和跨模块疑难问题 | 手动调用 `lw-systemic-fix`，先用证据找根因，再按授权实施 | ✓ |

## 设计目的

| 目的 | 怎么做到 |
|---|---|
| **零负担**：装上就用，不改变你的习惯 | 不需要初始化、配置文件或开关；你照常说话，记录、修改、出卡片都是自动的 |
| **不悄悄改掉已经定下的事** | 每次改动都记下"改完之后应该成立的行为"（约束）；AI 改某个文件前会拿到相关约束，明显冲突时先用一句话问你 |
| **人只看该看的** | 按改动的复杂度决定给你看什么：小改动一行字，大改动才给流程图、阅读顺序和风险 |
| **检查不用你描述** | 检查清单来自改动记录：有哪些约束、哪些改动碰过同一处、哪些检查实际失败 |
| **像人一样改代码** | 只改该改的、改一处不坏别处、不过度修改、写清楚为什么 |
| **结论有证据** | 脚本根据 Git diff 计算分级和约束匹配，提供引用、重叠和回退线索。助手沿实际调用路径判断影响和回归 |

## 边界：它不做什么

- **不负责从零开发新功能**：适用于功能做完之后的变更和修复阶段，新功能用你已有的工具做
- **约束来自实际需求**。最初开发阶段的行为可通过核查调用方、`lw-check branch` 和 `lw-review branch` 检查。
- **不替代测试和人工 review**：它帮你把要看的东西缩小、排好序，并且如实标出哪些没验证；最终判断还是你的
- **不保存完整对话**：改动记录只存蒸馏后的意图、约束和结论。要追溯原话，去 IDE 的会话记录里找
- **不是团队共享工具**：改动记录只在你本地（自动加进 `.git/info/exclude`），不会提交，也不会出现在 PR 里
- **不提交、不推送代码**：提交由你决定。改动和 Review 证据在开发过程中记录
- **在 Git 工作区内记录**：基准分支也适用，detached HEAD 按当前提交标识记录。非 Git 目录跳过自动流程
- **不打断你**：唯一会停下来问你的情况，是改动会推翻一条已经定下来的约束，而你没提到它

---

## 安装

三个工具都从公开的 GitHub 仓库 `fahcode/ai-light-work` 安装。宿主需要能访问 GitHub，并运行 `git` 和 Python 3.8+ 的 `python3`。当前钩子和冒烟测试使用类 POSIX shell。Windows 原生宿主和 Git Bash 的完整流程尚未实测。

### Claude Code

在 Claude Code 里依次输入：

```
/plugin marketplace add fahcode/ai-light-work
/plugin install light-work@ai-light-work
/reload-plugins
```

第一条把这个仓库加成插件市场（市场名是 `ai-light-work`），第二条从里面安装 `light-work`，第三条让当前会话加载它（也可以直接重开 Claude Code）。

不想进会话的话，在终端里执行等价的命令：

```bash
claude plugin marketplace add fahcode/ai-light-work
claude plugin install light-work@ai-light-work
```

装好后检查一下：
- 输入 `/plugin`，能看到 `light-work` 已启用
- 输入 `/lw`，补全里有 `/light-work:lw-check`、`/light-work:lw-review`
- 在 Git 工作区发起一次开发改动时，插件会创建或沿用当前分支的改动记录 `.light-work/<分支>.md`

Claude Code 的插件钩子装好就会运行，不需要额外确认。

更新到最新版：

```
/plugin marketplace update ai-light-work
```

然后重开 Claude Code。

### Codex

```bash
codex plugin marketplace add fahcode/ai-light-work
```

然后打开 Codex，输入 `/plugins`，在 `ai-light-work` 市场里安装 `light-work`。

装完开一个新会话，**输入 `/hooks`，把 light-work 的 4 个钩子设为信任**。Codex 不会运行没被信任的钩子；以后 `hooks/hooks.json` 有改动，也要重新信任一次。不信任的话技能还能用，但自动记录、改前注入约束、未收尾提醒都不会生效。

手动命令在 Codex 里用 `$light-work:lw-check`、`$light-work:lw-review` 调用（也可从 `/skills` 选择）。

更新到最新版：`codex plugin marketplace upgrade ai-light-work`，然后开新会话；如果 `/hooks` 提示钩子有变化，重新信任一次。

### CodeBuddy Code / WorkBuddy

和 Claude Code 一样，把命令里的 `claude` 换成 `codebuddy`：

```bash
codebuddy plugin marketplace add fahcode/ai-light-work
codebuddy plugin install light-work@ai-light-work
```

已通过 WorkBuddy 内置 CLI 做过插件校验和隔离安装。CodeBuddy Code / WorkBuddy 交互会话里的钩子触发仍待实测。

### 为什么不直接装到通用的 `~/.agents/skills/`

那里只能放技能，放不了钩子，而这个插件靠钩子保证流程不漏；Claude Code 目前也不读这个目录。

**装好就完了。** 助手确认要改项目时会启用开发流程，沿用当前分支的改动记录。纯问答、读代码和无关写作保持安静。

---

## 全部功能

```mermaid
flowchart LR
  U["你：空结果别报错了，<br/>改成提示换个说法"] --> R
  subgraph 自动
    R["lw-record<br/>记下你要什么"]
    E["lw-edit<br/>像靠谱的同事一样改"]
    C["lw-review<br/>自检 + review 卡片"]
    R --> E --> C
  end
  C --> V["聊天里的卡片<br/>+ 可看图的网页"]
  M["按需调用<br/>lw-check · lw-review"] -.-> L[("当前分支的改动记录")]
  R & C --> L
```

### 自动的三步（你不用做任何事）

日常由一份简短的 `lw-develop` 指引走完下面三步。改前按文件查约束，本轮已提供的相同约束正文可以复用。收尾先看实际 Git 差异的摘要，逐条核对受影响的约束，需要时再展开证据和详细报告。

**`lw-record`：先记下你要什么**
- 在 AI 动手改代码**之前**，把你的原话和意图记成改动记录里的一条
- 判断这是新需求、同一件事的续改（合并成同一条的第 2、3 轮），还是推翻了以前的需求（新开一条，用 `supersedes` 指向旧条目，旧条目不改）
- 写下"改完之后应该成立的行为"（约束）和 AI 自己做的假设

**`lw-edit`：像靠谱的同事那样改代码**
- **只改该改的**：每一行改动都要能对应到这次的需求，不顺手重构、改名、调格式
- **改一处不坏别处**：改之前看相关约束、`grep` 调用方；修 bug 要在源头修，不在症状处打补丁；不动公开签名和兼容逻辑
- **不过度**：能改一行就不改一个函数，不加用不上的参数和抽象
- **写好注释**：新增或实质修改核心逻辑时，按需写清职责、调用约定、关键流程和原因，让接手的人能读懂行为。同步修正因此失效的旧注释
- **明显冲突先问**：改动会推翻已有约束而你没提到时，一句话加编号选项，你回个数字就行
  ```
  ⚠ 这次改动和改动记录冲突，确认一下：
  C-003.1「空字符串返回 reason=empty」→ 这次会变成 reason=fail
    1 按新的改，C-003.1 作废（推荐）  2 保留，空字符串单独处理  3 这处先不动
  ```
- **改完做能覆盖受影响行为的最小验证**，把实际结果写进改动记录。同一个问题连续两次没修好，第三次动手前重新审视根因。

**`lw-review`：自检，然后给你看 review 卡片**
- 用脚本判断改动级别，提供调用线索和需要核对的约束
- 逐条核对约束：被自己带坏的当场修好；和新需求冲突的放进"待你拍板"
- 让第一次看到这次改动的人读懂**改了什么、改完会怎样、有哪些实际影响和风险**，并交代验证结果。小改动一句话也可以说清
- L2 按需附代码证据网页。L3 和分支审阅生成 `.light-work/<分支>.html`，核对范围后在聊天里给链接。网页生成失败时在聊天里交付完整审阅并说明原因。根据实际需要加图

| 级别 | 什么样的改动 | 卡片内容 |
|---|---|---|
| L0 | 单文件 ≤10 个有效改动行且无更高级信号，或仅改测试和分级时跳过的文件 | 一句话说明改动、结果和验证 |
| L1 | >10 个有效改动行，或涉及多个有效文件 | 简要结论和关键代码位置 |
| L2 | ≥50 个有效改动行、>3 个有效文件、跨两个模块、接口或配置变化、重试和缓存等关键词 | 按关键场景说明改前改后和证据，按需配图 |
| L3 | ≥200 个有效改动行、>8 个有效文件、≥3 个模块、schema 变化或路径及多行命中高敏感词 | 说明关键路径、跨模块影响和建议先看的位置 |

实际级别取命中条件中的最高级。有效改动行包含新增和删除，测试及跳过的文件不计入。

代码片段只取自真实 diff，图只画真实存在的函数。

### 什么时候用 Check 和 Review

| 场景 | 建议 |
|---|---|
| AI 刚改完，想知道改了什么、为什么改、影响哪里 | 日常编辑会自动交付 Review。之后想回看指定改动，用 `lw-review C-xxx`。 |
| 怀疑改坏了旧功能，或想确认关键场景有没有测到 | 用 `lw-check` 检查最近一条，或用 `lw-check C-xxx` 指定条目。想跨条目查回归和冲突时，可以用 `lw-check all`。小改动通常看自动 Review 就够了。 |
| 分支准备合入，想看整条分支的改动和影响 | 用 `lw-review branch` 生成带代码证据的 HTML 合入报告。如果还想重点查回归或验证缺口，可以先跑 `lw-check branch`。 |

两条命令使用同一套参数。

| 参数 | 范围 |
|---|---|
| 无 | 改动记录中最近一条 |
| `C-xxx` | 指定条目已保存的各轮改动 |
| `all` 或 `a` | 全部改动记录条目的已收尾改动 |
| `branch` 或 `b` | 相对基准分支的全部改动，包括最初开发、后续修改和工作区差异 |

例如，检查条目 C-012 时，在 Claude Code 输入 `/light-work:lw-check C-012`，在 Codex 输入 `$light-work:lw-check C-012`。查看分支合入报告时，分别用 `/light-work:lw-review branch` 和 `$light-work:lw-review branch`。

编辑流程内部按编辑前的快照核对本轮。手动调用按参数选择范围，没有收尾点的条目会提示 diff 暂不可用。

**查一行代码的来历**可以运行 `python3 ~/.light-work/lw.py why src/a.ts:42`。它显示 Git blame 的提交，历史条目已经记录该提交号时可关联当时的意图和约束。未提交的行会按文件提示候选条目。新轮次的改动用条目编号在 Check 或 Review 中回查快照。

### 排查反复出现的疑难问题

遇到下面几种情况，可以主动调用 `lw-systemic-fix`。

- 同一问题修了几次仍复发，或者修了一处，另一条路径又出错。
- 根因可能跨模块、共享状态或模型阶段，需要查清哪一环出了问题。例如上游把未来规划变成了当前任务的禁项。
- 整条链路重跑代价高，需要先用小范围对照判断该改哪里、是否值得重跑。

Codex 里输入 `$light-work:lw-systemic-fix` 或在 `/skills` 里选择。Claude Code 和 CodeBuddy Code / WorkBuddy 里输入 `/light-work:lw-systemic-fix`。

只有用户能主动启动这个技能，日常流程和其他 Light Work 技能都不会触发。默认只读，给出问题证据、修复落点和最小验证方案。明确授权实施后，沿用日常开发流程记录改动并交付 Review。回查已有改动是否引入回归或漏测时，用 `lw-check`。

### 背后的钩子

| 时机 | 插件做什么 |
|---|---|
| 会话开始 | 准备 CLI，并告诉 AI 什么时候开启开发流程 |
| 你发消息 | 结束上一条消息的钩子激活。助手确认要改项目时，用 `lw-develop` 开启或接续这一轮 |
| AI 编辑某个文件前 | 提示与文件相关的约束。本轮已出现的相同正文只补充新适用文件。会话恢复或压缩后重新提供必要正文 |
| AI 准备结束回复 | 激活的开发轮次有改动尚未收尾时，提示通过 `lw-develop` 补做 Review 并保存 checkpoint，会话正常结束。同一份改动只提示一次，等待冲突确认时跳过 |

钩子出错不会打断你正常使用 AI，但也不会一直默默失效：错误会记下来，在下一次会话开始或你发消息时，由 AI 用一句话告诉你一次。

---

## 改动记录长什么样

改动记录保存在每个分支自己的文件里：`.light-work/<分支>.md`（如 `feature/voice` → `feature-voice.md`）。每次改动意图写一条。没有执行的测试无需补报，只有影响当次验收判断时才在审阅报告里说明。

```markdown
### C-004 · 2026-11-19 · bug · open · 空结果被当成成功
- Intent: 用户："没说话也显示搜索成功" → 空识别结果要返回失败
- Constraints:
  - C-004.1 识别结果为空字符串时返回 ok:false reason=empty
  - C-004.2 网络错误仍然进入 error 态
- Assumptions: 前端用 reason 区分文案
- Root cause: 只判了 null，空字符串落到成功分支 voice.ts:2
- Files: src/search/voice.ts
- Verification: ✓ pnpm test voice → 16 passed
- Related: supersedes C-003.1
- Rounds: R1 判空；R2 用户要求网络错误保留 error 态
- Level: L1
```

| 字段 | 回答的问题 | 谁写 |
|---|---|---|
| 意图 | 用户当时到底要什么（保留原话关键词，不是 AI 的方案） | AI，改代码前 |
| 约束 | 改完之后哪些行为必须成立：以后改到这些文件都会被核对 | AI，改代码前写、改完修正 |
| 假设 | AI 没得到确认就做的决定：会出现在卡片的"待你拍板"里 | AI |
| 根因 | bug 为什么会发生（只有 bug 才有） | AI，改完 |
| 文件 | 改了哪些文件：约束靠它和代码对上 | AI |
| 提交 | 旧版历史条目中的提交号 | 兼容读取，新轮次通过收尾快照回查 |
| 验证 | 实际执行过的检查和结果。没有执行记录时填「—」 | AI，改完 |
| 关联 / 过程 | 推翻了哪条旧需求、这件事来回改了几轮（需要时才有） | AI |
| 级别 | 这次改动的复杂度 | 脚本算 |

### 和 handoff 的区别

改动记录**不是** handoff，两者解决的问题不一样：

| | handoff（如 situ2001 的 handoff-with-background、mattpocock 的 handoff） | light-work 改动记录 |
|---|---|---|
| 解决什么 | 上下文快满或换 agent 时，让新会话接着干 | 改了很多轮以后，不把之前定下的事改坏 |
| 形式 | 一份"现在进行到哪了"的快照，按需手动生成，会被更新或重写 | 新意图追加条目，同一意图可续写轮次。推翻既有约束时用 `supersedes` 指向旧条目 |
| 能回答 | 现在做到哪了、下一步做什么 | 第 3 次改动定下了什么约束、为什么这么定、后来被谁推翻了 |

助手开始或接续开发时，会查找同一意图下可续写的 `open` 条目，并按计划修改的文件读取有效约束。轮次是否完成以收尾快照为准，保存快照后条目仍可续写。需要查看已记录的验证失败、假设和近期条目时，可以用 `context` 展开交接信息。

另外借鉴了 handoff 里很好的一条原则：**代码说明"实现成了什么样"，用户的话说明"想要什么"**，两者分开记，冲突时记下来让人决定。改动记录里的 意图（想要什么）、文件和验证（实际改成什么样）、假设和关联（没确认的、被推翻的）就是按这条原则分的。

---

## 数据放在哪

```
你的业务仓库/
  .light-work/                       插件把这一路径加入 Git 的本地排除规则
    feature-voice-search.md          这个分支的改动记录（每个分支一个文件，就这一份）
    feature-voice-search.html        最近一次生成的审阅网页，自动或手动审阅均可生成
    fix-login.md                     另一个分支的改动记录
  refs/light-work/…                  本地 Git 引用，保存改动起点和收尾快照，普通分支推送不包含这些引用
```

简短 review 卡片在聊天里展示。复杂行为优先用一张图解释关键路径，再按场景对照改前与改后，把结果和证据写在一起。HTML 报告支持离线阅读、章节导航和文件筛选。正文和图中的行号链接可展开并跳到真实 diff。改动记录原文默认折叠，大文件的补丁按引用显示片段，生成产物只展示统计。

---

## 参考了哪些开源项目

原则是**适合才用**。这个场景是"后期高频小改动"，前置很重的流程一律不要。

| 项目 | 借鉴了什么 | 没借鉴什么，为什么 |
|---|---|---|
| [andrej-karpathy-skills](https://github.com/multica-ai/andrej-karpathy-skills) | `lw-edit` 的核心：只动该动的、越简单越好、先想清楚、以验证为目标 | Light Work 额外记录改动意图和验证证据 |
| [obra/superpowers](https://github.com/obra/superpowers) | 修 bug 先找根因、修 3 次还不对就停下来；没有证据不算通过 | brainstorming、写计划、强制 TDD 这一整套流程，对每天几十次的小改动太重 |
| [situ2001 handoff-with-background](https://github.com/situ2001/situ2001-plugins/blob/master/skills/handoff-with-background/SKILL.md) | 意图和实现分开记；冲突要记录下来；接手时给一份状态摘要（这里改成了自动生成） | 覆盖式的单份文档：留不下每次改动之间的约束关系 |
| [mattpocock/skills](https://github.com/mattpocock/skills) | 技能分成"模型自动调用"和"用户手动调用"两类 | grill-me（反复追问需求）：平时不打断，只在明确冲突时问一句 |
| [entireio/cli](https://github.com/entireio/cli) | 快照和代码提交分开存，工作分支保持干净 | 保存完整对话记录：太重。两者可以同时装 |
| [thedotmack/claude-mem](https://github.com/thedotmack/claude-mem) | 用钩子渐进式注入：会话开始给摘要，编辑某个文件时才给相关约束 | 向量库和托管服务：黑盒，而且有隐私顾虑 |
| [Fission-AI/OpenSpec](https://github.com/Fission-AI/OpenSpec)、ADR | 需求变了就追加，用 supersedes 表达推翻，不改旧记录 | 先写 proposal、spec、tasks：日常小改动太重 |
| CodeRabbit、puemos/lareview、adversarial-reviewer 等 review 工具 | 用流程图加关键片段讲解改动；按行数、文件数和敏感词分级 | 它们按 PR 粒度、调"审多深"；我们按每次修改、调"给人看什么形态" |

---

## 仓库结构

```
.claude-plugin/marketplace.json      插件市场清单（.codebuddy-plugin/ 下有同一份）
.agents/plugins/marketplace.json     Codex 的插件市场清单
plugins/light-work/
  .claude-plugin/plugin.json         插件清单（.codebuddy-plugin/、.codex-plugin/ 下各有一份，版本号保持一致）
  hooks/hooks.json                   4 个钩子
  scripts/lw.py                      命令入口（纯标准库）
  scripts/lw_commands.py             命令处理
  scripts/lw_git.py / lw_record.py   Git 与改动记录
  scripts/lw_analysis.py             范围分析与检查
  scripts/lw_state.py / lw_hooks.py  轮次状态与宿主钩子
  scripts/lw_install.py              模块安装
  scripts/lw_manual_skill.py         WorkBuddy 的手动技能调用拦截
  scripts/lw_report.py               离线 Review 报告渲染
  skills/lw-develop/                      自动
  skills/lw-record/  lw-edit/             详细指引
  skills/lw-review/                      自动或手动
  skills/lw-check/                       按需检查
  skills/lw-systemic-fix/               仅手动排查
docs/design.md                       数据格式、分级规则、钩子行为
tests/smoke.sh                       端到端冒烟测试
```

## 开发

```bash
bash tests/smoke.sh                                # 在临时仓库里模拟钩子和技能的完整流程
claude plugin validate ./plugins/light-work        # 校验插件结构
claude --plugin-dir ./plugins/light-work           # 不安装，直接加载本地插件试用（codebuddy 同理）
LW_DEBUG=1 python3 plugins/light-work/scripts/lw.py hook stop < input.json   # 调试单个钩子
```

改了技能或脚本后：跑 `tests/smoke.sh` → 升三份 `plugin.json` 的版本号 → 在 `CHANGELOG.md` 记一笔 → 推送到 GitHub → 按「安装」里的方法在各工具里更新。

## 已知限制

- 钩子按 Claude Code、Codex、CodeBuddy Code 的插件规范编写，冒烟测试模拟了它们的输入输出（包括 Codex 的 `apply_patch`），还需要在真实会话里观察。CodeBuddy **IDE** 是否支持插件钩子需要确认
- 改前约束提示由编辑工具触发（如 Claude 的 Edit/Write、Codex 的 apply_patch）。Shell 写入可能绕过改前提示，已开启的开发轮次仍会在收尾时通过 Git diff 检测到这些改动。
- 敏感词、接口变化和直接引用都是启发式线索。分级阈值在 `scripts/lw_commands.py` 的 `DEFAULTS` 里，引用按名字匹配，需要沿实际调用路径核对。
- `score` 默认比较最近的收尾快照和当前工作区。之后的 merge、rebase 或 pull 会进入这个范围。编辑流程会显式使用本轮起始快照，手动 Check 和 Review 用所选范围。

## 路线图

- [ ] 在真实分支上跑一周，校准 L0~L3 阈值、收尾提醒频率和冲突提问的触发率
- [ ] `/lw-check` 支持把检查结果写回条目的「验证」字段
- [ ] 可选接入 Entire CLI：在卡片里附上对应的会话链接

## License

MIT
