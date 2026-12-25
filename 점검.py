#!/usr/bin/env python3
"""사이트에 올리기 전 검사. 하나라도 걸리면 종료 코드 1로 끝난다.

python3 점검.py          사람이 고쳤을 때
python3 점검.py --자동   매주 자동 갱신. 바꿀 수 있는 파일과 개수까지 제한한다
python3 점검.py --별     오픈소스의 GitHub 별 수를 새로 읽어 적는다
"""
import datetime, json, re, subprocess, sys, unicodedata, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor

import build

ROOT = build.ROOT
TOOLS, NEWS = "tools/오픈소스.json", "tools/새소식.json"
MAX = {"추가": 5, "고침": 5, "도구": 3}
bad, warn = [], []
nfc = lambda s: unicodedata.normalize("NFC", s)


def sh(*a, ok=False):
    r = subprocess.run(a, cwd=ROOT, capture_output=True, text=True)
    if r.returncode and not ok:
        sys.exit(f"{' '.join(a)} 실패: {r.stderr.strip()}")
    return r.stdout if r.returncode == 0 else ""


def korean(n):
    if n < 1000:
        return str(n)
    v, u = (n / 10000, "만") if n >= 10000 else (n / 1000, "천")
    return (f"{v:.1f}".removesuffix(".0") if v < 10 else str(round(v))) + u


def stars():
    path = ROOT / TOOLS
    items = json.loads(path.read_text(encoding="utf-8"))
    today = datetime.date.today().isoformat()
    for t in items:
        m = re.match(r"https://github\.com/([\w.-]+/[\w.-]+)", t["주소"])
        if not m:
            continue
        out = sh("gh", "api", f"repos/{m[1]}", "--jq", "[.stargazers_count,.archived]|@tsv", ok=True).split()
        if not out:
            print(f"확인 필요: {t['이름']} 저장소를 읽지 못했습니다")
            continue
        t["별"], t["별기준"] = korean(int(out[0])), today
        if out[1] == "true":
            print(f"확인 필요: {t['이름']}은 개발이 끝난 저장소입니다")
    path.write_text(json.dumps(items, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print("별 수를 새로 적었습니다")


def alive(url):
    for _ in range(2):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (link check)"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return url, r.status
        except urllib.error.HTTPError as e:
            code = e.code
            if code == 308 and e.headers.get("Location"):  # 파이썬 3.9는 308을 따라가지 않는다
                code = f"308, 옮긴 곳 {e.headers['Location']}"
        except Exception as e:
            code = type(e).__name__
    return url, code


def private_words():
    f = ROOT / ".비공개단어"
    if not f.exists():
        sys.exit(".비공개단어 파일이 없습니다. 공개하면 안 되는 말을 한 줄에 하나씩 적어 두세요")
    return [w.strip() for w in f.read_text(encoding="utf-8").splitlines() if w.strip()]


def main(auto):
    items = build.load()
    now = {p["id"]: p for p in items}
    tools = json.loads((ROOT / TOOLS).read_text(encoding="utf-8"))
    news = json.loads((ROOT / NEWS).read_text(encoding="utf-8"))

    # 1. 프롬프트 내용
    seen = {}
    for p in items:
        for k in ("제목", "순서"):
            v = (k, p[k])
            if v in seen:
                bad.append(f"{p['id']}: {k} '{p[k]}'이 {seen[v]}와 같습니다")
            seen[v] = p["id"]
        if len(p["본문"]) > 900:
            bad.append(f"{p['id']}: 본문이 {len(p['본문'])}자입니다. 900자 안으로 줄이세요")
        if not re.fullmatch(r"[a-z][a-z0-9-]{1,20}", p["id"]):
            bad.append(f"{p['id']}: id는 영문 소문자로 쓰세요")
        if re.search(r"https?://(?!localhost)|<[a-zA-Z/!]|`|\b(curl|wget|sudo|rm -|npx|bash)\b", p["본문"]):
            bad.append(f"{p['id']}: 본문에 주소, HTML, 실행 명령을 넣을 수 없습니다")
        if bool(p.get("출처")) != bool(p.get("주소")):
            bad.append(f"{p['id']}: 출처와 주소는 함께 있어야 합니다")

    # 2. 공개하면 안 되는 내용 (저장소에 올라갈 모든 파일)
    words = private_words()
    for name in filter(None, sh("git", "ls-files", "-z", "-co", "--exclude-standard").split("\0")):
        f = ROOT / name
        if not f.exists():
            continue
        text = nfc(f.read_text(encoding="utf-8", errors="replace"))
        for w in words:
            if nfc(w).lower() in text.lower():
                bad.append(f"{nfc(name)}: 비공개 단어가 들어 있습니다 ({w})")
        if re.search(r"/Users/[a-z]|[\w.+-]+@[\w-]+\.(com|net|kr|org)\b|\b(sk-|ghp_|gho_|github_pat_|AKIA)[\w-]{12,}|(?<!\d)01[016789]-?\d{3,4}-?\d{4}(?!\d)", text.replace("noreply@anthropic.com", "")):
            bad.append(f"{nfc(name)}: 개인 경로, 이메일, 전화번호, 키로 보이는 내용이 있습니다")

    # 3. 지난번에 올린 것과 비교
    base = "origin/main" if sh("git", "rev-parse", "-q", "--verify", "origin/main", ok=True) else ""
    old_ids, old_tools = set(), {}
    if base:
        names = [nfc(n) for n in sh("git", "ls-tree", "-r", "-z", "--name-only", base).split("\0")]
        old_ids = {n[8:-3] for n in names if n.startswith("prompts/")}
        old_tools = {t["이름"]: t for t in json.loads(sh("git", "show", f"{base}:{TOOLS}"))}
        old_news = json.loads(sh("git", "show", f"{base}:{NEWS}"))
    if auto:
        if not base:
            sys.exit("비교할 공개본이 없습니다")
        added = set(now) - old_ids
        gone = old_ids - set(now)
        changed = {i for i in set(now) & old_ids
                   if sh("git", "show", f"{base}:prompts/{i}.md") != (ROOT / f"prompts/{i}.md").read_text(encoding="utf-8")}
        new_tools = [t for t in tools if t["이름"] not in old_tools]
        touched = {nfc(n) for n in (sh("git", "diff", "--name-only", "-z", base)
                                    + sh("git", "ls-files", "-z", "-o", "--exclude-standard")).split("\0") if n}
        for n in sorted(touched):
            if not re.fullmatch(r"prompts/[\w-]+\.md", n) and n not in (TOOLS, NEWS, "docs/index.html"):
                bad.append(f"자동 갱신이 바꿀 수 없는 파일입니다: {n}")
        if gone:
            bad.append(f"자동 갱신은 프롬프트를 지울 수 없습니다: {', '.join(sorted(gone))}")
        for label, n in (("추가", len(added)), ("고침", len(changed)), ("도구", len(new_tools))):
            if n > MAX[label]:
                bad.append(f"한 번에 넣을 수 있는 {label} 개수는 {MAX[label]}개입니다 (지금 {n}개)")
        for t in new_tools:
            if t.get("설치") or t.get("사용"):
                bad.append(f"{t['이름']}: 새 도구의 설치·사용 명령은 사람이 확인한 뒤에만 넣을 수 있습니다")
        for name, o in old_tools.items():
            t = next((t for t in tools if t["이름"] == name), None)
            if t is None or any(t.get(k) != o.get(k) for k in ("설치", "사용", "주소")):
                bad.append(f"{name}: 기존 도구를 지우거나 주소·명령을 바꿀 수 없습니다")
        if news[1:] != old_news:
            bad.append("새소식은 맨 앞에 한 건만 더하고, 지난 기록은 그대로 두세요")
        else:
            n = news[0]
            if n["날짜"] != datetime.date.today().isoformat():
                bad.append("새소식 날짜가 오늘이 아닙니다")
            for k, real in (("추가", added), ("고침", changed), ("도구", {t["이름"] for t in new_tools})):
                if set(n[k]) != real:
                    bad.append(f"새소식의 '{k}'가 실제로 바뀐 것과 다릅니다: 실제 {sorted(real)}")

    # 4. 주소
    urls = {p["주소"] for p in items if p.get("주소")} | {t["주소"] for t in tools}
    known = set()
    if base:
        known = set(re.findall(r"https://[^\s\"'\\<>)]+", sh("git", "show", f"{base}:docs/index.html", ok=True)))
    for u in urls:
        if not u.startswith("https://"):
            bad.append(f"https 주소만 쓸 수 있습니다: {u}")
    with ThreadPoolExecutor(8) as ex:
        for u, code in ex.map(alive, sorted(u for u in urls if u.startswith("https://"))):
            if code == 200:
                continue
            # 이미 올라간 주소의 일시 장애나 로봇 차단으로 갱신 전체를 막지 않는다
            (warn if u in known and code not in (404, 410) else bad).append(f"주소가 열리지 않습니다 ({code}): {u}")

    for w in warn:
        print("참고:", w)
    if bad:
        print("\n".join("걸림: " + b for b in bad))
        sys.exit(1)
    print(f"검사 통과: 프롬프트 {len(items)}개, 도구 {len(tools)}개, 주소 {len(urls)}개")


if __name__ == "__main__":
    if "--별" in map(nfc, sys.argv):
        stars()
    else:
        main("--자동" in map(nfc, sys.argv))
