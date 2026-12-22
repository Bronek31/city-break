"""Send Web Push notifications about new pearls to the phones that subscribed on the site.

Run by the daily workflow after the scan is committed:  python -m citybreak.notify
Manual check that a phone gets anything:                python -m citybreak.notify --test

Environment: VAPID_PRIVATE_KEY (base64url raw P-256 key; the public half is VAPID_PUBLIC in
site/app.js), PUSH_PHONE_1, PUSH_PHONE_2 (PushSubscription JSON copied from the site).
Actions logs are public and a subscription endpoint lets anyone push to that phone, so
errors are reported without the endpoint or the exception text.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date
from pathlib import Path

SITE = "https://bronek31.github.io/city-break/"
OUT = Path(__file__).resolve().parent.parent / "site" / "trips.json"
MAX_SINGLE = 3  # more new pearls than this -> one summary message


def messages(data: dict) -> list[dict]:
    new = [t for t in data.get("trips", []) if t["id"] in set(data.get("new_pearls", []))]
    new.sort(key=lambda t: t["total"])
    n = data.get("scanned_for", 2)
    if len(new) > MAX_SINGLE:
        cities = ", ".join(dict.fromkeys(t["city"] for t in new))
        return [{"title": f"{len(new)} nowych okazji", "body": f"{cities}. Od {round(new[0]['total'] * n)} zł za {n} osoby.",
                 "url": SITE, "tag": "pearls"}]
    return [{"title": f"{'Perełka' if t.get('pearl') else 'Tani lot'}: {t['city']}",
             "body": f"{t['out_dep'][8:10]}.{t['out_dep'][5:7]}–{t['in_dep'][8:10]}.{t['in_dep'][5:7]}, "
                     f"{round(t['total'] * n)} zł za {n} osoby od drzwi do drzwi"
                     f"{', ' + str(round((1 - t['vs_median']) * 100)) + '% taniej niż zwykle' if t.get('vs_median', 1) < 1 and t.get('median_n', 0) >= 3 else ''}",
             "url": f"{SITE}#t={t['id']}", "tag": t["id"]} for t in new]


def phones() -> list[tuple[str, dict]]:
    out = []
    for name in ("PUSH_PHONE_1", "PUSH_PHONE_2"):
        raw = os.environ.get(name, "").strip()
        if not raw:
            continue
        try:
            sub = json.loads(raw)
            assert sub["endpoint"] and sub["keys"]["p256dh"] and sub["keys"]["auth"]
            out.append((name, sub))
        except (ValueError, KeyError, TypeError, AssertionError):
            print(f"{name}: not a PushSubscription JSON, skipped")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", action="store_true")
    args = ap.parse_args()
    key = os.environ.get("VAPID_PRIVATE_KEY", "").strip()
    subs = phones()
    if not key or not subs:
        print("no VAPID key or no subscribed phone, nothing sent")
        return 1 if args.test else 0
    if args.test:
        msgs = [{"title": "City Break", "body": "Powiadomienia działają.", "url": SITE, "tag": "test"}]
    else:
        data = json.loads(OUT.read_text(encoding="utf-8"))
        if data.get("generated_at", "")[:10] != date.today().isoformat():
            print("trips.json is not from today's scan (scan kept old data), nothing sent")
            return 0
        msgs = messages(data)
    if not msgs:
        print("no new pearls, nothing sent")
        return 0
    from pywebpush import WebPushException, webpush
    failed = 0
    for name, sub in subs:
        for m in msgs:
            try:
                webpush(subscription_info=sub, data=json.dumps(m, ensure_ascii=False),
                        vapid_private_key=key, vapid_claims={"sub": "https://bronek31.github.io"},  # host only: py_vapid rejects a path
                        ttl=12 * 3600)
            except WebPushException as e:
                failed += 1
                code = getattr(e.response, "status_code", "?")
                print(f"{name}: push failed (HTTP {code})" + (" - subscription expired, subscribe again on the site" if code in (404, 410) else ""))
                break
            except Exception as e:  # noqa: BLE001 - never leak the endpoint into public logs
                failed += 1
                print(f"{name}: push failed ({type(e).__name__})")
                break
    print(f"{len(msgs)} message(s) to {len(subs)} phone(s), {failed} failed")
    return 1 if failed else 0  # a red run (GitHub e-mails the owner) instead of alerts lost in silence


if __name__ == "__main__":
    sys.exit(main())
