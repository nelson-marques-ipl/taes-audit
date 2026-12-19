#!/usr/bin/env python3
"""Extrai sprints e user stories fechadas de vários boards do Jira Cloud.

Uso:
    export JIRA_EMAIL=...  JIRA_API_TOKEN=...
    python jira_sprints.py spaces.json

O JSON de entrada contém os URLs dos boards: {"boards": ["https://.../boards/1", ...]}
Todas as datas são devolvidas só como data (YYYY-MM-DD) no fuso horário de Lisboa.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, date
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from zoneinfo import ZoneInfo

import requests

LISBON = ZoneInfo("Europe/Lisbon")
DEFAULT_TYPES = "Story,User Story,História"


# ---------- HTTP ----------
class Jira:
    def __init__(self, base_url, email, token):
        self.base = base_url.rstrip("/")
        self.s = requests.Session()
        self.s.auth = (email, token)
        self.s.headers["Accept"] = "application/json"

    def get(self, path, **params):
        url = f"{self.base}{path}"
        for attempt in range(5):
            r = self.s.get(url, params=params, timeout=60)
            if r.status_code == 429:
                time.sleep(int(r.headers.get("Retry-After", 2 ** attempt)))
                continue
            r.raise_for_status()
            return r.json()
        r.raise_for_status()

    def paginate(self, path, key="values", **params):
        start = 0
        while True:
            data = self.get(path, startAt=start, maxResults=50, **params)
            items = data.get(key, [])
            yield from items
            start += len(items)
            if not items or data.get("isLast") or (
                "total" in data and start >= data["total"]
            ):
                return


# ---------- helpers ----------
def parse_board_url(url):
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    m = re.search(r"/boards/(\d+)", p.path)
    if m:
        return base, int(m.group(1))
    rv = parse_qs(p.query).get("rapidView")
    if rv:
        return base, int(rv[0])
    raise ValueError("o URL não é de um board (falta /boards/<id>)")


def to_lisbon_date(s):
    """Converte um timestamp do Jira para a data (date) em Lisboa."""
    if not s:
        return None
    s = re.sub(r"\.\d+", "", s)
    dt = datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")
    return dt.astimezone(LISBON).date()


def iso(d):
    return d.isoformat() if isinstance(d, date) else None


def closed_stories(jira, board_id, sprint, types):
    """Stories fechadas na sprint, com o mesmo critério do Sprint Report / burndown
    do Jira (lista "Completed issues"). Usa o endpoint interno do Jira Software."""
    data = jira.get(
        "/rest/greenhopper/1.0/rapid/charts/sprintreport",
        rapidViewId=board_id, sprintId=sprint["id"])
    completed = data.get("contents", {}).get("completedIssues", [])
    return [
        {"key": i["key"], "title": i.get("summary") or i.get("summaryHtml", "")}
        for i in completed
        if (i.get("typeName") or "").lower() in types
    ]


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("boards_file", help="JSON com os URLs dos boards")
    ap.add_argument("--out", default="output/sprints.json", help="ficheiro JSON de saída")
    ap.add_argument("--issue-types", default=DEFAULT_TYPES,
                    help=f"tipos considerados user story (default: {DEFAULT_TYPES})")
    args = ap.parse_args()

    email, token = os.getenv("JIRA_EMAIL"), os.getenv("JIRA_API_TOKEN")
    if not email or not token:
        sys.exit("Define JIRA_EMAIL e JIRA_API_TOKEN (Codespaces secrets ou variáveis de ambiente).")

    cfg = json.loads(Path(args.boards_file).read_text(encoding="utf-8"))
    urls = cfg if isinstance(cfg, list) else cfg.get("boards") or cfg.get("spaces") or []
    types = {t.strip().lower() for t in args.issue_types.split(",")}

    clients, results = {}, []
    for url in urls:
        try:
            base, board_id = parse_board_url(url)
            jira = clients.setdefault(base, Jira(base, email, token))
            board = jira.get(f"/rest/agile/1.0/board/{board_id}")
            raw_sprints = list(jira.paginate(
                f"/rest/agile/1.0/board/{board_id}/sprint",
                state="active,closed,future"))
        except Exception as e:
            print(f"[ERRO] {url}: {e}", file=sys.stderr)
            continue

        print(f"→ board {board_id} ({board.get('name')})")
        sprints = []
        for sp in raw_sprints:
            stories = closed_stories(jira, board_id, sp, types)
            sprints.append({
                "sprint_id": sp["id"],
                "title": sp["name"],
                "state": sp["state"],
                "start_date": iso(to_lisbon_date(sp.get("startDate"))),
                "end_date": iso(to_lisbon_date(sp.get("endDate"))),
                "actual_end_date": iso(to_lisbon_date(sp.get("completeDate"))),
                "closed_stories": stories,
            })
            print(f"  {sp['name']}: {len(stories)} stories fechadas")

        results.append({
            "board_url": url,
            "board_id": board_id,
            "board_name": board.get("name"),
            "sprints": sprints,
        })

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nConcluído: {len(results)} boards → {out}")


if __name__ == "__main__":
    main()
