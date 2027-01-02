# FaultLab

An AI agent finds hidden faults in simulated circuits using limited measurements. Students can try the same faults.

## Rules that must not break

- The AI player never sees the faulty netlist, the round's fault list or the answer. Code in `agent/` must not import `faults/` or `simulator/`, and no tool output or error message may leak the fault.
- Faulty circuits are simulated on the server, never in the browser.
- Normal code does the scoring, not an AI.
- Never invent results, users or accuracy numbers. Write [X] until measured.
- Keep some test cases aside, and don't use them while improving the agent.
- Never call the project the first of its kind.
- Never put API keys in code or on GitHub.

## Folders

- `circuits/`: the healthy circuits
- `faults/`: code that breaks a part
- `simulator/`: runs ngspice
- `agent/`: the AI agent. It reaches the tools only through MCP
- `server/`: game rounds, scoring and the 6 MCP tools, which need the hidden fault
- `web/`: the website
- `tests/`: pytest tests

## Commands

- Install ngspice: `brew install ngspice` (Mac) or `sudo apt install ngspice` (Ubuntu)
- Install Python packages: `python -m pip install -r requirements-dev.txt`
- Run tests: `python -m pytest`
- Play a round on each circuit with the fake AI (free): `python -m agent.play --circuit all`
- Play with a real AI (needs an API key, see README.md): add `--model gemini-3.5-flash-lite`
- See the scores, measurements and cost: `python -m server.report --model NAME`

## How we work

- Explain the circuit theory before coding each circuit.
- Use simple English and short replies, one step at a time.
- Branch from `main` and open a pull request. Only Kai merges.
- Say clearly which tests were run and which were not.
