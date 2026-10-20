"""End-to-end API verification against a live uvicorn server.

Uses the seeded demo set so it makes no paid upstream calls.

    python scripts/verify_api.py                 # defaults to 127.0.0.1:8000
    python scripts/verify_api.py http://127.0.0.1:8811
    PAPER_GLANCE_BASE=http://127.0.0.1:8811 python scripts/verify_api.py

The base URL must be overridable. It used to be a hardcoded literal, which
meant the test runner -- which starts its own uvicorn on an isolated port to
avoid colliding with a running dev session -- was silently verifying whatever
stale server happened to hold :8000 instead of the one it had just booted.
"""

from __future__ import annotations

import json
import os
import sys
import time

import httpx

BASE = (
    (sys.argv[1] if len(sys.argv) > 1 else None)
    or os.environ.get("PAPER_GLANCE_BASE")
    or os.environ.get("PG_BASE_URL")
    or "http://127.0.0.1:8000"
).rstrip("/")

fails = []


def check(label, condition, detail=""):
    mark = "PASS" if condition else "FAIL"
    if not condition:
        fails.append(f"{label}: {detail}")
    print(f"  [{mark}] {label}" + (f" -- {detail}" if detail and not condition else ""))


def main():
    with httpx.Client(base_url=BASE, timeout=20) as c:
        print("\n== health ==")
        r = c.get("/api/health")
        check("health 200", r.status_code == 200, r.text[:200])
        body = r.json()
        check("status ok", body.get("status") == "ok")
        check("cost is declared free", "none" in body.get("cost", "").lower())
        check("storage wired", "sets" in body.get("storage", {}))
        check("seven keyless sources", len(body.get("sources", [])) == 7)
        source_ids = {s.get("id") for s in body.get("sources", [])}
        check("openreview present", "openreview" in source_ids, str(source_ids))
        check("inspire present", "inspire" in source_ids, str(source_ids))
        check("no metered source", all(not s.get("metered", False) for s in body["sources"]))
        check("openalex absent", "openalex" not in json.dumps(body).lower())

        print("\n== sets ==")
        r = c.get("/api/sets")
        check("list sets 200", r.status_code == 200, r.text[:200])
        sets = r.json()["sets"]
        check("demo set present", len(sets) >= 1, f"got {len(sets)}")
        if not sets:
            print("\nABORT: no sets. Run: python -m scripts.seed_demo")
            return 1
        set_id = sets[0]["id"]
        check("summary has paper_count", sets[0]["paper_count"] > 0, str(sets[0]))
        check("summary has clusters", sets[0]["clusters"] > 0, str(sets[0]))

        print("\n== set detail + glance ==")
        r = c.get(f"/api/sets/{set_id}")
        check("get set 200", r.status_code == 200, r.text[:200])
        data = r.json()
        check("papers returned", len(data["papers"]) == sets[0]["paper_count"])
        glance = data["glance"]
        check("glance computed", glance["paper_count"] == len(data["papers"]))
        check("glance has clusters", len(glance["clusters"]) >= 2, str(glance["clusters"])[:200])
        check("glance totals citations", glance["total_citations"] > 0, str(glance["total_citations"]))
        check("glance year span", glance["year_min"] <= glance["year_max"], str(glance)[:200])
        check("glance top_cited present", glance["top_cited"] is not None)

        paper = data["papers"][0]
        check("paper has venue name", bool(paper.get("venue", {}).get("name")), json.dumps(paper.get("venue"))[:120])
        check("paper has a venue name", bool(paper["venue"].get("name")))
        check("paper has subfield", bool(paper.get("subfield")), str(paper.get("subfield")))
        check("authors parsed", len(paper.get("authors", [])) > 0)
        check("no placeholder strings leaked", "Unknown" not in json.dumps(data), "'Unknown' found in payload")

        print("\n== export ==")
        for fmt, needle in [("bibtex", "@"), ("ris", "TY  -"), ("csv", "title,"), ("md", "#")]:
            r = c.get(f"/api/sets/{set_id}/export", params={"format": fmt})
            check(f"export {fmt} 200", r.status_code == 200, r.text[:200])
            check(f"export {fmt} non-empty", len(r.text) > 100, f"{len(r.text)} chars")
            check(f"export {fmt} content", needle in r.text, r.text[:80])
            check(f"export {fmt} attachment header", "attachment" in r.headers.get("content-disposition", ""))

        print("\n== error handling ==")
        r = c.get("/api/sets/does-not-exist")
        check("missing set 404", r.status_code == 404, str(r.status_code))

        r = c.get("/api/search", params={"topic": "ab", "min_year": 2024, "max_year": 2020})
        check("inverted years 400", r.status_code == 400, str(r.status_code))

        r = c.get("/api/search", params={"topic": "diffusion", "sort": "bogus"})
        check("bad sort rejected", r.status_code == 422, str(r.status_code))

        r = c.get("/api/works/not-a-number/pdf")
        check("non-numeric work id rejected", r.status_code in (400, 404), str(r.status_code))

        r = c.get("/api/works/..%2F..%2FWindows%2Fwin.ini/pdf")
        check("traversal attempt rejected", r.status_code in (400, 404), str(r.status_code))

        r = c.post("/api/glance", json={"papers": data["papers"]})
        check("glance endpoint 200", r.status_code == 200, r.text[:200])
        check("glance matches", r.json()["paper_count"] == len(data["papers"]))

        r = c.post("/api/sets", json={"name": "", "papers": []})
        check("empty set name rejected", r.status_code == 422, str(r.status_code))

        print("\n== create + delete roundtrip ==")
        r = c.post("/api/sets", json={"name": "Temp verification set",
                                      "query": "test",
                                      "papers": data["papers"][:3]})
        check("create 201", r.status_code == 201, r.text[:200])
        temp_id = r.json()["id"] if r.status_code == 201 else None
        if temp_id:
            r = c.patch(f"/api/sets/{temp_id}", json={"name": "Renamed"})
            check("rename 200", r.status_code == 200)
            check("rename applied", r.json()["name"] == "Renamed", r.json().get("name"))
            r = c.delete(f"/api/sets/{temp_id}")
            check("delete 200", r.status_code == 200, r.text[:120])
            r = c.get(f"/api/sets/{temp_id}")
            check("deleted set gone", r.status_code == 404, str(r.status_code))

        print("\n== cors ==")
        r = c.get("/api/health", headers={"Origin": "http://localhost:5173"})
        check("localhost origin allowed", "access-control-allow-origin" in {k.lower() for k in r.headers},
              str(dict(r.headers)))
        r = c.get("/api/health", headers={"Origin": "https://evil.example.com"})
        check("foreign origin NOT reflected",
              r.headers.get("access-control-allow-origin") is None,
              str(r.headers.get("access-control-allow-origin")))

        print("\n== frontend serving ==")
        r = c.get("/")
        check("spa served at /", r.status_code == 200, str(r.status_code))
        check("spa is html", "text/html" in r.headers.get("content-type", ""),
              r.headers.get("content-type"))
        r = c.get("/api/definitely-not-a-route")
        check("unknown api route 404", r.status_code == 404, str(r.status_code))
    print("\n" + "=" * 58)
    print(f"target: {BASE}")
    if fails:
        print(f"{len(fails)} FAILURE(S):")
        for f in fails:
            print("  -", f)
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
