#!/usr/bin/env python3
"""prompts/*.md 를 읽어 공개 사이트(docs/index.html), 내 화면(프롬프트모음.html), pb 스킬(dist/pb)을 만든다."""
import hashlib, json, re, shutil, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ORDER = ["회사경영", "아이디어", "제품개발", "소프트웨어", "배우기·정리", "덧붙이기"]


def load():
    items = []
    for f in sorted((ROOT / "prompts").glob("*.md")):
        m = re.match(r"---\n(.*?)\n---\n(.*)", f.read_text(encoding="utf-8"), re.S)
        if not m:
            sys.exit(f"{f.name}: 맨 위 --- 구역이 없습니다")
        meta = dict(l.split(": ", 1) for l in m[1].splitlines() if ": " in l)
        for k in ("id", "제목", "분류", "순서", "언제"):
            if not meta.get(k):
                sys.exit(f"{f.name}: '{k}' 항목이 없습니다")
        if meta["id"] != f.stem:
            sys.exit(f"{f.name}: id가 파일 이름과 다릅니다")
        if meta["분류"] not in ORDER:
            sys.exit(f"{f.name}: 분류는 {', '.join(ORDER)} 중 하나여야 합니다")
        body = m[2].strip()
        if body.count("{{") != len(re.findall(r"\{\{[^{}|]+\|[^{}|]+\}\}", body)):
            sys.exit(f"{f.name}: 빈칸은 {{{{이름|예시}}}} 형식이어야 합니다")
        items.append({**meta, "본문": body})
    return sorted(items, key=lambda p: (ORDER.index(p["분류"]), int(p["순서"])))


def main():
    items = load()
    ids = {p["id"] for p in items}
    read = lambda n: json.loads((ROOT / "tools" / n).read_text(encoding="utf-8"))
    flows = read("흐름.json")
    for name, steps in flows:
        if set(steps) - ids:
            sys.exit(f"흐름 '{name}'에 없는 프롬프트: {set(steps) - ids}")
    news = read("새소식.json")
    for n in news:
        if set(n["추가"] + n["고침"]) - ids:
            sys.exit(f"새소식 {n['날짜']}에 없는 프롬프트: {set(n['추가'] + n['고침']) - ids}")
    tools = read("오픈소스.json")
    mine = ROOT / "tools" / "이미있는스킬.json"  # 내 Mac에만 있는 파일. 공개 사이트에는 넣지 않는다
    data = {"prompts": items, "order": ORDER, "flows": flows,
            "tools": tools, "news": news, "starDate": max((t.get("별기준", "") for t in tools), default=""), "have": []}
    html = (ROOT / "tools" / "page_template.html").read_text(encoding="utf-8")
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / ".nojekyll").touch()

    def page(d):
        blob = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
        mark = hashlib.sha256((html + blob).encode()).hexdigest()[:12]
        return html.replace("/*BUILD*/", mark).replace("/*DATA*/null", blob)

    (ROOT / "docs" / "index.html").write_text(page(data), encoding="utf-8")
    if mine.exists():
        data["have"] = json.loads(mine.read_text(encoding="utf-8"))
        (ROOT / "프롬프트모음.html").write_text(page(data), encoding="utf-8")

    dist = ROOT / "dist" / "pb"
    shutil.rmtree(dist, ignore_errors=True)
    shutil.copytree(ROOT / "prompts", dist / "prompts")
    rows = []
    for c in ORDER:
        rows.append(f"### {c}\n")
        rows += [f"- `{p['id']}` {p['제목']}: {p['언제']} (별칭: {p.get('별칭', '없음')})"
                 for p in items if p["분류"] == c]
        rows.append("")
    skill = (ROOT / "tools" / "skill_template.md").read_text(encoding="utf-8")
    (dist / "SKILL.md").write_text(skill.replace("<!--목록-->", "\n".join(rows).strip()), encoding="utf-8")
    (dist / "agents").mkdir()
    (dist / "agents" / "openai.yaml").write_text(
        'interface:\n  display_name: "프롬프트 모음"\n  short_description: "검증된 한국어 프롬프트를 골라 바로 적용"\n'
        'policy:\n  allow_implicit_invocation: false\n', encoding="utf-8")
    print(f"프롬프트 {len(items)}개로 docs/index.html 과 dist/pb 를 만들었습니다")


if __name__ == "__main__":
    main()
