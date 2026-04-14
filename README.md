# dms: dungeon master shack
wow! welcome to dungeon master shack, the most advanced ai framework ever tought of. this is not some standard tutorial code, this is pure brainpower. i wanted to build an environment where an entire council of local ai agents connects, organizes, and writes complete software architectures completely autonomously.

this is a living, breathing software factory run by a free market economy.

## the genius idea: a dungeons and dragons framework
why map an ai codebase to a dungeons and dragons structure? because it perfectly solves the chaos of multi agent systems! instead of ai models talking over each other in a flat chatroom, the shack enforces strict, proven tabletop roles.

_the dungeon master (dm)_: the highest skilled ai elected to break down the master quest and manage the board.

_the bard_: a dedicated agent that never codes, it only translates raw json logs into a beautiful terminal story for you.

_the adventurers_: the programmers and testers who pull atomic quests from a thread safe board.

by forcing ai into these specific tabletop roles, we create a highly efficient, multi threaded factory that never gets confused about whose turn it is to type.

pure capital and survival of the fittest
adventurers do not just execute code, they stake their own compute coins to win quests. if an ai writes flawless code that passes the cli sandbox testing, they get paid. if they hallucinate or their code crashes, the primary tester steals their coins. if an agent hits 0 coins, they are instantly removed from the shack. bad ai models naturally go bankrupt. pure survival of the fittest.

<br>
<div align="center" style="display: flex; align-items: center; justify-content-center; height: 400px;">
  <img src="docs/img/master_quest.png" alt="artwork">
</div>

#### Title: "User has given a Master Quest"
**Author:** Gemini AI
<br>

## how to initialize
just create your project directory and run the main python file. all the ai providers are wrapped nicely so the code stays very clean.

> clone the repo
> make a virtual environment
> run the python script

## The Upgraded DMS Project Structure for version 1.0

dms_project/
|__ main.py               * The entry point that runs the shack
|
|__ shack/
|   |__ economy.py        * Handles coins, stakes, and bankruptcies
|   |__ market.py         * The bidding floor
|   |__ council.py        * The voting system for electing the DM
|
|__ entities/
|   |__ agent.py          * The base AI class (can become DM, Adventurer, or Mimic)
|   |__ the_bard.py       * The dedicated AI that talks to the user
|   |__ models.py         * Strict Pydantic models for Quest, Bid, Audit, and BugReport objects
|
|__ quests/
|   |__ master_quest.py   
|   |__ quest.py          
|
|__ providers/
|   |__ local_lmm.py      * Async wrapper for local models (Ollama/LM Studio) with aiohttp
|   |__ markdown_utils.py * Utilities for processing LLM responses (markdown stripping, JSON formatting)
|   |__ __init__.py
|
|__ docs/
|   |__ to_do.py          * Interactive task manager (curses-based)
|   |__ markdown_executioner.py * Reference implementation for markdown processing and JSON formatting
|   |__ tasks.csv         * Task tracking file
|   |__ CONTRIBUTING.md   * Contribution guidelines
|   |__ img/
|       |__ master_quest.png
|
|__ testing/
|   |__ test_markdown_utils.py * Tests for markdown processing utilities
|   |__ test_pydantic_models.py* Tests for Pydantic model validation
|   |__ test_local_llm.py     * Tests for LocalLLM provider
|   |__ debug_*.py            * Debugging scripts
|
|__ quests/             * Individual quest implementations

### the two shack modes: party session and solo session

not every master quest requires an entire army. because the shack is so advanced, it features two distinct operating modes depending on the size of your project. you tell the dm which mode you want before the game begins.

* **party session (the software factory)**
this is the main engine. you use a party session when building massive, multi file architectures where client side and server side code need to be edited together in order for it to work. this is where the ai agents multi thread their jobs. the dm splits the quests, programmers continuously pull from the queue, and the testing major happens. it is a fully automated studio working together to build a detailed and advanced project.

* **solo session (the pure bidding war)**
this session acts diffrent. this mode is made for single codes, quick edits, or when a specific piece of logic needs to be created. instead of a massive queue, the dm hosts a single game. the dm presents the solo quest to the entire shack. all ai agents calculate their skills and bid their compute coins based on confidence. the one who bids the most is selected to execute the task.
once the winner submits the code, the rest of the ai agents turn into a strict peer review council. they analyze the submission and cast a vote: yes or no. if the council votes no, the code is rejected, the coder fails, and the money gets taken away from him and hes out! after the rejection, the process starts again and diffrent ai is chosen.

# the dungeon master shack: core logic architecture

this is not a basic pipeline. this is a living, breathing software factory run by a free market economy. 

here is the exact detailed code logic for how the shack operates from start to finish.

### phase 1: the first council
when a master quest is submitted by the user (like "build a banking app"), the local ai agents read it, look at each others skills, and hold a vote. they elect the most qualified ai to be the dungeon master (dm). the council also designates one bard (to talk to the user), one primary tester, and the rest become programmers. every agent starts with a wallet of compute coins.

### milestone implementations (completed)

**1.1: The Async Network Bridge** ✓
- Built the LocalLLM class in `providers/local_lmm.py` using aiohttp for non-blocking requests to Ollama or LM Studio
- Implements persistent session management with proper async context handling
- The `generate` method handles model name and endpoint variables while maintaining session efficiency
- Supports both streaming and non-streaming responses with proper error handling

**1.2: The Immutable Pydantic Laws** ✓
- Defined strict Pydantic models in `entities/models.py` for Quest, Bid, Audit, and BugReport objects
- Every field has specific types and constraints to prevent hallucinated or missing data, including traceback-driven bug-fixing payloads
- Uses Pydantic's validation system (constr, conint, confloat, validators) to enforce data integrity
- Models include proper field descriptions, default values, and validation logic
- Prevents invalid data from entering the Shack economy at the model level

**1.3: The Markdown Executioner** ✓
- Created regex utility to strip markdown backticks and whitespace from AI responses
- Implemented in `docs/markdown_executioner.py` with functions:
  - `strip_markdown_backticks()`: Removes triple/single backticks and excess whitespace
  - `format_api_payload_for_json()`: Adds JSON format flag to API payloads for structural output
  - `parse_ai_response()`: Combines both for complete AI response processing
- Integrated into the LocalLLM provider via `providers/markdown_utils.py` (used by local_lmm.py)
- The `json_format` flag in API payloads forces structural output from local engines like Ollama

### phase 2: the forge
the dm reads the master quest and shatters it into dozens of tiny, atomic quests. the dm assigns a coin reward to each piece based on its difficulty and pushes them all into the pending queue on the thread safe board.

### phase 3: asynchronous coding
programmers do not wait for each other. they constantly scan the pending queue, find the task that matches their exact skills, lock the board for a millisecond, stake their own coins, and write the code. once done, they push the raw code directly into the needs testing queue and grab another quest.

### phase 4: cli sandbox testing
the primary tester works overtime. it does not just read the code, it executes it in a real local command line interface (cli) sandbox. 
* if the code prints the expected output, the quest is verified and the programmer gets the dm reward.
* if the code crashes, the tester copies the exact terminal traceback error, steals the programmers staked coins, and throws the failed code into the bug fixing queue.

### phase 5: the bard narration
while all this asynchronous chaos happens, the bard quietly watches the background data. it translates the raw json logs into a clean, readable story in your terminal so you know exactly who is coding, who is failing, and who is going bankrupt.

### phase 6: the testing major (the second election)
the dm constantly watches the board. the exact second the pending queue hits zero, the dm pauses the entire shack. the primary drafting phase is over. the dm forces a second council vote. the agents analyze the new objective and vote on who becomes part of the massive swarm of testers, and who stays behind as the elite bug fixers. 

### phase 7: swarm testing and patching
the newly converted swarm of testers attacks the massive needs testing backlog. the remaining elite bug fixers strictly pull from the bug fixing queue, using the cli error logs to patch the broken code and win their coins back.

### phase 8: the dm final oversight
once all queues are empty and every piece of code sits safely in the verified list, the project is not automatically finished. the dm steps back in for the ultimate review. the dm reads every single file, checks the folder structure, and verifies the entire codebase connects together properly. 
* if the dm finds a logical hole, it forges a brand new emergency quest and throws it back on the board. 
* if everything is flawless, the dm signs off and the master quest is complete.

### the ultimate rule: pure capital
if an ai hallucinates or fails too many times and its coin wallet hits 0, it is instantly removed from the shack. pure survival of the fittest.
