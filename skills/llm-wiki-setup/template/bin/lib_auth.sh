# run_ingest.sh, recollect.sh 가 source 해서 쓴다(lib_common.sh 다음에).
# select_auth 를 호출하면 아래 변수가 정해진다.
#   AUTH_MODE    token  = keychain 의 llm-wiki-setup-claude-oauth-token (claude setup-token 발급값)
#                login  = 이 Mac 의 claude 로그인 세션
#   MCP_MISSING  연결되지 않은 필수 커넥터 이름(쉼표 구분). 빈 문자열이면 모두 연결
# 필수 커넥터는 config/sources.json 에서 사용 중인 소스의 connector 다.
#
# setup-token 으로 발급한 토큰은 추론만 되고 claude.ai 커넥터(Slack·Gmail·Notion)를 불러오지 못하는 경우가 있다.
# 그래서 token 인증에서 커넥터가 빠지면 로그인 세션으로 다시 확인하고, 커넥터가 모두 연결되는 쪽을 쓴다.
# 토큰 값은 출력하지 않는다.
#   토큰 등록(선택): security add-generic-password -a "$USER" -s llm-wiki-setup-claude-oauth-token -w

_LLMWIKI_TOK=""
_LLMWIKI_CONNECTORS="$(conf connectors | tr ',' ' ')"

# mcp_missing <token|login> : 해당 인증으로 `claude mcp list` 를 실행해 연결되지 않은 커넥터를 쉼표로 출력
mcp_missing() {
  local out miss="" name
  [ -z "$_LLMWIKI_CONNECTORS" ] && return 0
  if [ "$1" = "login" ]; then
    out=$(env -u CLAUDE_CODE_OAUTH_TOKEN claude mcp list 2>/dev/null)
  else
    out=$(CLAUDE_CODE_OAUTH_TOKEN="$_LLMWIKI_TOK" claude mcp list 2>/dev/null)
  fi
  for name in $_LLMWIKI_CONNECTORS; do
    printf '%s\n' "$out" | grep -qE "^claude\.ai $name: .*Connected" || miss="${miss:+$miss,}$name"
  done
  printf '%s' "$miss"
}

use_token() { export CLAUDE_CODE_OAUTH_TOKEN="$_LLMWIKI_TOK"; AUTH_MODE=token; }
use_login() { unset CLAUDE_CODE_OAUTH_TOKEN; AUTH_MODE=login; }

select_auth() {
  local m_login
  _LLMWIKI_TOK="${CLAUDE_CODE_OAUTH_TOKEN:-}"
  [ -z "$_LLMWIKI_TOK" ] && _LLMWIKI_TOK=$(security find-generic-password -s llm-wiki-setup-claude-oauth-token -w 2>/dev/null)
  if [ -z "$_LLMWIKI_TOK" ]; then
    use_login
    MCP_MISSING=$(mcp_missing login)
    return 0
  fi
  MCP_MISSING=$(mcp_missing token)
  if [ -z "$MCP_MISSING" ]; then use_token; return 0; fi
  m_login=$(mcp_missing login)
  if [ -z "$m_login" ]; then
    use_login
    MCP_MISSING=""
  else
    # 두 방식 모두 커넥터가 빠진다. 추론은 되는 token 으로 실행하고, 빠진 소스는 누락 구간으로 남긴다.
    use_token
  fi
  return 0
}

# 로그인 세션이 만료돼 실패했을 때 token 인증으로 바꾼다. 바꿨으면 0, 바꿀 수 없으면 1.
fallback_to_token() {
  [ "$AUTH_MODE" = "login" ] && [ -n "$_LLMWIKI_TOK" ] || return 1
  use_token
  MCP_MISSING=$(mcp_missing token)
  return 0
}
