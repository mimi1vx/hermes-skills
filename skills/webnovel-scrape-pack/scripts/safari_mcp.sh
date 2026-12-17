#!/bin/bash
# Minimal Safari MCP client over StreamableHTTP. Drives real Safari on the
# Mac for Cloudflare-walled hosts (foxaholic, novellunar recipes).
# Usage: safari_mcp.sh <tool-name> '<arguments-json>'  -> prints result JSON
# Env: SAFARI_MCP_URL overrides the default (the Mac's DHCP lease moves;
#   a 000 curl means the IP moved, not that the server is down).
BASE="${SAFARI_MCP_URL:-http://192.168.64.1:8080/mcp}"
SIDFILE="${XDG_CACHE_HOME:-$HOME/.cache}/safari_mcp_session.txt"
TOOL=$1; ARGS=${2:-'{}'}
SID=$(cat "$SIDFILE" 2>/dev/null)
if [ -z "$SID" ]; then
  curl -s --max-time 15 -X POST "$BASE" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -D /tmp/safari_init_hdr.txt -o /dev/null \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"hermes","version":"1.0"}}}' >&2
  SID=$(grep -i "mcp-session-id" /tmp/safari_init_hdr.txt | tr -d '\r' | awk '{print $2}')
  [ -n "$SID" ] && echo "$SID" > "$SIDFILE" || { echo "initialize failed" >&2; exit 1; }
  echo "new session: $SID" >&2
fi
# Re-init once if the session expired (server answers 400/404 on stale id).
call() {
  curl -s --max-time 300 -X POST "$BASE" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -H "Mcp-Session-Id: $1" \
    -d "{\"jsonrpc\":\"2.0\",\"id\":2,\"method\":\"tools/call\",\"params\":{\"name\":\"$TOOL\",\"arguments\":$ARGS}}"
}
RAW=$(call "$SID")
if [ -z "$RAW" ] || echo "$RAW" | grep -q '"code":-32000\|"code":-32600'; then
  rm -f "$SIDFILE"; SID=""
  curl -s --max-time 15 -X POST "$BASE" \
    -H "Content-Type: application/json" \
    -H "Accept: application/json, text/event-stream" \
    -D /tmp/safari_init_hdr.txt -o /dev/null \
    -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"hermes","version":"1.0"}}}' >&2
  SID=$(grep -i "mcp-session-id" /tmp/safari_init_hdr.txt | tr -d '\r' | awk '{print $2}')
  [ -n "$SID" ] && echo "$SID" > "$SIDFILE"
  RAW=$(call "$SID")
fi
# Server answers either plain JSON-RPC or one SSE "data: {...}" line.
if [ "${RAW#\{}" != "$RAW" ]; then echo "$RAW"
else echo "$RAW" | grep "^data: {" | tail -1 | sed 's/^data: //'; fi
