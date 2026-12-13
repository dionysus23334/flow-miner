<div align="center">

<img src="assets/logo.svg" alt="logo" width="120" height="120">

<h1>Flow Miner</h1>

<h3>Mine information gaps from AI news and GitHub trends, then validate whether they can make money.</h3>

<p>Aggregate AI news and GitHub trends, collect demands, design "production flows", and check cost and willingness to pay with real trial data.<br>Stdlib-only Python backend, vanilla JS frontend, DeepSeek-powered, runs locally.</p>

<p><a href="README.md">简体中文</a> / English</p>

<p>
  <a href="https://github.com/dionysus23334/flow-miner/stargazers"><img src="https://img.shields.io/github/stars/dionysus23334/flow-miner?style=flat&logo=github" alt="Stars"></a>
  <a href="https://github.com/dionysus23334/flow-miner/commits"><img src="https://img.shields.io/github/last-commit/dionysus23334/flow-miner" alt="Last commit"></a>
  <img src="https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white" alt="Python 3.9+">
  <img src="https://img.shields.io/badge/dependencies-0-2ea44f" alt="Zero dependencies">
  <img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek">
</p>

<p>
  <a href="#quick-start">Quick start</a>
  &nbsp;|&nbsp;
  <a href="项目公约.md">Project charter (zh)</a>
  &nbsp;|&nbsp;
  <a href="验证模板/F-004-两周试运行记录模板.md">Trial template (zh)</a>
</p>

</div>

---

## What it does

A local-first pipeline: **tech pool** (GitHub trending, new projects, Show HN) → **demand library** (research agent, tracking) → **production flow** design → **matching matrix** → weekly / monthly report → **validation loop** (trial runs, real cost and pass rate written back to the flow).

- **Zero dependencies**: Python 3.9+ standard library only. PDF export uses the local Chrome/Edge headless print.
- **Auditable**: every item keeps its source link, source name and original publish time; statistics come from counting rules, not from the model.
- **Built-in agent harness** (`aidaily/harness.py`): role split, tool calls, schema check and repair, critic, run log. `aidaily/llm.py` is the only file that talks to DeepSeek.
- **Offline-friendly**: without an API key it falls back to rule-based analysis.

## Quick start

```bash
echo "DEEPSEEK_API_KEY=your_key" > .env   # optional; .env is git-ignored
python3 run.py fetch                        # fetch and build today's report
python3 run.py serve                        # open http://127.0.0.1:8765
python3 run.py export                       # json / md / html / pdf into exports/
```

The UI and most documentation are in Chinese; see [README.md](README.md) for the full feature list.
