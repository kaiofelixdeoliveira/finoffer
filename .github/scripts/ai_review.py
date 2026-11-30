"""AI code review via Claude — posts findings as a PR comment."""

import json
import os
import subprocess
import sys
import textwrap
import urllib.request

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GH_TOKEN = os.environ["GH_TOKEN"]
PR_NUMBER = os.environ["PR_NUMBER"]
REPO = os.environ["REPO"]

SYSTEM_PROMPT = """You are a senior Python engineer reviewing a pull request for FinOffer,
a multi-tenant financial-offers platform (FastAPI, SQLAlchemy async, PostgreSQL).

Review the diff for:
1. Correctness bugs — wrong logic, off-by-one, unhandled error paths
2. Security — SQL injection, tenant isolation bypass, secrets in code, OWASP top 10
3. Multi-tenancy — tenant_id must come from get_tenant_id() dependency only, never from
   request body or query params; every domain model must extend TenantBase
4. Async correctness — missing await, blocking calls in async context
5. Type safety — missing type annotations, incorrect types

Do NOT comment on style, formatting, or minor nit-picks already caught by ruff/mypy.
Focus only on issues with real impact.

Format your response as JSON:
{
  "summary": "One sentence overall verdict",
  "findings": [
    {
      "severity": "critical|high|medium|low",
      "file": "src/finoffer/...",
      "description": "Clear description of the issue",
      "suggestion": "How to fix it"
    }
  ],
  "approved": true
}

Set "approved": false only if there are critical or high severity findings.
If the diff is empty or trivial, return approved: true with an empty findings list."""

MAX_DIFF_CHARS = 24000


def get_diff() -> str:
    with open("/tmp/pr_diff.txt") as f:
        content = f.read()
    if len(content) > MAX_DIFF_CHARS:
        content = content[:MAX_DIFF_CHARS] + "\n\n[diff truncated — showing first 24k chars]"
    return content


def call_claude(diff: str) -> dict:
    payload = {
        "model": "claude-haiku-4-5",
        "max_tokens": 2048,
        "system": SYSTEM_PROMPT,
        "messages": [
            {
                "role": "user",
                "content": f"Review this PR diff:\n\n```diff\n{diff}\n```",
            }
        ],
    }
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=data,
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.loads(resp.read())
    text = body["content"][0]["text"]
    # extract JSON block if wrapped in markdown
    if "```json" in text:
        text = text.split("```json")[1].split("```")[0].strip()
    elif "```" in text:
        text = text.split("```")[1].split("```")[0].strip()
    return json.loads(text)


def severity_emoji(s: str) -> str:
    return {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵"}.get(s, "⚪")


def build_comment(result: dict) -> str:
    lines = ["## 🤖 AI Code Review\n"]
    verdict = "✅ Approved" if result.get("approved") else "❌ Changes requested"
    lines.append(f"**{verdict}** — {result.get('summary', '')}\n")

    findings = result.get("findings", [])
    if not findings:
        lines.append("No issues found.")
    else:
        for f in findings:
            emoji = severity_emoji(f.get("severity", "low"))
            lines.append(f"### {emoji} `{f.get('severity', '').upper()}` — {f.get('file', '')}")
            lines.append(f"\n{f.get('description', '')}\n")
            if f.get("suggestion"):
                lines.append(f"**Suggestion:** {f['suggestion']}\n")

    lines.append("\n---")
    lines.append(
        "_Reviewed by Claude Haiku — this is an automated review and may contain false positives._"
    )
    return "\n".join(lines)


def post_comment(body: str) -> None:
    url = f"https://api.github.com/repos/{REPO}/issues/{PR_NUMBER}/comments"
    payload = json.dumps({"body": body}).encode()
    req = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {GH_TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        if resp.status not in (200, 201):
            print(f"Failed to post comment: {resp.status}", file=sys.stderr)
            sys.exit(1)


def main() -> None:
    if not ANTHROPIC_API_KEY:
        print("ANTHROPIC_API_KEY not configured — skipping AI review")
        return

    diff = get_diff()
    if not diff.strip():
        print("Empty diff — skipping AI review")
        return

    print(f"Sending {len(diff)} chars to Claude for review...")
    result = call_claude(diff)
    print(f"Review complete: approved={result.get('approved')}, findings={len(result.get('findings', []))}")

    comment = build_comment(result)
    post_comment(comment)
    print("Comment posted to PR")

    if not result.get("approved", True):
        findings = result.get("findings", [])
        critical = [f for f in findings if f.get("severity") in ("critical", "high")]
        if critical:
            print(f"\n{len(critical)} critical/high finding(s) — marking CI as failed")
            sys.exit(1)


if __name__ == "__main__":
    main()
