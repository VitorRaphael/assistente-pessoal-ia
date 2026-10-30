# Science of LLM Multi-Agent Systems for a Human-Supervised 4-Role Workbench (Research, Editing, Detours/bug-fixes, Review)

Evidence tags used below: **[PR]** peer-reviewed venue; **[PP]** preprint (arXiv) without a confirmed venue; **[VB]** vendor engineering blog or official docs (non-peer-reviewed, but first-hand data); **[PB]** practitioner blog/opinion (anecdotal); **[BK]** book. **(NRV)** = number or detail recalled from the paper's abstract/body but *not re-verified in this research session*; verify before quoting it as exact. Everything without (NRV) was checked against the cited page during this session (2026-10-30).

## 1. Role specialization and SOPs (MetaGPT, ChatDev, AutoGen, CAMEL, AgentVerse, Magentic-One): which roles and structures helped, and by how much?

### Takeaway
Roles help when they write down a workflow (an SOP): structured documents passed between stages, a clear rule for who may declare the work finished, and an executable check. Measured gains are modest, from a few points up to about 15 points on specific benchmarks, and much of that comes from the verification step rather than from the persona itself. An independent audit (MAST) found that these same frameworks still fail 41–87% of the time on their own target tasks.

### Cited Findings
- **MetaGPT** [PR, ICLR 2024] writes human SOPs into prompts. Roles such as product manager, architect, engineer and QA hand each other *structured documents* (PRDs, design docs, interface specs) through a shared publish/subscribe message pool, instead of free-form chat. Reported Pass@1: HumanEval 85.9% and MBPP 87.7% (NRV). In the ablation, the executable-feedback loop alone added about +4.2 points on HumanEval and +5.4 on MBPP (NRV) — [MetaGPT, arXiv 2308.00352](https://arxiv.org/abs/2308.00352)
- **ChatDev** [PR, ACL 2024] runs a waterfall "chat chain" of phases (design → coding → testing → documentation). Each phase is a two-role dialogue, such as CTO↔programmer, programmer↔reviewer or tester↔programmer. It also uses "communicative dehallucination": the assistant asks for missing specifics before it answers — [ChatDev, arXiv 2307.07924](https://arxiv.org/abs/2307.07924)
- **CAMEL** [PR, NeurIPS 2023] pairs two role-playing agents set up with "inception prompting". The paper documents recurring failures that needed explicit termination rules: *role flipping*, the assistant repeating the instructions, "flake" (non-committal) replies, and infinite message loops — [CAMEL, arXiv 2303.17760](https://arxiv.org/abs/2303.17760)
- **AgentVerse** [PR, ICLR 2024] recruits experts dynamically and compares a "horizontal" (democratic) structure with a "vertical" one (one solver plus reviewers). It reports emergent *volunteer*, *conformity* and *destructive* behaviours among agents — [AgentVerse, arXiv 2308.10848](https://arxiv.org/abs/2308.10848)
- **AutoGen** [PR, COLM 2024] is a general "conversable agent" framework. Its canonical pattern is an assistant agent plus a user-proxy agent that executes code, with configurable human-in-the-loop modes — [AutoGen, arXiv 2308.08155](https://arxiv.org/abs/2308.08155)
- **Magentic-One** [PP, Microsoft Research, Nov 2024] uses an Orchestrator plus four specialists (WebSurfer, FileSurfer, Coder, ComputerTerminal).
  - An outer loop keeps a **Task Ledger** of facts, guesses and the plan. An inner loop keeps a **Progress Ledger** of current progress and who is assigned what.
  - If progress stalls for more than 2 steps, the Orchestrator rewrites the Task Ledger and replans.
  - Microsoft calls it "statistically competitive" with SOTA on GAIA, AssistantBench and WebArena — [Microsoft Research](https://www.microsoft.com/en-us/research/articles/magentic-one-a-generalist-multi-agent-system-for-solving-complex-tasks/)
  - Headline scores: about 38% GAIA, 32.8% WebArena, 27.7% AssistantBench. These come from a secondary summary consistent with the paper's Table 1 (NRV) — [gopenai summary](https://blog.gopenai.com/dissecting-magentic-one-a-modular-multi-agent-system-for-autonomous-complex-task-execution-c1b6df2dc749)
  - On WebArena the score fell from 35.1% on the validation set (used for debugging) to 30.5% on the test set, which the authors read as mild overfitting — [Magentic-One, arXiv 2411.04468](https://arxiv.org/html/2411.04468v1)
- **AgentCoder** [PP, 2023] uses three roles: programmer, *test designer* and test executor. The test designer writes tests without seeing the generated code. Reported with GPT-4: HumanEval 96.3% and MBPP 91.8%, using fewer tokens than MetaGPT/ChatDev (NRV) — [AgentCoder, arXiv 2312.13010](https://arxiv.org/abs/2312.13010)
- **The MAST audit measured how often these frameworks fail on their own tasks** [arXiv v3, Oct 2025]:

  | Framework | Benchmark | Failure rate |
  |---|---|---|
  | MetaGPT | ProgramDev | 60.0% |
  | ChatDev | ProgramDev | 66.7% |
  | HyperAgent | SWE-Bench Lite | 74.7% |
  | AppWorld | Test-C | 86.7% |
  | AG2 | OlympiadBench | 41.0% |
  | Magentic-One | GAIA | 62.0% |

  — [MAST PDF, arXiv 2503.13657](https://arxiv.org/pdf/2503.13657)
- **MAST intervention case studies show what role and structure changes are worth:**
  - *ChatDev:* role prompts that enforce hierarchy (only senior roles may close a conversation) plus a verifier focused on edge cases raised ProgramDev from 25.0% to 34.4%. Changing the topology from a DAG to a *cycle that ends only when the CTO confirms every review is satisfied* raised it to 40.6%. On HumanEval the same steps went 89.6% → 90.3% → 91.5%.
  - *AG2/MathChat with GPT-4:* a structured prompt with a dedicated verification section went from 84.75% to 89.75%. A new Solver/Coder/Verifier topology, where only the Verifier may terminate, reached 85.50%.
  - *AG2/MathChat with GPT-4o:* 84.25% → 89.00% (prompt) and 88.83% (topology).

  — [MAST PDF](https://arxiv.org/pdf/2503.13657)
- **Simpler structures can win.**
  - *Agentless* [PP 2024; NRV for venue] is a fixed localization → repair → validation pipeline with no autonomous agent loop. It scored 27.33% on SWE-bench Lite at $0.34 per issue, at the time the best result and lowest cost among open-source agents — [Agentless, arXiv 2407.01489](https://arxiv.org/abs/2407.01489)
  - *"AI Agents That Matter"* [PP 2024] shows that simple baselines (retries, escalation) matched complex SOTA agents on HumanEval at much lower cost, and argues that cost and accuracy must be evaluated together — [Kapoor et al., arXiv 2407.01502](https://arxiv.org/abs/2407.01502)

### Inferences
- The parts that carry over to the workbench are: (a) **an SOP with structured handoff artifacts** (MetaGPT-style documents, not chat transcripts); (b) **termination authority held by the reviewer** (in MAST's ChatDev and AG2 fixes, only the verifier or CTO could close); (c) **executable checks** (MetaGPT's executable feedback, AgentCoder's independent tests). A label like "you are the Researcher" is not where the measured gains come from.
- Expect gains in the single digits up to about 15 points from better structure, not multiples. Even improved systems in MAST still fail most ProgramDev tasks (59% failure after the best intervention).
- AgentCoder suggests the Review role should design or run its checks *independently* of the Editing agent's reasoning, so it does not inherit the editor's assumptions.
- Magentic-One's ledgers map directly onto a workbench "state file": facts and decisions, the plan, and per-agent progress, plus a stall counter that triggers a replan or escalation to the human.

### Gaps
- No study was found that tests exactly a Research / Editing / Bug-fix / Review split working on one shared project file.
- ChatDev's own cost/time figures and MetaGPT's SoftwareDev executability scores were not re-verified in this session.

## 2. Failure taxonomies: "Why Do Multi-Agent LLM Systems Fail?" (MAST, 2025) and follow-ups

### Takeaway
Most multi-agent failures are system-design or specification problems (about 44%) and breakdowns between agents (about 32%). Verification gaps account for about 24%. The authors argue these are organizational-design problems that better base models alone will not fix. Prompt and topology fixes help by about 5–15 points but leave most failures in place. Even working out *which agent caused* a failure is hard for automated tools.

### Cited Findings
- **MAST dataset and method** (Cemri, Pan, Yang, … Zaharia, Gonzalez, Stoica; UC Berkeley; arXiv v1 Mar 2025, v3 Oct 26 2025; venue not confirmed in this session) — [arXiv abstract](https://arxiv.org/abs/2503.13657)
  - MAST-Data has 1,600+ annotated traces from 7 MAS frameworks.
  - The taxonomy was built from 150 traces, with expert-annotator agreement κ = 0.88.
  - It has 14 failure modes in 3 categories: system design/specification, inter-agent misalignment, and task verification.
- **Category shares in v3:** system design 44.2%, inter-agent misalignment 32.3%, task verification 23.5% — [MAST PDF](https://arxiv.org/pdf/2503.13657). The earlier v1 reported roughly 41.8% / 36.9% / 21.3% (NRV). Versions differ because the dataset grew.
- **Frequency of each failure mode (v3)** — [MAST PDF](https://arxiv.org/pdf/2503.13657)
  - *System design/specification:*
    - FM-1.3 Step repetition: **15.7%**
    - FM-1.5 Unaware of termination conditions: **12.4%**
    - FM-1.1 Disobey task specification: **11.8%**
    - FM-1.4 Loss of conversation history: 2.8%
    - FM-1.2 Disobey role specification: 1.5%
  - *Inter-agent misalignment:*
    - FM-2.6 Reasoning–action mismatch: **13.2%**
    - FM-2.3 Task derailment: 7.4%
    - FM-2.2 Failure to ask for clarification: 6.8%
    - FM-2.1 Conversation reset: 2.2%
    - FM-2.5 Ignoring another agent's input: 1.9%
    - FM-2.4 Information withholding: 0.8%
  - *Task verification:*
    - FM-3.3 Incorrect verification: **9.1%**
    - FM-3.2 No or incomplete verification: **8.2%**
    - FM-3.1 Premature termination: 6.2%
- **Their LLM-as-judge annotator** (few-shot) reached accuracy 0.94, F1 0.80 and κ 0.77 against humans. Without few-shot examples: accuracy 0.89, κ 0.58 — [MAST PDF](https://arxiv.org/pdf/2503.13657)
- **On verification:** many verifier agents ran only superficial checks, such as "does it compile?" or "are there leftover TODO comments?", even when prompted to verify thoroughly. The authors recommend multi-level verification that covers both low-level correctness and the high-level goal — [MAST PDF](https://arxiv.org/pdf/2503.13657)
- **On root cause:** the authors say many failures come from organizational design and coordination, not from the limits of individual agents, and that better base models will be insufficient without redesigning the system's structure — [MAST PDF](https://arxiv.org/pdf/2503.13657)
- **Failure attribution is hard.** The Who&When benchmark [PR, ICML 2025] found the best automated method identified the responsible agent 53.5% of the time, and the decisive failing step only 14.2% of the time (NRV) — [Zhang et al., arXiv 2505.00212](https://arxiv.org/abs/2505.00212)
- **Failure modes in Anthropic's production research system** [VB, June 13 2025] included:
  - spawning 50 subagents for simple queries;
  - searching endlessly for sources that do not exist;
  - agents *distracting each other with excessive updates*;
  - duplicated work and gaps;
  - continuing after enough results were found;
  - preferring SEO content farms over authoritative sources.

  Their fix was a delegation contract for every subagent: an objective, an output format, tool/source guidance and clear task boundaries, plus effort-scaling rules written into the prompt — [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system)
- **Errors amplify more when agents are uncoordinated.** In Google Research / DeepMind / MIT's controlled study, independent (uncoordinated) multi-agent systems amplified errors up to **17.2×**, against **4.4×** for centralized (orchestrated) systems — [Google Research blog, Jan 28 2026](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/)
- **Social failure modes:** CAMEL (role flipping, loops) — [arXiv 2303.17760](https://arxiv.org/abs/2303.17760); AgentVerse (conformity, destructive behaviour) — [arXiv 2308.10848](https://arxiv.org/abs/2308.10848)

### Inferences
Each high-frequency MAST mode maps to a workbench rule:
- **FM-1.1/1.2 (spec and role violations):** give each role a written contract covering which files or sections it may touch, its expected output format, and what it must *not* do (for example, Research never edits the project file).
- **FM-1.3 step repetition (15.7%) and FM-1.5 unaware of termination (12.4%):** write explicit "done" criteria per task. Add a stall counter in the Magentic-One style (no progress in N steps → stop and escalate to the human).
- **FM-2.2 failure to ask for clarification (6.8%):** give agents a channel to post questions to a human queue instead of guessing.
- **FM-2.6 reasoning–action mismatch (13.2%):** Review compares the *diff* against the agent's stated plan, not just the agent's summary.
- **FM-3.x verification (23.5% together):** Review must run checks (tests, linters, app smoke tests), not only read code, and only Review (or the human) may mark a task done.
- Because automated attribution is weak (about 14% at step level), keep an append-only, timestamped log per agent so the human can trace who changed what.

### Gaps
- No failure data was found that is specific to a "detours / bug-fix" side-agent role, or to several agents editing one shared file.
- MAST traces mostly use 2024-era models (GPT-4, Claude 3, Qwen2.5, CodeLlama). How the distribution shifts with 2026 frontier models is not measured.

## 3. Single agent vs. multi-agent: when does multi-agent beat a strong single agent?

### Takeaway
Multi-agent wins on breadth-first, parallelizable, read-heavy work such as research, especially when it is allowed to spend far more tokens. Anthropic's reported gain is +90%, but token usage alone explains 80% of performance variance. Under matched budgets, and on sequential, write-heavy, tightly coupled work (most coding, and anything where several agents touch one file), a single strong agent matches or beats multi-agent systems; Google measured drops of 39–70% on sequential planning. Debate-style "discussion" adds little beyond majority voting.

### Cited Findings
- **Anthropic, "How we built our multi-agent research system"** [VB, June 13 2025] — [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system)
  - A Claude Opus 4 lead with Claude Sonnet 4 subagents beat single-agent Opus 4 by **90.2%** on Anthropic's internal research eval.
  - On BrowseComp, three factors explained **95%** of performance variance, and **token usage alone explained 80%**. The other two were number of tool calls and model choice.
  - Agents use about **4×** the tokens of chat; multi-agent systems use about **15×**.
  - Parallel tool calling cut research time by up to **90%** on complex queries.
  - Better tool descriptions written by a tool-testing agent cut task completion time by **40%**.
  - Multi-agent is a poor fit where all agents must share the same context or have many dependencies on each other. Anthropic says most coding tasks have fewer truly parallelizable parts than research, and that agents are not yet good at coordinating and delegating in real time.
- **Cognition (Walden Yan), "Don't Build Multi-Agents"** [VB/opinion, June 12 2025] — [Cognition](https://cognition.ai/blog/dont-build-multi-agents)
  - Principle 1: share context, meaning *full agent traces*, not just individual messages.
  - Principle 2: actions carry implicit decisions, and conflicting decisions produce bad results. Example: two subagents asked to build parts of a Flappy Bird clone produce a background and a bird in incompatible styles.
  - Recommendation: a single-threaded linear agent. For very long tasks, add a dedicated context-compression model that keeps key details, events and decisions.
  - As of June 2025, Claude Code's subtask agent was used mostly to *answer questions*, not to write code in parallel. Its benefit was keeping investigative work out of the main agent's history.
- **Google Research / DeepMind / MIT, "Towards a science of scaling agent systems"** [VB blog Jan 28 2026; PP arXiv 2512.08296] — [Google Research blog](https://research.google/blog/towards-a-science-of-scaling-agent-systems-when-and-why-agent-systems-work/)
  - Setup: one single-agent system versus four multi-agent variants (independent, centralized, decentralized, hybrid). The blog reports 180 configurations on 4 benchmarks; the latest arXiv abstract reports 260 configurations on 6 benchmarks across 3 LLM families ([arXiv](https://arxiv.org/abs/2512.08296)). The numbers differ between versions.
  - Multi-agent gained **+80.9%** on a parallelizable task (Finance-Agent, centralized coordination) and lost **39–70%** on a sequential task (PlanCraft).
  - Coordination overhead rises disproportionately as the number of tools grows, for example a coding agent with 16+ tools.
  - Their predictive model chose the best architecture for **87%** of unseen task configurations (R² = 0.513).
  - Compute budgets were matched, reportedly about 4,800 reasoning tokens per trial on average. This detail comes from a Hacker News quote of the paper (secondary) — [HN](https://news.ycombinator.com/item?id=46847958)
  - The paper also reports a "capability saturation" effect: once the single-agent baseline exceeds roughly 45%, coordination yields diminishing or negative returns (NRV) — [arXiv 2512.08296](https://arxiv.org/abs/2512.08296)
- **Debate versus voting.** *Debate or Vote* [PR, NeurIPS 2025] tested seven NLP benchmarks and found that **majority voting alone accounts for most of the gains attributed to multi-agent debate**. In most cases voting without any debate matched debate. The theory models debate as a martingale, meaning debate by itself does not raise expected correctness — [Choi, Zhu, Li, arXiv 2508.17536](https://arxiv.org/abs/2508.17536); [NeurIPS 2025](https://neurips.cc/virtual/2025/poster/116557)
- **Rethinking the Bounds of LLM Reasoning** [PR, ACL 2024] found that one agent with a strong prompt including demonstrations performs about as well as the best multi-agent discussion; discussion helped mainly when no demonstrations were given (NRV) — [Wang et al., arXiv 2402.18272](https://arxiv.org/abs/2402.18272)
- **Should we be going MAD?** [PR, ICML 2024] found multi-agent debate did not reliably beat self-consistency or ensembling baselines, and was sensitive to hyperparameters (NRV) — [Smit et al., arXiv 2311.17371](https://arxiv.org/abs/2311.17371)
- **Claude Code "agent teams" docs** [VB/docs] — [Claude Code docs](https://code.claude.com/docs/en/agent-teams)
  - Teams use significantly more tokens than one session, because each teammate is a separate instance with its own context window.
  - Don't use them for sequential tasks, **same-file edits**, or work with many dependencies.
  - **"Two teammates editing the same file leads to overwrites"**: split the work so each teammate owns different files.
  - Start with 3–5 teammates, with 5–6 self-contained tasks each.
- **Anthropic, "Building a C compiler with parallel Claudes"** (Nicholas Carlini) [VB, Feb 5 2026] — [Anthropic](https://www.anthropic.com/engineering/building-c-compiler)
  - Scale: 16 parallel agents, about 2,000 Claude Code sessions, about $20,000 in API costs, 2B input and 140M output tokens, producing a 100k-line Rust C compiler.
  - Coordination: agents claimed tasks by writing *lock files* in `current_tasks/` and pushed to a shared bare git repo. Merge conflicts were frequent and Claude resolved them.
  - Specialized roles existed: documentation, code quality, deduplication, performance, and a "Rust design critic".
  - Lessons:
    - A near-perfect test oracle plus CI was essential.
    - New features and bug fixes frequently broke existing functionality.
    - Agents hit ceilings on hard components such as a 16-bit x86 code generator.
- **OpenAI, "A practical guide to building agents"** [VB, 2025] advises maximizing a single agent first, then splitting into multiple agents when prompts carry complex conditional logic or when tools overlap or overload. It describes two patterns: a "manager" (agents-as-tools) and decentralized handoffs (NRV for exact wording) — [OpenAI PDF](https://cdn.openai.com/business-guides-and-resources/a-practical-guide-to-building-agents.pdf)
- **Anthropic, "Building effective agents"** [VB, Dec 2024] says to start with the simplest solution and add complexity only when it demonstrably improves outcomes. It names orchestrator-workers and evaluator-optimizer as standard workflows (NRV for wording) — [Anthropic](https://www.anthropic.com/engineering/building-effective-agents)
- **LangChain, "How and when to build multi-agent systems"** [VB, June 2025] reconciles Anthropic and Cognition: multi-agent works better for "read" tasks such as research than for "write" tasks such as coding, because parallel writers make conflicting decisions (NRV) — [LangChain blog](https://blog.langchain.com/how-and-when-to-build-multi-agent-systems/)

### Inferences
- **Research role:** the clearest fit for multi-agent (read-only, parallelizable). It can safely fan out its own subagents.
- **Editing role:** must be the **single writer** of the shared project file, since every source above warns against concurrent writers on one artifact. Detours and Review should produce *patches, notes or findings* that the Editor or the human applies. Otherwise edits must be serialized with locks and git, as in the C compiler project.
- **Topology:** prefer a centralized hub, either the human or an orchestrator, over peer-to-peer chat between the four agents. Error amplification was 4.4× centralized versus 17.2× independent.
- **Cost:** budget for roughly 4–15× the tokens of a chat session. On a Pro plan with rate limits, tokens and quota are likely the binding constraint, not quality.
- **How to read the evidence:** because token usage explains most of the variance in Anthropic's numbers, part of the "multi-agent advantage" is a spend advantage. The budget-matched Google study is the fairer comparison, and there the advantage holds only for parallelizable tasks.

### Gaps
- No budget-matched study was found on *editing a single shared artifact* with role-specialized agents versus one agent.
- Anthropic's internal eval is not public; the 90.2% figure cannot be independently checked.

## 4. Cross-review and verification: LLM-as-judge, different-model review, debate, self-consistency; risks of sycophancy and shared blind spots

### Takeaway
The most reliable review is independent of the author and grounded in an external signal: tests, execution, or a rubric. Self-correction without external feedback often fails. LLM judges favor their own outputs and outputs from similar models, so a reviewer from a different model family reduces that bias. It does **not** remove shared blind spots, because errors are becoming more correlated across stronger models. Debate adds little over voting and can talk agents out of correct answers.

### Cited Findings
- **Self-correction without feedback:** "LLMs Cannot Self-Correct Reasoning Yet" [PR, ICLR 2024] found that without external feedback, intrinsic self-correction does not reliably improve reasoning and can make it worse — [Huang et al., arXiv 2310.01798](https://arxiv.org/abs/2310.01798)
- **Self-consistency** [PR, ICLR 2023] samples multiple reasoning paths and takes a majority vote. Reported gains over chain-of-thought: GSM8K +17.9, SVAMP +11.0, AQuA +12.2, StrategyQA +6.4, ARC-challenge +3.9 points (NRV) — [Wang et al., arXiv 2203.11171](https://arxiv.org/abs/2203.11171)
- **Multi-agent debate** [PR, ICML 2024]: several instances propose answers, then read and critique each other over rounds. This improved factuality and math reasoning over a single agent; cost grows with agents × rounds (NRV for exact gains) — [Du et al., arXiv 2305.14325](https://arxiv.org/abs/2305.14325). Later work found majority voting explains most of the gain — [Debate or Vote, arXiv 2508.17536](https://arxiv.org/abs/2508.17536)
- **LLM-as-a-judge** [PR, NeurIPS 2023 D&B]: GPT-4 as judge agreed with human preferences more than 80% of the time, about the same as human–human agreement. Documented biases: position, verbosity and self-enhancement (NRV) — [Zheng et al., arXiv 2306.05685](https://arxiv.org/abs/2306.05685)
- **Self-preference** [PR, NeurIPS 2024]: LLM evaluators can recognize their own generations, and the stronger the self-recognition, the stronger the preference for their own output (a linear correlation) (NRV) — [Panickssery et al., arXiv 2404.13076](https://arxiv.org/abs/2404.13076)
- **Shared blind spots: "Great Models Think Alike and this Undermines AI Oversight"** [PR, ICML 2025] — [ICML poster](https://icml.cc/virtual/2025/poster/46528); [arXiv 2502.04313](https://arxiv.org/abs/2502.04313); [project page](https://model-similarity.github.io/)
  - Using the CAPA similarity metric, LLM-as-judge scores favor models *similar to the judge*, which generalizes the self-preference result.
  - Across 130+ models, mistakes become **more correlated as capability increases**, which the authors flag as a risk of correlated failures in AI oversight.
- **Panels of judges** [PP 2024]: a panel of three smaller judges from different model families beat a single GPT-4 judge, with less intra-model bias, at more than 7× lower cost (NRV) — [Verga et al., arXiv 2404.18796](https://arxiv.org/abs/2404.18796)
- **Sycophancy** [PR, ICLR 2024]: five state-of-the-art assistants consistently showed sycophancy across four free-form tasks, and humans and preference models sometimes preferred convincing sycophantic answers over correct ones (NRV) — [Sharma et al., arXiv 2310.13548](https://arxiv.org/abs/2310.13548)
- **Verifiers in practice:** MAST found that verifier agents ran superficial checks (compile-only, TODO scans). Giving the verifier exclusive termination authority, or adding a review cycle, improved ChatDev ProgramDev from 25.0% to 40.6% — [MAST PDF](https://arxiv.org/pdf/2503.13657)
- **Anthropic's evaluation lessons** [VB]: a *single* LLM-judge call with a rubric was the most consistent with human judgement. The rubric covered factual accuracy, citation accuracy, completeness, source quality and tool efficiency, scored 0.0–1.0 plus pass/fail. Human testers still caught systematic problems the automated evaluation missed, such as a preference for SEO content farms — [Anthropic](https://www.anthropic.com/engineering/multi-agent-research-system)
- **The test oracle matters most:** the C compiler project needed a near-perfect verifier and CI so agents would "solve the right problem" and stop regressions — [Anthropic](https://www.anthropic.com/engineering/building-c-compiler)
- **Long-running harnesses** [VB, Nov 2025]: agents tended to declare features done without end-to-end testing. Anthropic's harness keeps a feature list with pass/fail status and a progress file, works on one feature at a time, and adds browser-automation testing (NRV) — [Anthropic](https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents)

### Inferences
- **Reviewer model:** where possible, use a *different model family* from the Editor (for example, Gemini reviewing Claude's edits, or the reverse). This removes self-preference. Do not treat agreement between two frontier models as proof, because correlated errors are rising.
- **Ground every review in something executable:** tests, a diff against the spec, a run of the app. A reviewer that only "reads" reproduces MAST's superficial-verification failure.
- **Fresh context:** the reviewer should see the spec, the diff and the test results, but *not* the editor's chain of reasoning, to avoid anchoring (the AgentCoder-style independence).
- **No debate to consensus:** don't let the Editor and Reviewer argue until they agree, since debate can flip correct answers and adds little over voting. The Reviewer issues findings, and the human settles disagreements.
- **Sycophancy toward the human:** the reviewer prompt should not reveal which answer the human prefers.

### Gaps
- No controlled number was found for "cross-family review of code edits (Claude ↔ Gemini) vs. same-model review" on real software tasks.
- Verga et al.'s jury results are on QA and chat judging, not code review.

## 5. Context and focus: context rot, interruptions within a single session, isolated contexts and subagents, context-engineering guidance

### Takeaway
Model performance degrades as context grows and when instructions arrive in fragments over many turns, even on easy tasks. In multi-turn settings the average drop was 39%, driven mostly by unreliability. The recommended defenses are: isolated contexts that return condensed summaries (about 1–2k tokens), external notes and state files, compaction, and restarting fresh rather than repeatedly correcting a derailed session. Isolation has a cost: shared decisions get lost, so every handoff must carry the decisions made, not just the results.

### Cited Findings
- **Chroma, "Context Rot"** (Kelly Hong, Anton Troynikov, Jeff Huber) [VB research report, July 2025] — [Chroma](https://research.trychroma.com/context-rot)
  - Tested 18 LLMs, including GPT-4.1, Claude 4, Gemini 2.5 and Qwen3. Performance grows less reliable as input length grows, even on simple tasks.
  - The lower the semantic similarity between the needle and the question, the faster performance falls with length.
  - A single distractor already hurts accuracy, and four distractors compound the damage.
  - Models did *better* on shuffled haystacks than on logically coherent ones.
  - On LongMemEval, every model scored much higher on a focused prompt than on the full prompt. The focused prompt was about 300 tokens and the full one about 113k tokens (token sizes NRV).
  - In a repeated-words task, accuracy fell with length across all models.
  - Conclusion: *how* information is presented matters, not just *whether* it is present.
- **Lost in the Middle** [PR, TACL 2024]: accuracy follows a U-shaped curve by position. It is highest when the relevant information is at the beginning or end of the context, and degrades significantly in the middle, even for long-context models — [Liu et al., arXiv 2307.03172](https://arxiv.org/abs/2307.03172)
- **NoLiMa** [PR, ICML 2025]: when the needle cannot be found by literal word match, most of the 12 tested models fell below 50% of their short-context score at 32K tokens. GPT-4o fell from about 99.3% to about 69.7% (NRV) — [Modarressi et al., arXiv 2502.05167](https://arxiv.org/abs/2502.05167)
- **RULER** [PR, COLM 2024]: of the models claiming 32K+ context, only about half kept satisfactory performance at 32K (NRV) — [Hsieh et al., arXiv 2404.06654](https://arxiv.org/abs/2404.06654)
- **"LLMs Get Lost In Multi-Turn Conversation"** (Laban, Hayashi, Zhou, Neville; Microsoft/Salesforce) [PP 2025, under OpenReview review] — [arXiv 2505.06120](https://arxiv.org/abs/2505.06120); [OpenReview](https://openreview.net/forum?id=VKGTGGcwl6)
  - 15 models were tested on 200,000+ simulated conversations.
  - When a task's instructions were split ("sharded") across turns rather than given at once, performance dropped **39% on average** across six generation tasks.
  - The drop splits into a small loss of aptitude (about −15/−16%) and a large rise in unreliability (**+112%**). When a model takes a wrong turn it tends not to recover.
  - Flagship models, including Claude 3.7 Sonnet, Gemini 2.5 Pro and GPT-4.1, lost about 30–40%.
  - Recap or corrective feedback helped a little but did not close the gap.
- **Anthropic, "Effective context engineering for AI agents"** [VB, Sep 29 2025] — [Anthropic](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
  - Context is a finite "attention budget" that every token depletes, because transformer attention covers n² token pairs.
  - System prompts should sit at the "right altitude": neither brittle hard-coded logic nor vague guidance.
  - Prefer just-in-time retrieval via identifiers (file paths, links) over loading everything up front.
  - Three techniques for long-horizon work:
    - **compaction**: summarize and restart the context;
    - **structured note-taking**: NOTES.md or to-do files kept outside the context window;
    - **sub-agent architectures**: clean contexts that return condensed summaries of about **1,000–2,000 tokens**, best suited to complex research and analysis.
- **Manus, "Context Engineering for AI Agents"** (Yichao 'Peak' Ji) [VB, July 18 2025] — [Manus](https://manus.im/blog/Context-Engineering-for-AI-Agents-Lessons-from-Building-Manus)
  - KV-cache hit rate is a key metric. Cached input costs 0.30 USD/MTok versus 3 USD/MTok uncached on Claude Sonnet (10×). The input:output token ratio is about 100:1, and an average task takes about 50 tool calls.
  - Practices:
    - mask tools rather than removing them, which keeps the prefix stable;
    - use the file system as externalized memory;
    - "recite" goals through a todo.md that keeps them in recent attention;
    - keep errors in the context so the model learns from them;
    - vary examples to avoid few-shot ruts.
- **Cognition** [VB/opinion]: the benefit of a subagent is that its investigation does not stay in the main history; the risk is conflicting implicit decisions — [Cognition](https://cognition.ai/blog/dont-build-multi-agents)
- **C compiler lessons on context** [VB]: "context window pollution" — the harness should not print thousands of useless bytes, and should log to files with greppable ERROR markers. Also "time blindness" — agents would spend hours running tests, so a `--fast` mode samples 1–10% of them — [Anthropic](https://www.anthropic.com/engineering/building-c-compiler)

### Inferences
- **A Detours/bug-fix agent is justified mainly by context hygiene.** Chasing a bug inside the Editing session adds unrelated tokens (context rot) and fragments the editor's instructions over many turns (the Laban effect). A separate agent should return a short structured handoff of about 1–2k tokens: what changed, which decisions were made and why, what remains open. That keeps Cognition's "implicit decisions" visible.
- **A shared state file is the right shared memory**, rather than shared chat history. It would hold the plan, a decisions log, per-agent status, and open questions. Equivalents in the sources: Magentic-One's ledgers, Manus's todo.md, Anthropic's NOTES.md and progress files.
- **For the human:** interrupting an agent session with many small corrections looks like a "sharded" conversation, and the evidence predicts unreliability. It is better to send one consolidated instruction. If a session has clearly derailed, restart it fresh from a summary instead of correcting it repeatedly.
- Keep each agent's system prompt and tool list stable (cache-friendly) and keep tool output terse.

### Gaps
- No study was found that directly measures how *mid-task interruptions by a human* affect an agent's outcome. Laban et al.'s sharded-instruction setting is the closest analogue.
- Context-rot results come from retrieval and recall tasks; how they carry over to long code-editing sessions with 2026 models is not quantified.

## 6. Human factors: interruption cost, task switching, supervising parallel agents, developer productivity with AI

### Takeaway
Human attention is the bottleneck. Programmers rarely resume coding within a minute after a break, and interruptions buy speed at the cost of stress. Measured AI productivity gains for experienced developers are smaller than people feel: −19% (slower) in METR's 2025 RCT, and an inconclusive, selection-biased estimate in 2026. Evidence on supervising *several parallel agents* is mostly anecdotal practitioner reports, which point to review fatigue and recommend 2–3 concurrent agents with deliberate pause points.

### Cited Findings
- **Parnin & Rugaber, "Resumption strategies for interrupted programming tasks"** [PR, ICPC 2009; Software Quality Journal 2011] — [Parnin ICPC'09 PDF](https://chrisparnin.me/pdf/parnin-icpc09.pdf); [ACM DL](https://dl.acm.org/doi/10.1007/s11219-010-9104-9); [IEEE](https://ieeexplore.ieee.org/document/5090030/)
  - Data: about 10,000 recorded sessions from about 85 programmers.
  - Only about **10%** of sessions resumed coding (first edit) within 1 minute.
  - Only **7%** of sessions involved no navigation to other locations before editing.
  - In about **30%** of sessions the "edit lag" was over 30 minutes.
  - When a session started by returning to the last method edited, 35% resumed within 1 minute, 22% in 1–5 minutes, 23% in 5–15 minutes and 12% in 15–30 minutes.
  - In 83% of sessions programmers first navigated to a new location rather than continuing the last edit.
- **Mark, Gudith & Klocke, "The Cost of Interrupted Work: More Speed and Stress"** [PR, CHI 2008]: interrupted participants made up for it by working faster with no loss in quality, but reported significantly more stress, frustration, time pressure and effort (NRV for exact effect sizes) — [CHI'08 PDF](https://ics.uci.edu/~gmark/chi08-mark.pdf)
- **Task-switching costs** [PR, J. Exp. Psych.: HPP 2001]: the time cost of switching between tasks rises with task complexity and unfamiliarity (NRV) — [Rubinstein, Meyer & Evans](https://doi.org/10.1037/0096-1523.27.4.763)
- **Automation supervision theory**
  - "Ironies of Automation" [PR, Automatica 1983]: automation leaves humans with monitoring and exception handling, tasks people are poorly suited to sustain, while their hands-on skills decay — [Bainbridge](https://doi.org/10.1016/0005-1098(83)90046-8)
  - Complacency and automation bias [PR, Human Factors 2010]: both increase under multitasking load and with highly reliable automation (NRV) — [Parasuraman & Manzey](https://doi.org/10.1177/0018720810376055)
- **METR RCT, early-2025 tools** (Becker, Rush, Barnes, Rein) [PP/VB, July 2025] — [METR](https://metr.org/blog/2025-07-10-early-2025-ai-experienced-os-dev-study/); [arXiv 2507.09089](https://arxiv.org/abs/2507.09089); interval from [ingenire summary](https://ingenire.com/blog/metr-2026-developer-productivity-study)
  - Subjects: 16 experienced open-source developers on their own repositories (246 tasks, Cursor with Claude 3.5/3.7 Sonnet, NRV).
  - With AI, tasks took **19% longer** (CI +2% to +39%).
  - Developers *expected* a 24% speedup and, afterwards, *believed* they had been 20% faster.
- **METR update** [VB, Feb 24 2026] — [METR](https://metr.org/blog/2026-02-24-uplift-update/)
  - A second study starting August 2025 had 10 returning developers and 47 new ones.
  - Estimates: **−18%** time for returning developers (CI −38% to +9%) and **−4%** for new developers (CI −15% to +9%). Neither is statistically significant.
  - **30–50%** of developers withheld tasks they did not want to do without AI, which biases the estimate toward zero.
  - METR believes developers are now likely more sped up than in early 2025, and says it is changing its experiment design.
- **METR self-report survey** [VB, May 2026]: the median respondent self-reported about a 3× speed increase and 1.4–2× more value from their work. This is self-report, and only about a quarter of respondents were software engineers; numbers via secondary summary — [METR survey](https://metr.org/blog/2026-05-11-ai-usage-survey/); [ingenire summary](https://ingenire.com/blog/metr-2026-developer-productivity-study)
- **Practitioner reports on parallel agents** [PB, anecdotal]
  - Simon Willison describes running several Claude Code/Codex instances at once, in separate directories or git worktrees, and the difficulty of keeping up with even one fast agent — [Willison, Oct 5 2025](https://simonwillison.net/2025/Oct/5/parallel-coding-agents/)
  - Daniel Vaughan's post reports, second-hand, that Willison felt mentally exhausted by late morning after running three agents. It describes review fatigue (careful review of early approvals, skimming by the 20th, "apply all"), idle gaps filled with distraction, and a manager-like cognitive load. It recommends 2–3 agents with natural pause points instead of 6+ — [Vaughan blog](https://blog.danielvaughan.com/toxic-flow-why-multi-agent-coding-is-addictive-exhausting-and-nothing-like-real-flow-0d3b7c7ad7bd)
- **Vendor guidance on team size:** start with 3–5 teammates, and size tasks so teammates check in rather than working too long without oversight — [Claude Code docs](https://code.claude.com/docs/en/agent-teams)

### Inferences
- **Notifications:** four agents that each ping the human are four interruption sources, and each switch costs the human minutes (Parnin). The workbench should route all agent events into one digest or queue. The human then reviews at milestones (batched) instead of on every agent event.
- **Concurrency:** at most 1–2 agents actively *writing* should need attention at a time. Research and Review can run in the background and report to the queue.
- **Approvals on the phone:** a quick tap on mobile is a textbook setup for automation bias and rubber-stamping (Parasuraman & Manzey; the review-fatigue anecdotes). Every approval should show the Reviewer's verdict and a short diff summary, and risky actions should require the desktop.
- **Measurement:** measure real elapsed time and outcomes, not perceived speed. METR's perception gap was about 40 points (believed +20% faster versus measured −19%).

### Gaps
- No peer-reviewed RCT or field study was found on humans supervising N parallel coding agents, for example the error-detection rate versus number of agents, or the best agents-per-human ratio. Current evidence is anecdotal or vendor guidance.
- The widely quoted figure that a worker needs "about 23 minutes to resume after an interruption" (attributed to Gloria Mark) was not traced to a primary source this session. Mark's book *Attention Span* (2023), with its widely reported figure of about 47 seconds of average screen attention, was also not verified. Neither should be quoted without checking.

## 7. Books: relevant chapters and concepts (paraphrased; chapters approximate)

### Takeaway
The classic multi-agent texts frame a workbench like this one as *cooperative distributed problem solving*: decide between task sharing and result sharing, use explicit protocols to claim tasks (such as the Contract Net), and remember that coordination itself has a cost. Brooks's law adds that communication channels grow quadratically with team size. Modern AI-engineering books add compounding per-step error and the biases of AI judges.

### Cited Findings
- **Russell & Norvig, *Artificial Intelligence: A Modern Approach*, 4th ed.** [BK]: Ch. 2 (intelligent agents and environments) and Ch. 18 ("Multiagent Decision Making"). Ch. 18 separates cooperative from competitive settings and covers planning with multiple actors and coordination via conventions, communication and joint plans. It also covers mechanisms for collective decisions such as the contract net protocol, auctions and voting (paraphrased; chapter numbers per the 4th-edition contents) — [AIMA contents](https://aima.cs.berkeley.edu/contents.html)
- **Michael Wooldridge, *An Introduction to MultiAgent Systems*, 2nd ed. (Wiley, 2009)** [BK]: roughly the chapters on communication (speech acts, KQML/FIPA-ACL) and "working together", i.e. cooperative distributed problem solving. Key concepts:
  - *task sharing* (decompose and allocate) versus *result sharing* (exchange partial results);
  - the **Contract Net** protocol (announce → bid → award);
  - *coherence* and *coordination* as separate measures of how well a team performs;
  - partial global planning;
  - coordination through social laws and conventions.

  Paraphrased; chapter numbers approximate (around chs. 6–9) — [Wiley listing](https://www.wiley.com/en-us/An+Introduction+to+MultiAgent+Systems%2C+2nd+Edition-p-9780470519462)
- **Chip Huyen, *AI Engineering* (O'Reilly, 2025)** [BK] — [O'Reilly](https://www.oreilly.com/library/view/ai-engineering/9781098166298/); [Huyen's adapted chapter "Agents"](https://huyenchip.com/2025/01/07/agents.html)
  - The evaluation chapters (around Ch. 3–4) cover "AI as a judge" and its limits: inconsistency, ambiguous criteria, cost, and biases such as self-bias, position bias and verbosity bias.
  - The "RAG and Agents" chapter (around Ch. 6) covers planning, tools, agent failure modes (planning, tool and efficiency failures) and compounding error over steps. Her illustration: 95% per-step accuracy falls to about 60% over 10 steps and to about 0.6% over 100 steps (NRV for exact wording).
- **Fred Brooks, *The Mythical Man-Month* (1975/1995), Ch. 2** [BK]: communication paths grow as n(n−1)/2, and adding people to a late project makes it later ("Brooks's law") — [Brooks's law summary](https://en.wikipedia.org/wiki/Brooks%27s_law)

### Inferences
- **Task claiming:** the Contract Net and task sharing map directly onto lock files or claimed task entries in a shared task list, as in the C compiler's `current_tasks/` locks and Claude Code's shared task list.
- **Result sharing:** this is the structured handoff note from Research, Detours and Review to the Editor.
- **Social laws:** these correspond to file-ownership rules ("only Editing writes the project file; Detours writes patches; Review writes findings").
- **Brooks applied to the workbench:** 4 agents plus the human on a peer-to-peer mesh make 10 communication channels, while a hub (human or orchestrator) makes only 4. Combined with Google's 4.4× versus 17.2× error amplification, this argues for hub-and-spoke coordination.
- **Compounding error** (Huyen) argues for short tasks with a verification gate after each one, rather than long autonomous chains.

### Gaps
- *Building LLM-Powered Applications* (Valentina Alto, Packt, 2024) could not be checked at chapter level this session. From general knowledge it covers practical LangChain agents, with little on multi-agent evaluation; treat it as low-value for this question unless it is verified.
- Exact chapter numbers in Wooldridge (2nd ed.) and Huyen were not re-verified against the tables of contents.
