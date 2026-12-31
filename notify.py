"""Sends one Telegram message when live satellites have new events: python notify.py new_cases.json
Does nothing until TELEGRAM_TOKEN and TELEGRAM_CHAT are set. Uses only Python itself, so nothing has to be installed."""
import json, os, sys, urllib.error, urllib.request
from pathlib import Path


def message(cases):
    lines = [f"{c['sat']}: {c['signal'].lower()} read {c['actual']:g} {c['unit']}".rstrip() + f", expected {c['expected']:g}. Best guess: {c['cause']} ({c['confidence']} confidence)." for c in cases[:8]]
    if len(cases) > 8:
        lines.append(f"And {len(cases) - 8} more.")
    owner, _, repo = os.getenv("GITHUB_REPOSITORY", "").partition("/")
    return "\n".join(["New on Satellite Detective", *lines] + ([f"https://{owner}.github.io/{repo}/"] if repo else []))


def main(path):
    cases = json.loads(Path(path).read_text()) if Path(path).exists() else []
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT")
    if not cases or not token or not chat:
        return print("No message sent: " + ("no new events" if not cases else "no Telegram secrets"))
    request = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", json.dumps({"chat_id": chat, "text": message(cases)}).encode(),
                                     {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=30).close()
    except urllib.error.HTTPError:
        sys.exit("Telegram refused the message. Check both secrets.")
    except Exception as e:
        sys.exit(f"Could not reach Telegram ({type(e).__name__}).")  # never print the error itself: it can contain the token
    print(f"Sent {len(cases)} new event(s)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cache/new_cases.json")
