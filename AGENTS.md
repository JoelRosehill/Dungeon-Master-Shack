# AGENTS.md

## Scope
- Treat `README.md` as aspirational. The implemented code is currently concentrated in `providers/`, `entities/models.py`, `entities/agent.py`, `entities/the_bard.py`, `shack/quest_board.py`, `docs/to_do.py`, and `testing/`; `main.py`, most files under `shack/`, and `quests/` are still empty.
- The real provider module is `providers/local_lmm.py` (double `m`). Some prose still says `local_llm.py`; follow the filename and existing imports.
- `docs/markdown_executioner.py` is a reference/demo copy. The code actually used by `LocalLLM` lives in `providers/markdown_utils.py`.

## Commands
- There is no `pyproject.toml`, `requirements.txt`, or CI/workflow config. Treat this as a plain script repo; the non-stdlib dependencies visible in imports are `pydantic`, `aiohttp`, and `pyperclip`.
- Verification is script-based, not pytest-based. From the repo root, run:
- `python3 testing/test_pydantic_models.py`
- `python3 testing/test_markdown_utils.py`
- `python3 testing/test_local_llm.py`
- `python3 testing/test_high_concurrency.py`
- `python3 testing/test_agent.py`
- `python3 testing/test_quest_board.py`
- `python3 testing/test_bard.py`
- `testing/test_local_llm.py` starts an in-process `aiohttp` server for deterministic provider checks, then smoke-tests `http://localhost:11434` and `http://localhost:1234`. If those local providers are down, the smoke section should return standardized fallback error payloads instead of raising.
- `testing/test_high_concurrency.py` starts an in-process `aiohttp` server, fires 10 simultaneous `LocalLLM.generate(..., json_format=True)` calls with `asyncio.gather`, and verifies both model-level garbage-data rejection and event-loop responsiveness.
- `testing/test_agent.py` verifies the base `Agent` identity constructor, the default 5.0-coin wallet, the persona prompt injection, the capped confidence-based stake calculation, wallet escrow/settlement operations, the bankruptcy banishment hook, and that each agent owns an independent `LocalLLM` instance and session.
- `testing/test_quest_board.py` verifies the phase-3 `QuestBoard` queue initialization, the board-level `asyncio.Lock`, atomic skill-filtered task claims, signature-checked result submission, and that concurrent claims do not duplicate or lose quests.
- `testing/test_bard.py` verifies `TheBard` defaults, the Bardic persona prompt, the passive JSON event listener queue, the short-term event memory buffer, single-paragraph event narration, the queue-to-stage bridge, CLI stage formatting, and that each Bard owns an isolated `LocalLLM` instance and session.

## Known Quirks
- `entities/models.py` uses Pydantic v1-style validators (`@validator`, `con*` types) and already emits deprecation warnings on newer Pydantic. Do not mix v1 and v2 patterns in the same file unless you migrate the models and tests together.
- The standalone test scripts prepend the repo root to `sys.path`; keep that pattern if you add more scripts under `testing/`.
- `docs/to_do.py` uses `FILE_NAME = "tasks.csv"` relative to the current working directory. Run it from `docs/` if you want it to use `docs/tasks.csv` instead of creating or reading `./tasks.csv`.
