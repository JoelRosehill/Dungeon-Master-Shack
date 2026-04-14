# Milestone Test Guide (1-10)

This guide maps each completed milestone (1 through 10) to the exact script-based tests in `testing/`.

## How to Run

- Run all commands from the project root.
- Use `python3` (not `pytest`).

Example:

```bash
python3 testing/test_pydantic_models.py
```

## Milestone 1 - Local Heartbeat and Data Contracts

### 1.1 The Async Network Bridge
### 1.3 The Markdown Executioner
### 1.4 The Stability and Timeout Shield

- Script: `testing/test_local_llm.py`
- Verifies:
  - async request/response flow against an in-process `aiohttp` server
  - persistent session behavior
  - JSON formatting integration
  - standardized fallback payloads on timeout/provider/parse failure
  - streaming and non-streaming behaviors

Run:

```bash
python3 testing/test_local_llm.py
```

### 1.2 The Immutable Pydantic Laws

- Script: `testing/test_pydantic_models.py`
- Verifies strict schema validation for quest, bid, audit, and related models.

Run:

```bash
python3 testing/test_pydantic_models.py
```

### 1.5 The High-Concurrency Stress Test

- Script: `testing/test_high_concurrency.py`
- Verifies 10 concurrent `LocalLLM.generate(..., json_format=True)` calls, validation handling, and event-loop responsiveness.

Run:

```bash
python3 testing/test_high_concurrency.py
```

### Extra markdown utility coverage

- Script: `testing/test_markdown_utils.py`
- Verifies markdown stripping, JSON extraction, payload shaping, and response post-processing.

Run:

```bash
python3 testing/test_markdown_utils.py
```

## Milestone 2 - Adventurer Blueprint and Pure Capital

- Script: `testing/test_agent.py`
- Verifies:
  - Agent identity constructor and persona prompt injection
  - confidence-based stake logic with cap
  - wallet escrow/credit/debit/settlement operations
  - bankruptcy banishment and Bard notification hook
  - per-agent `LocalLLM` and session isolation
  - ballot casting contract (`cast_ballot`) used by election flow

Run:

```bash
python3 testing/test_agent.py
```

## Milestone 3 - Thread-Safe Quest Board

- Script: `testing/test_quest_board.py`
- Verifies:
  - queue initialization
  - board-level `asyncio.Lock`
  - atomic claim flow filtered by skill
  - signature-checked transactional result submission
  - no duplicate/lost claims under concurrent load

Run:

```bash
python3 testing/test_quest_board.py
```

## Milestone 4 - Bard Narration Engine

- Script: `testing/test_bard.py`
- Verifies:
  - TheBard identity defaults and persona injection
  - passive event listener queue behavior
  - dynamic short-term narrative context window
  - single-paragraph event narration
  - stage/debug CLI formatting and queue-to-stage bridge
  - isolated `LocalLLM` ownership per Bard instance

Run:

```bash
python3 testing/test_bard.py
```

## Milestone 5 - First Council Election

- Script: `testing/test_council.py`
- Verifies:
  - 5.1 Candidate roster formatting
  - 5.3 async election orchestration via `asyncio.gather`
  - ballot tallying with wallet tie-breakers
  - deterministic secondary tie fallback
  - 5.4 crowning and role swapping (DM / Primary Tester / Programmer)
  - role-aware internal prompt identity updates

Run:

```bash
python3 testing/test_council.py
```

- Script: `testing/test_election_integration.py`
- Verifies end-to-end 5.5 behavior:
  - diverse council setup + master quest injection
  - asynchronous voting path
  - best-fit winner selection
  - Bard narration of election and role transition

Run:

```bash
python3 testing/test_election_integration.py
```

## Milestone 6 - The Dungeon Master Forge

- Script: `testing/test_dm_forge.py`
- Verifies:
  - 6.1 DM blueprint-analysis prompt quality and team-skill context
  - 6.2 atomic task shattering into strict JSON draft quests
  - 6.3 complexity-driven coin reward scaling
  - 6.4 forge-to-board pending queue publishing plus Bard roadmap narration
  - 6.5 integrity gate that blocks malformed quests before queue insertion

Run:

```bash
python3 testing/test_dm_forge.py
```

## Milestone 7 - Asynchronous Coding and the Pull

- Script: `testing/test_async_coding.py`
- Verifies:
  - 7.1 persistent programmer loop that continuously scans `pending_quests`
  - 7.2 claim + stake ritual with escrow locking and atomic quest removal
  - 7.3 coding prompt constraints that force runnable Python-only output
  - 7.4 submission pipeline that pushes raw generated code into `needs_testing`
  - 7.5 parallel production drain test (3 programmers, 5 quests, Bard cycle narration)

Run:

```bash
python3 testing/test_async_coding.py
```

## Milestone 8 - CLI Sandbox Execution

- Script: `testing/test_cli_sandbox.py`
- Verifies:
  - 8.1 isolated sandbox stage creation using temporary directories with cleanup
  - 8.2 async subprocess execution bridge capturing stdout/stderr/traceback
  - 8.3 primary tester audit prompt returning strict JSON pass/fail judgments
  - 8.4 financial routing: reward payout on pass, stake seizure + bug-fix queue routing on fail
  - 8.5 stress scenario with broken/hallucinated code and immediate penalty application

Run:

```bash
python3 testing/test_cli_sandbox.py
```

## Milestone 9 - The Testing Major and Role Shift

- Script: `testing/test_testing_major.py`
- Verifies:
  - 9.1 DM depletion watchdog and system-pause trigger when `pending_quests` reaches zero
  - 9.2 second council election for swarm-testing lead and elite-fixer selection
  - 9.3 role hot-swapping from coder prompts into audit-swarm prompts
  - 9.4 elite-fixer specialization that ignores `pending_quests` and drains `bug_fixing_queue`
  - 9.5 re-orchestration flow that drains testing and bug queues without deadlocks

Run:

```bash
python3 testing/test_testing_major.py
```

## Milestone 10 - DM Final Oversight and Assembly

- Script: `testing/test_final_oversight.py`
- Verifies:
  - 10.1 recursive grand-archive scan over project structure and verified artifacts
  - 10.2 logical-hole audit prompt that compares archive state against the master quest
  - 10.3 emergency quest forging into `bug_fixing_queue` with high-priority reward
  - 10.4 final assembly generation that writes a final `README.md` and runnable entrypoint
  - 10.5 master-quest sign-off report, Bard completion narration, and graceful stop-event signaling

Run:

```bash
python3 testing/test_final_oversight.py
```

## Full Runtime Orchestration

- Script: `testing/test_runtime_main.py`
- Verifies the `main.py` lifecycle entrypoint can execute milestones 1 through 10 in one autonomous run using demo-provider mode.

Run:

```bash
python3 testing/test_runtime_main.py
```

## One-command milestone suite (1-10)

```bash
python3 testing/test_pydantic_models.py && \
python3 testing/test_markdown_utils.py && \
python3 testing/test_local_llm.py && \
python3 testing/test_high_concurrency.py && \
python3 testing/test_agent.py && \
python3 testing/test_quest_board.py && \
python3 testing/test_bard.py && \
python3 testing/test_council.py && \
python3 testing/test_election_integration.py && \
python3 testing/test_dm_forge.py && \
python3 testing/test_async_coding.py && \
python3 testing/test_cli_sandbox.py && \
python3 testing/test_testing_major.py && \
python3 testing/test_final_oversight.py && \
python3 testing/test_runtime_main.py
```
