#!/bin/bash
# 빌드 → 검사 → GitHub에 올리기 → 실제 사이트가 바뀌었는지 확인.
#   ./올리기.sh 시작          작업 전 확인 (올리지 않은 변경이 있으면 멈춘다)
#   ./올리기.sh "바꾼 내용"          내가 고친 것을 올린다
#   ./올리기.sh --자동 "바꾼 내용"   매주 자동 갱신용. 더 엄격하게 검사한다
set -euo pipefail
cd "$(dirname "$0")"
SITE="https://mlc-cpu.github.io/prompts/"
if [ "${1:-}" = "시작" ]; then
  if [ -n "$(git status --porcelain)" ]; then
    echo "올리지 않은 변경이 있어 멈춥니다"; git -c core.quotepath=off status --short; exit 1
  fi
  git pull --ff-only -q
  if [ -n "$(git log origin/main..HEAD --oneline)" ]; then echo "올리지 않은 커밋이 있어 멈춥니다"; exit 1; fi
  echo "준비됨: $(git log -1 --format='%h %s')"; exit 0
fi
auto=()
if [ "${1:-}" = "--자동" ]; then auto=(--자동); shift; fi
msg="${1:?바꾼 내용을 적으세요}"
python3 build.py
python3 점검.py ${auto[@]+"${auto[@]}"}
git add -A
if git diff --cached --quiet; then echo "바뀐 내용이 없습니다"; else
  git commit -q -m "$msg" -m "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>"
fi
git push -q origin main
want=$(grep -o 'name="build" content="[0-9a-f]*"' docs/index.html)
for _ in $(seq 1 24); do
  # 파이프로 grep -q에 넘기면 curl이 끊겨 실패로 잡히므로 먼저 다 받는다
  page=$(curl -fsS "$SITE?t=$(date +%s)" 2>/dev/null || true)
  if [[ "$page" == *"$want"* ]]; then echo "사이트 반영 확인: $SITE"; exit 0; fi
  sleep 5
done
echo "올렸지만 사이트에서 새 내용을 확인하지 못했습니다: $SITE"; exit 1
