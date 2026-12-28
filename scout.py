"""Finds live satellites worth watching: python scout.py [how many to try]
Asks SatNOGS for one page of packets per satellite and lists the ones that are heard often and decode well."""
import sys, time

import pandas as pd

import data


def main():
    limit = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    sats, note = data.satellites()
    if note:
        sys.exit(note)
    data.MAX_PAGES, rows = 1, []
    now = pd.Timestamp.now("UTC").tz_localize(None)
    for s in [s for s in sats if s["live"]][:limit]:
        try:
            data.refresh(s["id"])
            df = data.table(s["id"])
        except data.DataError as e:
            if "key" in str(e) or "reach" in str(e):
                sys.exit(str(e))
            continue
        except Exception:
            continue
        finally:
            time.sleep(1.5)
        days = max((df.index[-1] - df.index[0]).total_seconds() / 86400, 0.04)
        silent = (now - df.index[-1]).total_seconds() / 86400
        changing = [x["label"] for x in data.signals(s["id"]) if x["changes"]]
        if silent < 7 and len(changing) >= 3:
            rows.append((len(df) / days, silent, s["id"], s["name"], len(changing), ", ".join(changing[:3])))
    print("| NORAD id | Name | Packets a day | Last heard | Signals | Examples |\n|---|---|---|---|---|---|")
    for rate, silent, sat, name, n, examples in sorted(rows, reverse=True)[:25]:
        print(f"| {sat} | {name} | {rate:.0f} | {silent:.1f} days ago | {n} | {examples} |")


if __name__ == "__main__":
    main()
