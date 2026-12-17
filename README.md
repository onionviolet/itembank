# itembank

A local tool for turning your own books and notes into question banks and graded quizzes. **The bigger "whole course" part is still being built; what runs today is the bank, quiz and tutor-session loop.**

![A practice item in the browser: sort drinking-water parameters into primary or secondary standards, with the hint ladder below](docs/assets/quiz.png)

## Huh?

I study from textbooks and lecture notes, and I wanted practice questions I could trust: written in plain markdown, checked by a program instead of my eyeballs, and scored without an AI getting to decide how I did. So itembank is a question-bank format plus a linter, a quiz server, and a pile of commands an AI tutor can drive. Everything stays on your disk. It needs Python 3.11 or newer and nothing else.

The origin story is dumb but real. An AI wrote me 21 questions in a format it invented on the spot, and nothing noticed for days. So the format has a contract (`itembank spec`) and a linter that complains by item number.

It pairs with [Lumen](https://github.com/onionviolet/lument): itembank is where banks get written and linted, and Lumen is where you study them.

## The fun parts

- **The linter is the reviewer.** `lint` tells you exactly which item is wrong and why, including the quality stuff: a distractor that never says when it would be correct, or answers piling up on one letter.
- **Nine question types.** Multiple choice, multi-select, table classification, ordering, drag-and-drop buckets, fill-in fields with numeric tolerances and unit conversion, short prose answers, interactive plots, and `check`, where you write code and it runs against hidden test cases (each one is a `CASE) input :: expected output` line in the bank).
- **The key never reaches your browser early.** `serve` scores in the local process, writes every answer to disk as you go, and only reveals feedback after you answer.
- **A key-free JSON session protocol.** `start`, `next`, `submit` and `report` let an AI tutor quiz you without ever seeing the answers. A model can suggest a mark on a short answer, but a suggestion can't settle one.
- **A six-tier hint ladder.** Hints are authored in the bank and open one tier at a time, so a tutor can't just hand over the answer.
- **`day`, one screen for the whole day.** It reads a markdown study plan, shows every lane, counts a "floor" day (the smaller version) as unbroken, and flags a lane whose remaining work no longer fits the days it has left. Anki counts show up if Anki is open and quietly vanish if it isn't.
- **Append-only evidence.** Attempts are events on disk. You can retract one with a reasoned compensating event, and `render` rebuilds the attempt files from the log.
- **Works with no AI and no network.** Quizzes, scoring, lessons and reports all run offline. Short answers just queue until someone marks them (`GRADING.md` explains how to do it yourself, strictly).

## How it grew

- **July 26, 2026.** Day one: the format contract, the linter, option shuffling, short answers and `serve`, so a sitting lands on disk and can be graded.
- **August.** About a thousand commits. Lessons inside banks, append-only evidence with honest deletion, a clean-machine restore drill, and the first public release, [v0.3.0](https://github.com/onionviolet/itembank/releases/tag/v0.3.0), on August 10.
- **September.** Seven switchable looks, the start of the course workspace, learners settling their own parked short answers, then [v0.5.0](https://github.com/onionviolet/itembank/releases/tag/v0.5.0) on September 23 with mock exams (exact item mixes, optional time limits), review of missed items and a macOS app.
- **October onward.** The runtime got split so only one module can score, and itembank became the engine under [Lumen](https://github.com/onionviolet/lument), my study app.

## How?

Plain Python, standard library only. `model.py` parses banks, `runtime.py` is the only scorer and decides what a surface may see, and `server.py` is a loopback HTTP server for the browser parts. Banks and evidence are gitignored on purpose, and `itembank guard` fails if a real bank gets committed.

## Run it

1. Clone it. There's no install step.

   ```bash
   git clone https://github.com/onionviolet/itembank.git
   cd itembank
   python3 itembank.py --help
   ```

   (On Windows the interpreter is usually `python`. Releases ship a `.pyz` plus launchers for macOS, Windows and Linux; check them against `SHA256SUMS.txt`. The installer isn't code signed, so expect Gatekeeper or SmartScreen to complain the first time.)

2. Print the format and read it, then write a bank. `fixtures/sample_bank.md` is a small valid one.

   ```bash
   python3 itembank.py spec
   python3 itembank.py lint fixtures/sample_bank.md
   ```

   A first bank will have warnings (missing `[ID:]` lines, objectives without a `subject:` prefix). Errors block, warnings advise.

3. Sit it graded in your browser, or look at its stats.

   ```bash
   python3 itembank.py serve fixtures/sample_bank.md
   python3 itembank.py stats fixtures/sample_bank.md
   ```

4. Or run a session the way an AI tutor would.

   ```bash
   python3 itembank.py start mybank.md --count 10 --mode practice --out s.json
   python3 itembank.py next s.json
   python3 itembank.py submit s.json --answer '"B"'
   python3 itembank.py report s.json
   ```

If you'd rather not do any of that, paste the repo URL into Claude Code or Codex and ask it to set you up. `capabilities.json` is the machine-readable list of what this version can do, and `AGENTS.md` is where agents start.

## Jank

- `check` questions run your code directly on your machine. A time limit and an output cap catch accidents like an infinite loop. They won't stop code that's trying to do damage, so don't paste in anything you don't trust. The exact limits are in the `check` section of `itembank spec` (one string in the code, `HONEST_LIMITS_NOTE`).
- `build` writes a plain HTML file, and browsers sandbox those, so it can't save your answers. Use `serve` for anything you want graded.
- The "course" workspace (sources linked to cited objectives, a treatment picked per objective, next steps recommended from evidence) is a plan, not a feature. Pieces exist, and the contract is in `.planning/SOURCE-TO-COURSE.md`. Don't expect to drive it yet.
- There's a Tauri desktop shell under `src-tauri/`, but the packaged app isn't a finished thing.
- The repo carries a lot of planning docs and agent playbooks. I run it through AI agents, so it's noisy.

Contributing: `CONTRIBUTING.md`, then run `python3 scripts/preflight.py` before you push. Agents: `AGENTS.md`.

## License

MIT. Vendored third-party pieces (KaTeX, CodeMirror, Source Serif and some optional Python libraries) are pinned and listed in `VENDORED.md`.
