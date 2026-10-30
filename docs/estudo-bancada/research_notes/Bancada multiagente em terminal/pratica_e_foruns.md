# Practitioners' real-world experience running multiple AI coding agents in parallel (Claude Code, Codex, Gemini/Antigravity)

Research date: 2026-10-30. Scope: forums, practitioner blogs, official best-practice guides, 2025-2026. Every claim carries its source date. "Anecdote" = one person's report; "measured" = study or survey with a stated method. Reader context: solo developer on Ubuntu 24.04 with Claude Pro and Google AI Pro (Gemini CLI / Antigravity), personal projects, main pain is losing focus and derailing a session when stopping to fix a side error.

## Q1. What workflows do experienced practitioners describe?

### Takeaway
The workflows that keep coming up are: (a) one main "write" task you actually review, plus low-stakes side agents for research, scouting and small maintenance (Willison, Hashimoto); (b) plan first, then a fresh session or instance implements and a separate one reviews (Cherny, Klaassen, Jesse Vincent); (c) a small grid of 3-8 terminals in one checkout with atomic commits (Steinberger). Large orchestrators (Gas Town, 20+ agents) are expensive, and early hands-on reports were negative. Several respected practitioners deliberately run only one background agent.

### Cited Findings
**Simon Willison, "Embracing the parallel coding agent lifestyle" (2025-10-05)** (anecdote, widely discussed)
- He started out skeptical because "the natural bottleneck on all of this is how fast I can review the results". He says he "can only focus on reviewing and landing one significant change at a time", but many tasks "can still be fired off in parallel without adding too much cognitive overhead to my primary work." — [Simon Willison](https://simonwillison.net/2025/Oct/5/parallel-coding-agents/)
- He names four categories of parallel tasks: (1) research / proof-of-concept tasks that change nothing you keep; (2) small maintenance tasks. On deprecation warnings: "Chuck that at a bot... No need to take a break from what you're doing to resolve minor irritations like that."; (3) "carefully specified and directed actual work", because "Code that started from your own specification is a lot less effort to review"; (4) "Send out a scout", meaning a hard task given only to learn where the sticky bits are, "with no intention of actually landing its code". — [Simon Willison](https://simonwillison.net/2025/Oct/5/parallel-coding-agents/)
- His setup: multiple terminal windows running a mix of Claude Code and Codex CLI "in different directories", in YOLO mode only for tasks where prompt injection is unlikely. Riskier tasks go to asynchronous cloud agents (Codex Cloud). — [Simon Willison](https://simonwillison.net/2025/Oct/5/parallel-coding-agents/)
- He cites Jesse Vincent (2025-10-05): "an architect agent iterate[s] on a plan which is then reviewed and implemented by fresh instances of Claude Code." — [Simon Willison newsletter](https://simonw.substack.com/p/embracing-the-parallel-coding-agent), original: [Jesse Vincent](https://blog.fsck.com/2025/10/05/how-im-using-coding-agents-in-september-2025/)

**Boris Cherny (creator of Claude Code), X thread, early January 2026** (anecdote from a vendor insider. Anthropic staff are not limited by consumer plans)
- "I run 5 Claudes in parallel in my terminal. I number my tabs 1–5, and use system notifications to know when a Claude needs input." He also runs "5–10 Claudes on claude.ai/code" and starts sessions from his phone, checking in on them later. — [Gist transcript of the thread](https://gist.github.com/eldermoraes/9bc426c67410081e1881b1b5127764b5); [original X post](https://x.com/bcherny/status/2007179832300581177)
- "Most sessions start in Plan mode... go back and forth with Claude until I like its plan. From there, I switch into auto-accept edits mode and Claude can usually 1-shot it. A good plan is really important." — [Gist](https://gist.github.com/eldermoraes/9bc426c67410081e1881b1b5127764b5)
- For long tasks he uses `--permission-mode=dontAsk` or `--dangerously-skip-permissions` "in a sandbox... so Claude can cook without being blocked on me." He describes his setup as "surprisingly vanilla". — [Gist](https://gist.github.com/eldermoraes/9bc426c67410081e1881b1b5127764b5)

**Peter Steinberger, "Just Talk To It" (2025-10-14)** (anecdote, heavy user)
- "I run between 3-8 in parallel in a 3x3 terminal grid, most of them in the same folder, some experiments go in separate folders." "My agents do git atomic commits themselves." — [steipete.me](https://steipete.me/posts/just-talk-to-it)
- He rejects worktrees and branches: "Having a tree/branch per change would make this significantly slower, spawning multiple dev servers would quickly get annoying." — [steipete.me](https://steipete.me/posts/just-talk-to-it)
- He controls the "blast radius": "I can throw many small bombs at my codebase or a one 'Fat Man' and a few small ones. If you throw multiple large bombs, it'll be impossible to do isolated commits, much harder to reset." — [steipete.me](https://steipete.me/posts/just-talk-to-it)
- He uses separate panes instead of subagents: "If I wanna research sth I might do that in a separate terminal pane and paste it to another one. This gives me complete control and visibility over the context." — [steipete.me](https://steipete.me/posts/just-talk-to-it)
- He preferred Codex CLI (gpt-5-codex) over Claude Code at the time. Reasons he gave: it "reads much more files before starting work", has "~230k usable context vs claude's 156k", and "no random markdown files everywhere". — [steipete.me](https://steipete.me/posts/just-talk-to-it)

**Mitchell Hashimoto, "My AI Adoption Journey" (2026-02-05)** (anecdote, HN front page with 984 points)
- Step 3, "End-of-Day Agents": he blocks out the last 30 minutes of each day to start agents for deep research, "parallel agents attempting different vague ideas", and issue/PR triage scripted with `gh`. Payoff: a "warm start" the next morning. — [mitchellh.com](https://mitchellh.com/writing/my-ai-adoption-journey)
- Step 4, "Outsource the Slam Dunks": he filters the triage results for issues the agent "will almost certainly solve well" and runs them "in the background (one at a time, not in parallel)" while he does deep work himself. — [mitchellh.com](https://mitchellh.com/writing/my-ai-adoption-journey)
- Step 5, "Engineer the Harness": "anytime you find an agent makes a mistake, you take the time to engineer a solution such that the agent never makes that mistake again". This happens through AGENTS.md and through scripts (screenshots, filtered tests). — [mitchellh.com](https://mitchellh.com/writing/my-ai-adoption-journey)
- Step 6: "I'm not [yet?] running multiple agents, and currently don't really want to. I find having the one agent running is a good balance for me right now". He has a background agent running "10 to 20% of a normal working day." — [mitchellh.com](https://mitchellh.com/writing/my-ai-adoption-journey); HN discussion: [HN 46903558](https://news.ycombinator.com/item?id=46903558)

**Kieran Klaassen (Every / Cora), "compounding engineering" (2025-08-18, updated 2026-10-02)** (anecdote, plus a published plugin)
- Three parallel "lanes": "Left lane: Planning. A Claude instance reads issues, researches approaches, and writes detailed implementation plans." "Middle lane: ... Another Claude takes those plans and writes code, creates tests". "Right lane: Reviewing. A third Claude reviews the output against CLAUDE.md". — [Every](https://every.to/source-code/my-ai-had-already-fixed-the-code-before-i-saw-it)
- The feedback loop: "Every time you make a decision, capture it and codify it to stop the AI from making the same mistake again. CLAUDE.md becomes your taste in plain language... Keep it short, keep it alive." — [Every](https://every.to/source-code/my-ai-had-already-fixed-the-code-before-i-saw-it)
- Every's guide gives the loop as "Plan → Work → Review → Compound → Repeat" and says plan plus review "should comprise 80 percent of an engineer's time". The workflow ships as a plugin with `/ce-plan`, `/ce-work`, `/ce-code-review`, `/ce-compound` for Claude Code and Codex. — [Every guide](https://every.to/guides/compound-engineering); [GitHub plugin](https://github.com/everyinc/compound-engineering-plugin)

**Steve Yegge, Gas Town (released 2026-01-01)** (an orchestrator, plus a hands-on review)
- Yegge calls Gas Town his "Orchestrator #4". It grew out of wanting "to break agent work up into sequenced small tasks that they must check off, like a TODO list." — [Yegge, Welcome to Gas Town](https://steve-yegge.medium.com/welcome-to-gas-town-4f25ee16dd04); [Yegge, Future of Coding Agents](https://steve-yegge.medium.com/the-future-of-coding-agents-e9451a84207c)
- DoltHub review (Tim Sehn, 2026-01-15): about 20 agents, and "This whole sixty minute experience cost me about $100 in Claude tokens". Outcome: "After the first PR got merged autonomously, despite the integration tests failing, I quickly closed Gas Town... None of the PRs were good, and I ended up closing them all." He quotes Yegge's own warning: "Gas Town burns money, not gas." His verdict was mixed but positive about the orchestration itself ("It's a wild ride"). — [DoltHub](https://www.dolthub.com/blog/2026-01-15-a-day-in-gas-town/)
- A Reddit r/ClaudeCode user who ran multiple Claude Code agents for 2 weeks via worktrees reported settling at "2-3 concurrent". Only the snippet was read. — [Reddit r/ClaudeCode](https://www.reddit.com/r/ClaudeCode/comments/1qur3qq/spent_2_weeks_running_multiple_claude_code_agents/)

**Forum signals**
- A r/ClaudeAI thread asks "how are people managing 5 claude code sessions at once?", showing that Cherny's numbers are aspirational for ordinary users. Only the snippet was read. — [Reddit r/ClaudeAI](https://www.reddit.com/r/ClaudeAI/comments/1rd0met/how_are_people_managing_5_claude_code_sessions_at/)
- HN user jmtulloss (2025-10-10): "where AI agents aren't up to the task, I better just write the code. For everything else, more parallelism is good... it's very cheap to throw out the failures." He prefers Codex Cloud to "watching an agent mess with my own machine." — [HN 45489884](https://news.ycombinator.com/item?id=45489884)

### Inferences
- Across these accounts, the reliable pattern is asymmetric parallelism: one high-attention task that you review, plus N low-review side tasks (research, scouting, warnings, triage). Running N equally weighted write tasks in parallel is where reports turn negative.
- Plan-then-fresh-implementer (Cherny, Vincent, Klaassen, and Anthropic's SPEC.md advice) matters for this user because the plan file becomes the handoff document. A derailed session can be abandoned without losing the thinking.
- The reported practical ceiling for an individual (not a vendor insider) is about 2-3 concurrent write agents. Hashimoto, one of the most respected names, uses one.

### Gaps
- No primary source found for Steve Yegge's "vibe coding" book or stages, or for his exact guidance on who should use Gas Town. Only DoltHub's paraphrase "burns money, not gas" was read.
- Cherny's exact post date is inferred (early January 2026) from the X post ID and secondary coverage, not read directly on X.
- No primary practitioner write-up found that pairs Claude Code with Gemini CLI or Antigravity in daily parallel work. Most cross-vendor accounts pair Claude Code with Codex.

## Q2. What does official guidance say (Anthropic, OpenAI Codex, Google Gemini CLI/Antigravity)?

### Takeaway
Anthropic's current best-practices page (read 2026-10-30) gives concrete answers to the user's main pain: `/clear` between unrelated tasks (with a name so you can come back), `/btw` for side questions that stay out of history, `/rewind`, a fresh session after two failed corrections, one worktree per parallel task (`claude -w`), and a second session as an independent reviewer. Google's and OpenAI's docs found in this pass are mostly about quotas, not workflows.

### Cited Findings
- Anthropic says to use "/clear between unrelated tasks. It costs nothing, and it means the next task doesn't keep paying for the previous one's history. /clear oauth-migration names the session you're leaving, so you can come back to it later." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices) (read 2026-10-30)
- Anthropic: "/btw answers a quick question without adding anything to the history." "/rewind, or Esc twice on an empty prompt, opens the rewind menu, where you roll the code, the conversation, or both back to an earlier prompt." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Anthropic: "If you've corrected the same thing twice and it's still wrong, a third correction mostly adds to a conversation that already contains two failed attempts... /clear plus one new prompt that folds in what you learned works better almost every time." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Anthropic recommends `/compact` with a focus ("keep the API changes and the test commands"), but warns that on a long session it "is itself a big request, since it reads the whole conversation", which matters for quota. — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- From Anthropic's "Run sessions in parallel" section: "give each its own checkout so the edits can't collide. claude -w feature-auth starts a session in a new worktree, the desktop app runs several of these side by side, and cloud sessions run them in the cloud." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Writer/reviewer pattern: "A second session is also the easiest independent reviewer you can get. One session writes the rate limiter, another reviews @src/middleware/rateLimiter.ts without having watched it being written, and you paste the findings back into the first." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Spec handoff: "Once SPEC.md exists, start a fresh session to build from it, so the build begins with a clean context and a written definition of done." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Verification: "Give Claude something it can run that comes back pass or fail. Once it has that, it can keep going on its own and you don't have to watch." Ask for evidence, because "'All tests pass' on its own tells you very little." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- On CLAUDE.md, Anthropic warns that "every line in it takes a little of Claude's attention on every task", so it should only hold "what Claude couldn't work out from the code itself". — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Headless mode: "claude -p 'prompt' runs once and exits, which is how Claude Code ends up in CI jobs, git hooks, and shell loops." — [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- Anthropic's usage-limit guidance says tools and connectors "are token-intensive", and that "Longer conversations that trigger automatic context management consume more of your usage limit." — [Claude Help Center](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)
- Google Antigravity CLI has a `/usage` command showing "a breakdown of your usage limits and remaining requests/tokens for each supported model". — [Antigravity CLI docs](https://antigravity.google/docs/cli/commands/usage/)
- OpenAI's Codex pricing page says "Local messages and cloud chats share your plan's usage allowance. Weekly limits may also apply." A third-party guide (2026-09-29) says the Codex CLI `/status` command shows current limits and reset times. — [Codex pricing](https://chatgpt.com/codex/pricing/); [justinmckelvey.com](https://justinmckelvey.com/blog/codex-usage-limits)

### Inferences
- `/btw` (side question), naming a session on `/clear` and coming back to it, and a separate worktree session for the side error together map directly onto "stop to fix a side error without derailing". These are official, built-in mitigations, not hacks.
- The writer/reviewer pattern works even on one subscription, because the reviewer session is short and starts from a clean context.

### Gaps
- The Anthropic "common workflows" page and the OpenAI Codex / Gemini CLI workflow guides were not read in this pass. Only the best-practices page and the quota pages were fetched. Official Google or OpenAI guidance on parallel worktrees, subagents or writer/reviewer workflows remains unverified here.

## Q3. Pain points and the mitigations people report

### Takeaway
The dominant complaints are review bottleneck, attention fragmentation ("low effort mode"), bias from reading AI solutions, merge and worktree friction, and "almost right" code. The mitigations that recur: turn off notifications and check agents only at natural breaks (Hashimoto); offload side quests to a separate session instead of interrupting the main one (Willison, Anthropic, Steinberger); restart fresh with a written plan or Markdown notes instead of correcting repeatedly (Anthropic, Ronacher); keep changes small for atomic commits (Steinberger); and turn each recurring mistake into a CLAUDE.md/AGENTS.md rule or a script (Hashimoto, Klaassen).

### Cited Findings
**Focus and context switching (the user's main pain)**
- Hashimoto (2026-02-05): "Very important at this stage: turn off agent desktop notifications. Context switching is very expensive... it was my job as a human to be in control of when I interrupt the agent, not the other way around. Don't let the agent notify you. During natural breaks in your work, tab over and check on it." — [mitchellh.com](https://mitchellh.com/writing/my-ai-adoption-journey)
- This contradicts Cherny (Jan 2026), who uses "system notifications to know when a Claude needs input." — [Gist](https://gist.github.com/eldermoraes/9bc426c67410081e1881b1b5127764b5)
- HN user WhyOhWhyQ (Oct 2025): "I can't seem to get myself to focus when one of these things is running. I transition into low effort mode." — [HN 45489884](https://news.ycombinator.com/item?id=45489884)
- HN user dirck-norman (Oct 2025): agents "tend to be distracting". He adds, "engineers will criticize context switching, only to adopt it into their technical workflows because it's pitched as a technical solution". — [HN 45489884](https://news.ycombinator.com/item?id=45489884)
- Willison (2025-10-05) on side errors: send a warning or deprecation fix to a separate agent, "No need to take a break from what you're doing." — [Simon Willison](https://simonwillison.net/2025/Oct/5/parallel-coding-agents/)
- Steinberger (2025-10-14) on steering mid-task: "I just hit escape and ask 'what's the status'... Don't be afraid of stopping models mid-way, file changes are atomic and they are really good at picking up where they stopped." — [steipete.me](https://steipete.me/posts/just-talk-to-it)
- Ronacher (2025-07-30): instead of subagents he gets "better results by starting new sessions, writing thoughts to Markdown files". He warns that LLM automation "encourages mental disengagement. When you stop thinking like an engineer, quality drops." — [lucumr.pocoo.org](https://lucumr.pocoo.org/2025/7/30/things-that-didnt-work/)

**Review bottleneck and abandonment**
- HN user Areibman (Oct 2025): "I also fire off tons of parallel agents, and review is hands down the biggest bottleneck." — [HN 45489884](https://news.ycombinator.com/item?id=45489884)
- HN user extr (Oct 2025) abandoned parallel agents: "I was an early adopter to this pattern and at this point I've mostly given it up... You become biased by seeing the AI solutions and it becomes harder to catch fundamental problems you would have noticed immediately inline." — [HN 45489884](https://news.ycombinator.com/item?id=45489884)
- HN user grim_io (Oct 2025): "I'm not convinced there is any hope for a productive, long-term, burnout-free parallel agent workflow. Not while they need even the slightest amount of supervision/review." — [HN 45489884](https://news.ycombinator.com/item?id=45489884)
- HN user munk-a (Oct 2025): "I can trust nothing and have to verify every assumption and that introduces a massive overhead." — [HN 45489884](https://news.ycombinator.com/item?id=45489884)

**Merge conflicts and worktrees**
- HN user babyshake (Oct 2025): "being stuck in merge hell. Even a minute or two needing to deal with that could negate the benefits." — [HN 45489884](https://news.ycombinator.com/item?id=45489884)
- HN user CBLT (Oct 2025): "Git worktrees are global mutable state; all containers on your laptop are contending on the same git database." He uses shallow checkouts per LXC container instead. — [HN 45489884](https://news.ycombinator.com/item?id=45489884)
- Steinberger avoids worktrees altogether (same folder, atomic commits, small blast radius). Anthropic recommends one worktree per parallel task. These are opposing official and practitioner positions. — [steipete.me](https://steipete.me/posts/just-talk-to-it); [Claude Code best practices](https://code.claude.com/docs/en/best-practices)
- HN user lugu (Oct 2025) uses tmux with multiple sessions ("Ctrl-b S" to browse sessions) to manage panes on a terminal-only setup. — [HN 45489884](https://news.ycombinator.com/item?id=45489884)

**What practitioners abandoned**
- Ronacher (2025-07-30) dropped most custom slash commands (`/fix-bug`, `/commit`, `/add-tests`, `/next-todo`) for plain prompts and speech-to-text, and saw no gains from hooks. On print mode (`claude -p`): "Print mode is slow and difficult to debug." On subagents: "Tasks that don't parallelize well — especially those mixing reads and writes — create chaos. Outside of investigative tasks, I don't get good results." — [lucumr.pocoo.org](https://lucumr.pocoo.org/2025/7/30/things-that-didnt-work/)
- Steinberger (2025-10-14) dropped subagents and most MCP servers ("Almost all MCPs really should be clis"), as well as RAG and worktrees. — [steipete.me](https://steipete.me/posts/just-talk-to-it); echoed by [Justin Searls](https://justin.searls.co/links/2025-10-15-good-coding-agent-advice/)
- Hashimoto (2026-02-05) dropped chat UIs for coding ("far less efficient than me doing the work myself") and dropped agent notifications. — [mitchellh.com](https://mitchellh.com/writing/my-ai-adoption-journey)
- DoltHub (2026-01-15) closed Gas Town after one hour, once a PR auto-merged with failing integration tests. — [DoltHub](https://www.dolthub.com/blog/2026-01-15-a-day-in-gas-town/)

**"Almost right" code (survey)**
- In the Stack Overflow 2025 survey, 66% cite "AI solutions that are almost right, but not quite" and 45.2% say "Debugging AI-generated code is more time-consuming". — [SO Survey 2025](https://survey.stackoverflow.co/2025/). Stack Overflow's own blog reverses the two numbers (45% top frustration, 66% spending more time fixing). — [Stack Overflow blog](https://stackoverflow.blog/2025/12/29/developers-remain-willing-but-reluctant-to-use-ai-the-2025-developer-survey-results-are-here/). Treat the survey page as authoritative.

### Inferences
- For a solo developer whose main pain is derailing on side errors, the strongest-supported recipe is: keep one main session; send any side error to a second session or worktree (or `/btw` if it is only a question); do not let either session notify you mid-flow; and write a short handoff file (plan or SPEC.md) before switching so a fresh session can resume.
- Notifications split the experts: Cherny wants them, Hashimoto turns them off. The factor that seems to decide it is whether the human is doing deep work in parallel (Hashimoto) or acting purely as a dispatcher (Cherny).
- Ronacher's "mixing reads and writes create chaos" and Steinberger's "blast radius" point to the same rule: parallelize reads (research, review, scouting) freely, and parallelize writes only when they touch disjoint files.

### Gaps
- No reports found about notification tooling on Linux (e.g. `notify-send` via Claude Code hooks). Cherny's linked docs are for iTerm2 on macOS.
- No primary data found on how often merge conflicts actually happen with parallel worktrees. Only anecdotes.
- No source found that quantifies the cost of a "derailed session". It is widely described but not measured.

## Q4. Quota and cost: how usage windows work and how people manage them across vendors

### Takeaway
Claude Pro uses a 5-hour window that starts at your first message, plus a weekly limit that resets at a fixed per-account time. Both are shared across claude.ai, Claude Code and Desktop, so parallel sessions drain the same bucket. Google AI Pro's Antigravity quota refreshes every 5 hours until a weekly cap is reached, and you can choose whether paid AI credits are spent automatically. Gemini CLI on Google AI Pro is documented at 1,500 requests/day. Codex on ChatGPT Plus uses a 5-hour allowance plus possible weekly limits. The user does not currently have a Codex plan. Heavy parallel users pay far more than Pro tiers: Steinberger about $1k/month across 5 subscriptions; one hour of Gas Town about $100 in tokens.

### Cited Findings
**Claude (Anthropic)**
- "The five-hour limit controls how much you can use Claude within a five-hour period. The period starts when you send your first message, and your limit resets in full five hours later." — [Claude Help Center](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work) (read 2026-10-30)
- "Weekly limits apply across all models, and some plans also have a separate weekly limit for Fable. Weekly limits reset at a fixed time each week that is assigned to your account." — [Claude Help Center](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)
- "your usage of all different Claude product surfaces (claude.ai, Claude Code, Claude Desktop) counts towards the same usage limit." — [Claude Help Center](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work)
- Usage depends on "the length and complexity of your conversations, the features you use, which Claude model you're chatting with, and the effort level you've selected." You can view progress in Settings > Usage. With usage credits enabled, "your work continues on usage credits instead of stopping." — [Claude Help Center](https://support.claude.com/en/articles/11647753-how-do-usage-and-length-limits-work); [Usage limit best practices](https://support.claude.com/en/articles/9797557-usage-limit-best-practices)
- A third-party estimate (TrueFoundry, 2026) puts Max 5x ($100/mo) at about 50-225 prompts per 5-hour window. This is not an official figure. — [TrueFoundry](https://www.truefoundry.com/blog/claude-code-limits-explained)
- Reddit users in r/claude describe the window the same way: "a 5 hour window that starts with your first prompt. Weekly is the same thing, just week long." Some threads complain that Pro weekly limits are too tight. — [Reddit r/claude](https://www.reddit.com/r/claude/comments/1rij1eb/how_do_usage_limits_work_on_claude_pro_plan/)

**Google (Antigravity, Gemini CLI)**
- Antigravity, Google AI Pro: "A high, generous quota, refreshed every five hours until the weekly limit is reached" and "A higher weekly rate limit". Ultra: "The highest, most generous quota... The highest weekly rate limits" and "Access to third-party models". Non-subscribers: "A meaningful quota, refreshed weekly". — [Antigravity Plans docs](https://antigravity.google/docs/plans/) (read 2026-10-30)
- Overage: "Users on Google AI Pro or Ultra plans can use purchased AI credits... for additional overage usage above the baseline quota." An "AI Credit Overages" setting can be **Never** (wait for refresh) or **Always** (switch to credits automatically). — [Antigravity Plans docs](https://antigravity.google/docs/plans/)
- Google AI Developers Forum post (2026-03-09): the 7-day baseline is a "weekly hard cap. If you hit this weekly limit, the system overrides your 5-hour refresh and locks you out until the start of the next 7-day period." — [discuss.ai.google.dev](https://discuss.ai.google.dev/t/navigating-antigravity-pro-quota-limits/130212)
- In r/google_antigravity, a Pro user reported that Google "started giving weekly limits to anthropic models" inside Antigravity (snippet only, early 2026). — [Reddit](https://www.reddit.com/r/google_antigravity/comments/1qvjn4v/google_has_started_giving_weekly_limits_to_gemini/). The official plans page lists third-party model access explicitly only under Ultra. Whether Pro still includes Claude models in Antigravity is unclear from the docs read.
- Gemini CLI: Google AI Pro gets "1,500 requests" per user per day. — [Gemini CLI quotas](https://geminicli.com/docs/resources/quota-and-pricing/)

**OpenAI (Codex)**
- "Local messages and cloud chats share your plan's usage allowance. Weekly limits may also apply." Plus gets "Expanded Codex usage". — [Codex pricing](https://chatgpt.com/codex/pricing/)
- A third-party summary (2026-09-29) says OpenAI publishes ranges, not fixed numbers: Plus gets about 15-150 GPT-6 Sol local messages per 5 hours, and Pro "currently has no five-hour limit". Fast mode draws usage at 2.5x, and "the meter counts tokens, not messages". — [justinmckelvey.com](https://justinmckelvey.com/blog/codex-usage-limits) (secondary, not verified against OpenAI's page)
- OpenAI community complaint (May 2026): the "5 hours" allowance "can be exhausted in about one hour, or after only a few tasks" on a serious repository. — [community.openai.com](https://community.openai.com/t/codex-5-hours-usage-limit-feels-misleading-and-unacceptable-for-paid-users/1380988)

**What heavy users actually spend**
- Steinberger (2025-10-14): "I currently have 4 OpenAI subs and 1 Anthropic sub, so my overall costs are around 1k/month for basically unlimited tokens." — [steipete.me](https://steipete.me/posts/just-talk-to-it)
- DoltHub on Gas Town (2026-01-15): "sixty minute experience cost me about $100 in Claude tokens". — [DoltHub](https://www.dolthub.com/blog/2026-01-15-a-day-in-gas-town/)
- In the Stack Overflow 2025 survey, 25.4% strongly agree and 27.9% somewhat agree that "The cost of using certain AI agent platforms is a barrier." — [SO Survey 2025 AI](https://survey.stackoverflow.co/2025/ai)

**Tracking tools**
- ccusage is "A fast local CLI for tracking tokens and estimated costs across Claude Code, Codex, OpenCode, Amp, Droid, Codebuff". `ccusage blocks` groups usage "by 5-hour billing windows" with projected totals. Its docs mark live monitoring (`blocks --live`) as removed. — [ccusage.com](https://ccusage.com/); [ccusage blocks](https://ccusage.com/guide/blocks-reports)
- Claude-Code-Usage-Monitor installs with `pip install claude-monitor` and offers realtime, daily and monthly views plus a `--plan` option (e.g. `max20`). — [GitHub](https://github.com/Maciek-roboblog/Claude-Code-Usage-Monitor); [Shipyard guide](https://shipyard.build/blog/claude-code-track-usage/)
- Vendor-native meters: Claude's Settings > Usage; Antigravity CLI `/usage`; Codex CLI `/status` (the last per the secondary source). — [Claude Help Center](https://support.claude.com/en/articles/9797557-usage-limit-best-practices); [Antigravity /usage](https://antigravity.google/docs/cli/commands/usage/); [justinmckelvey.com](https://justinmckelvey.com/blog/codex-usage-limits)

### Inferences
- On Claude Pro, running parallel sessions does not add capacity. It spends the shared 5-hour window faster, because all surfaces count against one limit. The Cherny-style 5+10 setup does not translate to a Pro plan.
- With Claude Pro plus Google AI Pro, a natural split is: Claude for the main write session; Gemini CLI or Antigravity (separate quota, 5-hour refresh plus weekly cap, 1,500 CLI requests/day) for side quests, research, scouting and second-opinion review. This doubles the effective budget without paying more. Set Antigravity overage to "Never" to avoid surprise charges.
- ccusage and claude-monitor estimate from local logs. Claude's official Settings > Usage page is the source of truth for the actual Pro limits.
- Cost blowups in the sources all come from many autonomous agents (Gas Town) or from multi-subscription power use. A solo developer on two Pro plans is better served by fewer, better-specified tasks.

### Gaps
- Anthropic does not publish numeric Pro limits (messages or tokens per window). Only third-party estimates exist, and none for Pro was found in this pass.
- No official numeric Antigravity Pro quota was found, and it is unclear whether Claude models remain available to Pro users in Antigravity as of 2026-10.
- No first-hand report found of a solo developer systematically switching vendor when one hits a limit (e.g. Claude → Gemini CLI). The practice is implied but not documented with detail.

## Q5. Evidence of measurable gains or losses

### Takeaway
The best controlled evidence (METR RCT, early 2025) found experienced open-source developers were 19% slower with AI while believing they were about 20% faster. METR's late-2025 follow-up still points to a slowdown or a null effect (-18% and -4%, with wide confidence intervals), but METR now says the design is biased by selection effects and cannot reliably time developers who run several agents at once. Surveys show high adoption, falling trust, and self-reported (not measured) productivity gains. No rigorous measurement of parallel-agent workflows specifically was found.

### Cited Findings
- METR RCT (published 2025-07-10, data Feb-Jun 2025): "When developers are allowed to use AI tools, they take 19% longer to complete issues". "After the study, developers estimated that they were sped up by 20% on average." — [METR 2025](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/). The original confidence interval was +2% to +39% slower. — [METR 2026 update](https://metr.org/blog/2026-02-24-uplift-update/)
- METR follow-up (published 2026-02-24, study started August 2025, 57 developers, 143 repos, 800+ tasks): "For the subset of the original developers... we now estimate a speedup of -18% with a confidence interval between -38% and +9%. Among newly-recruited developers the estimated speedup is -4%, with a confidence interval between -15% and +9%." — [METR 2026 update](https://metr.org/blog/2026-02-24-uplift-update/)
- METR explains why it is changing the design: "a significant increase in developers choosing not to participate in the study because they do not wish to work without AI, which likely biases downwards our estimate". "30% to 50% of developers told us that they were choosing not to submit some tasks because they did not want to do them without AI." Pay dropped from $150/hr to $50/hr. — [METR 2026 update](https://metr.org/blog/2026-02-24-uplift-update/)
- METR on parallel agents specifically: "our measurements of time-spent on each task are unreliable for the fraction of developers who use multiple AI agents concurrently." Some developers "would often work an unrelated task while waiting for the agent to complete its work." — [METR 2026 update](https://metr.org/blog/2026-02-24-uplift-update/)
- Stack Overflow 2025 survey (49,000+ respondents, published July 2025): 84% use or plan to use AI tools (up from 76%); 51% of professionals use them daily; 46% distrust AI accuracy vs 33% who trust it; positive sentiment fell. — [SO Survey 2025](https://survey.stackoverflow.co/2025/); [SO press release](https://stackoverflow.co/company/press/archive/stack-overflow-2025-developer-survey/). The SO blog gives trust as "just 29%" (down from 40%), which conflicts with the 33% on the survey page (3.1% highly + 29.6% somewhat). — [SO blog](https://stackoverflow.blog/2025/12/29/developers-remain-willing-but-reluctant-to-use-ai-the-2025-developer-survey-results-are-here/)
- Agent adoption in the same survey: 14.1% use AI agents daily at work, 9% weekly, 7.8% monthly; 37.9% "don't plan to". Among agent users, 69% agree agents increased productivity and about 70% agree they reduced time on specific tasks, but only 17% agree they improved team collaboration. These are self-reports, which the METR result shows can diverge from measured time. — [SO Survey 2025 AI](https://survey.stackoverflow.co/2025/ai)
- Anecdotal self-assessment: Hashimoto says step 2 made agents feel "no slower than doing it myself (but I still didn't feel it was any faster, since I was mostly babysitting an agent)", and only by step 4 was he "firmly in the 'no way I can go back' territory". — [mitchellh.com](https://mitchellh.com/writing/my-ai-adoption-journey)
- Secondary commentary (Andrew Wegner, 2026) argues that the follow-up's -18% for returning developers "against the original 19%" means the slowdown "held up". — [andrewwegner.com](https://andrewwegner.com/metr-ai-productivity-study-update.html). METR itself frames the new numbers as likely biased downward and says the design needs to change. These are differing interpretations.

### Inferences
- The perception gap (feeling about 20% faster while measured 19% slower) suggests a solo developer should measure their own throughput (e.g. tasks closed per day, rework rate) instead of trusting how productive parallel agents feel.
- METR's note that multi-agent timing is unreliable means there is currently no rigorous evidence either way for the parallel-agent lifestyle. Claims of large multipliers are anecdotal.
- The survey's split (personal gains acknowledged, trust falling, "almost right" code the top complaint) fits the practitioner consensus that review and verification, not generation, is the binding constraint.

### Gaps
- The Stack Overflow 2026 developer survey was not checked in this pass. It may exist with newer agent data.
- No company-level controlled study of parallel or multi-agent workflows (as opposed to single-assistant use) was found.
- METR's redesigned study results (post-February 2026), if published, were not found in this pass.
