"""Sends one Telegram message when live satellites have new events. Does nothing until TELEGRAM_TOKEN and TELEGRAM_CHAT are set."""
import json, os, sys

import requests

import build


def message(cases):
    lines = [f"{c['sat']}: {c['signal'].lower()} read {c['actual']:g} {c['unit']}".rstrip() + f", expected {c['expected']:g}. Best guess: {c['cause']} ({c['confidence']} confidence)." for c in cases[:8]]
    if len(cases) > 8:
        lines.append(f"And {len(cases) - 8} more.")
    owner, _, repo = os.getenv("GITHUB_REPOSITORY", "").partition("/")
    return "\n".join(["New on Satellite Detective", *lines] + ([f"https://{owner}.github.io/{repo}/"] if repo else []))


def main():
    cases = json.loads(build.NEW.read_text()) if build.NEW.exists() else []
    token, chat = os.getenv("TELEGRAM_TOKEN"), os.getenv("TELEGRAM_CHAT")
    if not cases or not token or not chat:
        return print("No message sent: " + ("no new events" if not cases else "no Telegram secrets"))
    try:
        ok = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": chat, "text": message(cases)}, timeout=30).ok
    except requests.RequestException as e:
        sys.exit(f"Could not reach Telegram ({type(e).__name__}).")  # never print the error itself: it contains the token
    if not ok:
        sys.exit("Telegram refused the message. Check both secrets.")
    print(f"Sent {len(cases)} new event(s)")


if __name__ == "__main__":
    main()
