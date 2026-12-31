# FaultLab
AI agent that finds hidden faults in simulated circuits using limited measurements. Work in progress.
# FaultLab

An AI agent that finds hidden faults in simulated circuits by choosing its own measurements, like an engineer with a multimeter. Students will be able to try the same faults and compare their results with the AI.

**Status:** in progress. Started January 2027.

## How a round works
1. The server secretly adds a fault to a circuit.
2. The player, a student or the AI, sees only the healthy schematic and a symptom.
3. The player takes a limited number of measurements.
4. The player names the faulty part and explains why.
5. Normal code scores the answer. No AI does the scoring.

## Planned tech
ngspice, Python, FastAPI, PostgreSQL, MCP, React, TypeScript, Docker

## Setup
You need Python 3.10 or newer and [ngspice](https://ngspice.sourceforge.io/), the circuit simulator.

On a Mac with [Homebrew](https://brew.sh):

```
brew install ngspice
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest
```

On Ubuntu, use `sudo apt install ngspice` for the first line.

## Roadmap
- [ ] 5 circuits with faults added by code
- [ ] AI agent with measurement tools
- [ ] Website where students can play
- [ ] Compare students, AI models and a plain search program

## Results
None yet. They will be added once measured.
