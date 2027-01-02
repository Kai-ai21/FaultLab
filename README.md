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
You need Python 3.11 or newer and [ngspice](https://ngspice.sourceforge.io/), the circuit simulator.

On a Mac with [Homebrew](https://brew.sh):

```
brew install ngspice
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest
```

On Ubuntu, use `sudo apt install ngspice` for the first line.

## The 6 tools
One run of the MCP server is one round. An AI app starts it and uses these tools:

| Tool | What it does | Cost |
|---|---|---|
| `get_schematic` | Shows the healthy circuit, the test points and the symptom | free |
| `measure_voltage` | DC voltage at a test point | 1 measurement |
| `measure_waveform` | Lowest and highest voltage, frequency and shape of a wave | 1 measurement |
| `measure_resistance` | Resistance between two points, with the power off | 1 measurement |
| `simulate_guess` | The readings a guessed fault would give | free |
| `submit_diagnosis` | The final answer. It ends the round | free |

```
python -m server.mcp_server --circuit voltage_divider --seed 7
```

It waits for an AI app to connect, so it prints nothing by itself. Leave out both options for a random round. Scores go to `results.jsonl`, and the AI is never told its score.

## The AI agent
The main loop is in `agent/loop.py`. Each turn, the AI reads the round so far and picks a tool, and the code runs that tool and adds the result. This repeats until the AI submits an answer or uses all its turns (20 by default).

Try it first with the fake AI. It follows a fixed script, so it is free and needs no API key, but it only guesses:

```
python -m agent.play --circuit all
python -m server.report
```

The first line plays one round on each of the 5 circuits. The second shows the score, measurements and cost of every round. Every step is saved in the `rounds/` folder. Scores from the fake AI go to their own file there and never count as results.

### Play with a real AI
| Model | API key | Price for 1 million tokens (2 January 2027) |
|---|---|---|
| `gpt-oss-120b` on Groq | `GROQ_API_KEY` | $0.33 in, $0.71 out. Groq also has a free plan |
| `gemini-3.5-flash-lite` | `GEMINI_API_KEY` | $0.30 in, $2.50 out. Google also has a free plan |
| `gpt-6-luna` | `OPENAI_API_KEY` | $0.10 in, $0.50 out |

1. Make a Groq key at [console.groq.com/keys](https://console.groq.com/keys). Stay on the Free plan, and Groq cannot charge you.
2. Give the key to your terminal. This asks for it without showing it or saving it, and it is gone when you close the window:

```
read -s "GROQ_API_KEY?Paste the key, then press Enter: " && export GROQ_API_KEY
```

3. Play, then see the scores:

```
python -m agent.play --model gpt-oss-120b --circuit all
python -m server.report --model gpt-oss-120b
```

Step 2 is for zsh, the normal terminal on a Mac. In bash, use `read -rsp "Paste the key, then press Enter: " GROQ_API_KEY && export GROQ_API_KEY`.

The free plan allows only a few thousand tokens per minute, so a round may stop and wait for up to a minute. That is normal.

To use Gemini, make a key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and use `GEMINI_API_KEY` in step 2. On Google's free plan, Google may use what you send to improve its products. This project sends only circuits and readings.

Never put a key in the code, in a commit or in a chat.

Another model from Groq, Google or OpenAI is one line in the table in `agent/chat_model.py`.

## Roadmap
- [x] 5 circuits with faults added by code
- [x] Game rounds, scoring and 6 measurement tools
- [x] The agent's main loop, tested with a fake AI
- [x] Full rounds with a real AI
- [ ] Website where students can play
- [ ] Compare students, AI models and a plain search program

## Results
No full comparison yet. In a first try on 2 January 2027, `gpt-oss-120b` played one round on each circuit. It found the fault in 3 of 5 rounds and used 3.8 measurements on average. Five rounds are too few to say how good it is.
