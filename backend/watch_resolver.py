"""
watch_resolver.py  —  Live resolver diagnostic monitor for PrescriptIQ.

Run this in a separate terminal alongside uvicorn:
    python watch_resolver.py

It tails stdout/stderr of the running uvicorn process (via a log file pipe),
OR can be pointed at uvicorn if you redirect output to a file.

Usage with file redirect:
    uvicorn main:app --reload > server.log 2>&1
    python watch_resolver.py server.log

Usage without redirect (reads from stdin):
    python -m uvicorn main:app --reload 2>&1 | python watch_resolver.py
"""
import sys
import re
import time
from datetime import datetime

# ── Patterns to capture ────────────────────────────────────────────────────
SCAN_START   = re.compile(r"\[OCR\] Extracted (\d+) medicines")
SCAN_DONE    = re.compile(r"\[OCR\] Done: (\d+) medicines")
RESOLVE_IN   = re.compile(r"\[Resolve\] Processing: '(.+?)' \(matching via: '(.+?)'\)")
RESOLVE_DONE = re.compile(r"\[Resolve\] Done: '(.+?)' → match=(\S+) \| JA=(\S+) \| NPPA=(\S+)")
EXACT        = re.compile(r"\[Resolver\] (True exact|Normalized exact|INN normalized): '(.+?)' → '(.+?)'")
FUZZY_MATCH  = re.compile(r"\[Resolver\] Fuzzy (\w+): '(.+?)' -> '(.+?)' \(score=([\d.]+)")
BLOCK_TOKEN  = re.compile(r"\[Resolver\] Token plausibility FAILED: '(.+?)' vs '(.+?)'")
BLOCK_SHORT  = re.compile(r"\[Resolver\] Input '(.+?)' too short for fuzzy")
VALIDATOR    = re.compile(r"\[MatchValidator\] (ACCEPTED|REJECTED) '(.+?)' → '(.+?)' score=([\d.]+)")
CONSENSUS    = re.compile(r"\[Consensus\] (\w+): '(.+?)' \+ '(.+?)' → '(.+?)' \(score=([\d.]+)\)")
JA_MATCH     = re.compile(r"\[Resolver\] JA match: (.+?) → (.+?) \(score=([\d.]+)\)")
JA_NO_MATCH  = re.compile(r"\[Resolver\] No JA match for salt='(.+?)'")
ERROR        = re.compile(r"\[ERROR\]|Traceback|ValueError|TypeError")
DUAL_START   = re.compile(r"POST /api/ocr/dual")
SIMPLE_START = re.compile(r"POST /api/ocr HTTP")

RESET  = "\033[0m"
BOLD   = "\033[1m"
GREEN  = "\033[92m"
YELLOW = "\033[93m"
RED    = "\033[91m"
CYAN   = "\033[96m"
MAGENTA = "\033[95m"
DIM    = "\033[2m"


def fmt_confidence(conf: str) -> str:
    if conf in ("high", "found"):
        return f"{GREEN}{conf}{RESET}"
    if conf in ("medium", "fuzzy_confirmed"):
        return f"{YELLOW}{conf}{RESET}"
    if conf in ("none", "not found", "unresolved"):
        return f"{RED}{conf}{RESET}"
    return f"{CYAN}{conf}{RESET}"


def process_line(line: str):
    line = line.rstrip()

    # ── Dual vs simple scan ───────────────────────────────────────────────
    if DUAL_START.search(line):
        print(f"\n{'='*60}")
        print(f"{BOLD}{CYAN}📷  NEW SCAN  [DUAL / Consensus]{RESET}")
        print(f"{'='*60}")
        return

    if SIMPLE_START.search(line):
        print(f"\n{'='*60}")
        print(f"{BOLD}{CYAN}📷  NEW SCAN  [Simple OCR]{RESET}")
        print(f"{'='*60}")
        return

    # ── OCR extraction ────────────────────────────────────────────────────
    m = SCAN_START.search(line)
    if m:
        print(f"  {BOLD}OCR extracted {m.group(1)} medicines{RESET}")
        return

    # ── Per-medicine resolution ───────────────────────────────────────────
    m = RESOLVE_IN.search(line)
    if m:
        print(f"\n  ┌─ {BOLD}Resolving:{RESET} '{m.group(1)}'")
        return

    m = EXACT.search(line)
    if m:
        print(f"  │  {GREEN}✔ {m.group(1)}{RESET}: '{m.group(2)}' → '{m.group(3)}'")
        return

    m = FUZZY_MATCH.search(line)
    if m:
        state, inp, match, score = m.group(1), m.group(2), m.group(3), float(m.group(4))
        color = GREEN if score >= 0.90 else YELLOW if score >= 0.78 else RED
        print(f"  │  {color}~ Fuzzy ({state}){RESET}: '{inp}' → '{match}' [{score:.0%}]")
        return

    m = BLOCK_TOKEN.search(line)
    if m:
        print(f"  │  {RED}✘ Blocked (token plausibility):{RESET} '{m.group(1)}' ≠ '{m.group(2)}'")
        return

    m = BLOCK_SHORT.search(line)
    if m:
        print(f"  │  {RED}✘ Blocked (too short):{RESET} '{m.group(1)}'")
        return

    m = VALIDATOR.search(line)
    if m:
        verdict, inp, match, score = m.group(1), m.group(2), m.group(3), m.group(4)
        color = GREEN if verdict == "ACCEPTED" else RED
        print(f"  │  {color}{'✔' if verdict=='ACCEPTED' else '✘'} Validator {verdict}:{RESET} '{match}' [{score}]")
        return

    m = JA_MATCH.search(line)
    if m:
        print(f"  │  {GREEN}💊 JA generic:{RESET} {m.group(1)} → {m.group(2)} [{float(m.group(3)):.0f}pts]")
        return

    m = JA_NO_MATCH.search(line)
    if m:
        print(f"  │  {DIM}💊 No JA match for '{m.group(1)}'{RESET}")
        return

    m = RESOLVE_DONE.search(line)
    if m:
        name, match, ja, nppa = m.group(1), m.group(2), m.group(3), m.group(4)
        print(f"  └─ {BOLD}Result:{RESET} match={fmt_confidence(match)} | JA={fmt_confidence(ja)} | NPPA={fmt_confidence(nppa)}")
        return

    # ── Consensus events ──────────────────────────────────────────────────
    m = CONSENSUS.search(line)
    if m:
        state, a, b, result, score = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        color = GREEN if state.upper() == "AGREE" else YELLOW
        print(f"  {color}⚡ Consensus {state}:{RESET} '{a}' + '{b}' → '{result}' [{score}]")
        return

    # ── Errors ────────────────────────────────────────────────────────────
    if ERROR.search(line):
        print(f"  {RED}{BOLD}⚠  {line}{RESET}")
        return


def main():
    source = open(sys.argv[1]) if len(sys.argv) > 1 else sys.stdin
    print(f"{BOLD}PrescriptIQ Resolver Monitor{RESET} — watching for scans…")
    print(f"{DIM}(Run: python -m uvicorn main:app --reload 2>&1 | python watch_resolver.py){RESET}\n")
    try:
        while True:
            line = source.readline()
            if not line:
                time.sleep(0.1)
                continue
            process_line(line)
    except KeyboardInterrupt:
        print("\n\nMonitor stopped.")


if __name__ == "__main__":
    main()
