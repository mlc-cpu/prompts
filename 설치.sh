#!/bin/bash
# /pb 명령을 Claude Code와 Codex에 설치하거나(기본) 지운다(--제거).
# 프롬프트를 고친 뒤 다시 실행하면 최신 내용으로 바뀐다.
set -euo pipefail
cd "$(dirname "$0")"
targets=()
[ -d "$HOME/.claude" ] && targets+=("$HOME/.claude/skills/pb")
[ -d "$HOME/.codex" ] && targets+=("$HOME/.codex/skills/pb")
[ ${#targets[@]} -gt 0 ] || { echo "Claude Code나 Codex 설정 폴더를 찾지 못했습니다"; exit 1; }
[ "${1:-}" = "--제거" ] || python3 build.py
for t in "${targets[@]}"; do
  # 이름이 같은 다른 스킬은 건드리지 않는다
  if [ -e "$t" ] && ! grep -q '^# 프롬프트 모음$' "$t/SKILL.md" 2>/dev/null; then
    echo "건너뜀: $t 에 다른 pb 스킬이 있습니다"; continue
  fi
  rm -rf "$t"
  if [ "${1:-}" = "--제거" ]; then echo "지움: $t"; else
    mkdir -p "$(dirname "$t")"; cp -R dist/pb "$t"; echo "설치: $t"; fi
done
[ "${1:-}" = "--제거" ] || echo "새 대화에서 /pb (Codex는 \$pb) 를 입력하세요"
