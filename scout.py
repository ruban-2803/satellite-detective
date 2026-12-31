"""Finds live satellites worth watching: python scout.py [how many to try]
SatNOGS allows 6 requests a minute, so this takes about 20 to 30 minutes."""
import sys

import pandas as pd

import data

DAYS = 7


def look(sat):
    """Last heard, and on how many of the last days. None if it is silent."""
    con = data._db()
    now = data.utc_now()
    heard, day = set(), 0
    while day < DAYS:
        rows = data.packets(sat, now - pd.Timedelta(days=DAYS), now - pd.Timedelta(days=day))
        if not rows:
            break
        con.executemany("insert or ignore into frames(sat, t, frame) values(?,?,?)", rows)
        con.commit()
        ages = [(now - pd.Timestamp(t)).total_seconds() / 86400 for _, t, _ in rows]
        if day == 0 and min(ages) > 2:
            break  # silent for two days, so not worth more requests
        heard |= {int(a) for a in ages}
        day = int(max(ages)) + 1  # jump over the days this page covered
    con.close()
    return len(heard)


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    sats, note = data.satellites()
    if note:
        sys.exit(note)
    rows, tried, limited = [], 0, 0
    for s in [s for s in sats if s["live"]][:limit]:
        try:
            days = look(s["id"])
            print(f"{s['name']}: heard on {days} days", file=sys.stderr, flush=True)  # progress, not part of the table
            tried, limited = tried + 1, 0
            if days < 2:
                continue
            useful = [x["label"] for x in data.signals(s["id"]) if x["changes"] and not x["counter"]]
        except data.DataError as e:
            if "key" in str(e) or "reach" in str(e):
                sys.exit(str(e))
            limited += "limiting" in str(e)
            if limited == 3:
                print("SatNOGS stopped answering, so this list is not complete. Try again in an hour.\n")
                break
            continue
        except Exception:
            continue
        if len(useful) >= 3:
            rows.append((days, len(useful), s["id"], s["name"], ", ".join(useful[:4])))
    print(f"Tried {tried} satellites. The best ones are heard every day and have several useful signals.\n")
    print(f"| NORAD id | Name | Days heard, last {DAYS} | Useful signals | Examples |\n|---|---|---|---|---|")
    rows.sort(reverse=True)
    for days, n, sat, name, examples in rows[:25]:
        print(f"| {sat} | {name} | {days} | {n} | {examples} |")
    if rows:
        print("\nLines for `watchlist.json`, for the first three:\n\n```json")
        print(",\n".join(f'{{ "id": "{sat}", "name": "{name}" }}' for _, _, sat, name, _ in rows[:3]) + "\n```")


if __name__ == "__main__":
    main()
