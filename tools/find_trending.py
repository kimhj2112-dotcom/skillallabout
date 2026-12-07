# -*- coding: utf-8 -*-
"""요즘 뜨는 Claude 스킬 후보 찾기 (GitHub 검색 · gh CLI 필요)

사용법:  python tools/find_trending.py [--days 90] [--limit 30]
- 최근 N일 안에 만들어진 저장소 중 별이 많은 스킬 저장소를 찾고
- 실제로 SKILL.md 가 있는지 확인한 뒤
- 이미 사이트에 있는 주소는 빼고
- data/trending_candidates.json 에 후보를 저장한다 (사이트에는 바로 안 들어감).

후보를 보고 고른 것만 data/gemini/YYYY-MM-DD-trend.json 에 한국어 설명과 함께 넣은 뒤
python tools/build_skills.py 를 실행하면 '새로 들어온' 탭에 '🔥 요즘 뜨는' 회차로 보인다.
"""
import argparse, datetime, glob, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUERIES = ["topic:claude-skills", "topic:agent-skills", "claude skill in:name,description",
           "SKILL.md claude in:readme"]
# 사이트에 싣지 않을 종류 (성인물, 계정 제재 회피, 사진 위치 추적, 미러/불법 복제 등)
BLOCK = ["nsfw", "防封", "geo-sleuth", "mirror", "破甲", "tears of the kingdom", "breath of the wild", "sexy", "day trading", "trader", "reverse engineer", "x402", "usdc"]


def gh(*args):
    r = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        return None
    return json.loads(r.stdout) if r.stdout.strip() else None


def known_urls():
    try:
        data = json.load(open(os.path.join(ROOT, "data", "skills.json"), encoding="utf-8"))
    except FileNotFoundError:
        return set()
    out = set()
    for s in data["skills"]:
        u = s.get("url", "")
        if u.startswith("https://github.com/"):
            out.add("/".join(u.split("/")[3:5]).lower())
    # 예전 회차에서 뺀 저장소도 다시 후보로 올리지 않는다
    for f in glob.glob(os.path.join(ROOT, "data", "gemini", "*.json")):
        for r in json.load(open(f, encoding="utf-8")).get("rejected", []):
            u = r.get("url", "")
            if u.startswith("https://github.com/"):
                out.add("/".join(u.split("/")[3:5]).lower())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=90)
    ap.add_argument("--limit", type=int, default=30)
    a = ap.parse_args()
    since = (datetime.date.today() - datetime.timedelta(days=a.days)).isoformat()
    have = known_urls()
    repos = {}
    for q in QUERIES:
        res = gh("search", "repos", q, "--created", f">{since}", "--sort", "stars", "--limit", str(a.limit),
                 "--json", "fullName,stargazersCount,pushedAt,description,isArchived")
        for r in res or []:
            repos.setdefault(r["fullName"], r)
    cands = []
    for name, r in sorted(repos.items(), key=lambda kv: -kv[1]["stargazersCount"]):
        text = (name + " " + (r.get("description") or "")).lower()
        if r.get("isArchived") or name.lower() in have or any(b in text for b in BLOCK):
            continue
        info = gh("api", f"repos/{name}") or {}
        tree = gh("api", f"repos/{name}/git/trees/{info.get('default_branch', 'main')}?recursive=1") or {}
        skills = [t["path"] for t in tree.get("tree", []) if t["path"].endswith("SKILL.md")
                  and not t["path"].startswith(".claude/")]
        if not skills:
            continue
        cands.append({"repo": name, "stars": r["stargazersCount"], "pushed": r["pushedAt"][:10],
                      "branch": info.get("default_branch", "main"), "license": (info.get("license") or {}).get("spdx_id"),
                      "description": r.get("description") or "", "skill_files": skills[:20]})
        print(f'{r["stargazersCount"]:>6}  {name}  ({len(skills)}개 SKILL.md)')
    out = os.path.join(ROOT, "data", "trending_candidates.json")
    json.dump({"checked_at": datetime.date.today().isoformat(), "since": since, "candidates": cands},
              open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n후보 {len(cands)}개 → {os.path.relpath(out, ROOT)}", file=sys.stderr)


if __name__ == "__main__":
    main()
