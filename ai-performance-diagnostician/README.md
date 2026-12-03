# AI Performance Diagnostician

Answers "why is my laptop slow?" — gathers CPU/RAM/swap/disk metrics and the
top resource-consuming processes, runs a rule-based diagnosis, and (if
`ANTHROPIC_API_KEY` is set) asks Claude to turn that into a plain-language
explanation with ranked fixes.

## Usage
```bash
pip install -r requirements.txt
python diagnose.py
```

Set `ANTHROPIC_API_KEY` in the environment for the natural-language
explanation; without it, the rule-based diagnosis (same underlying data)
is printed directly.
