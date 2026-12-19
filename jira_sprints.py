#!/usr/bin/env python3
"""Extrai sprints e user stories fechadas de vários spaces (projetos/boards) do Jira Cloud.

Uso:
    export JIRA_EMAIL=...  JIRA_API_TOKEN=...
    python jira_sprints.py spaces.json
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse, parse_qs

import requests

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
def parse_space_url(url):
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    m = re.search(r"/projects/([A-Za-z0-9_]+)", p.path)
    project = m.group(1) if m else None
    m = re.search(r"/boards/(\d+)", p.path)
    board = int(m.group(1)) if m else None
    if board is None:
        rv = parse_qs(p.query).get("rapidView")
        board = int(rv[0]) if rv else None
    return base, project, board


def parse_dt(s):
    if not s:
        return None
    s = re.sub(r"\.\d+", "", s)
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")


def fmt(s):
    return s[:16].replace("T", " ") if s else ""


def get_boards(jira, project, board_id):
    if board_id:
        b = jira.get(f"/rest/agile/1.0/board/{board_id}")
        return [b]
    if not project:
        raise ValueError("URL sem projeto nem board — não consigo identificar o space")
    return list(jira.paginate("/rest/agile/1.0/board", type="scrum", projectKeyOrId=project))


def closed_stories(jira, sprint, types, use_resolution_filter):
    complete = parse_dt(sprint.get("completeDate"))
    out = []
    for i in jira.paginate(
        f"/rest/agile/1.0/sprint/{sprint['id']}/issue",
        key="issues",
        fields="summary,issuetype,status,resolutiondate",
    ):
        f = i["fields"]
        if f["issuetype"]["name"].lower() not in types:
            continue
        if f["status"]["statusCategory"]["key"] != "done":
            continue
        if use_resolution_filter and complete:
            res = parse_dt(f.get("resolutiondate"))
            if not res or res > complete:
                continue  # fechada depois do fim da sprint
        out.append({"key": i["key"], "title": f["summary"]})
    return out


# ---------- main ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spaces_file", help="JSON com os URLs dos spaces")
    ap.add_argument("--out", default="output", help="pasta de saída")
    ap.add_argument("--issue-types", default=DEFAULT_TYPES,
                    help=f"tipos considerados user story (default: {DEFAULT_TYPES})")
    ap.add_argument("--no-resolution-filter", action="store_true",
                    help="não filtrar stories resolvidas depois do fim da sprint")
    args = ap.parse_args()

    email, token = os.getenv("JIRA_EMAIL"), os.getenv("JIRA_API_TOKEN")
    if not email or not token:
        sys.exit("Define JIRA_EMAIL e JIRA_API_TOKEN (Codespaces secrets ou variáveis de ambiente).")

    cfg = json.loads(Path(args.spaces_file).read_text(encoding="utf-8"))
    urls = cfg["spaces"] if isinstance(cfg, dict) else cfg
    types = {t.strip().lower() for t in args.issue_types.split(",")}

    results, clients = [], {}
    for url in urls:
        try:
            base, project, board_id = parse_space_url(url)
            jira = clients.setdefault(base, Jira(base, email, token))
            boards = get_boards(jira, project, board_id)
        except Exception as e:
            print(f"[ERRO] {url}: {e}", file=sys.stderr)
            continue

        for b in boards:
            print(f"→ {url} | board {b['id']} ({b.get('name')})")
            try:
                sprints = list(jira.paginate(
                    f"/rest/agile/1.0/board/{b['id']}/sprint",
                    state="active,closed,future"))
            except requests.HTTPError as e:
                print(f"  [AVISO] board {b['id']} sem sprints ({e})", file=sys.stderr)
                continue
            for sp in sprints:
                stories = closed_stories(jira, sp, types, not args.no_resolution_filter)
                results.append({
                    "space_url": url,
                    "board_id": b["id"],
                    "board_name": b.get("name"),
                    "sprint_id": sp["id"],
                    "title": sp["name"],
                    "state": sp["state"],
                    "start_date": sp.get("startDate"),
                    "end_date": sp.get("endDate"),
                    "actual_start_date": sp.get("startDate"),
                    "actual_end_date": sp.get("completeDate"),
                    "closed_stories": stories,
                })
                print(f"  {sp['name']}: {len(stories)} stories fechadas")

    out = Path(args.out)
    out.mkdir(exist_ok=True)
    (out / "sprints.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")

    cols = ["space_url", "board", "sprint", "estado", "data_inicio", "data_fim",
            "data_inicio_real", "data_fim_real", "story_key", "story_titulo"]
    with open(out / "sprints.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        for r in results:
            base = [r["space_url"], r["board_name"], r["title"], r["state"],
                    fmt(r["start_date"]), fmt(r["end_date"]),
                    fmt(r["actual_start_date"]), fmt(r["actual_end_date"])]
            if r["closed_stories"]:
                for s in r["closed_stories"]:
                    w.writerow(base + [s["key"], s["title"]])
            else:
                w.writerow(base + ["", ""])

    print(f"\nConcluído: {len(results)} sprints → {out/'sprints.json'} e {out/'sprints.csv'}")


if __name__ == "__main__":
    main()
