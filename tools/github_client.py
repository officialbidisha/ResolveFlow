"""Thin, typed GitHub REST client — deliberately not PyGithub.

A hand-rolled client keeps the surface area small and every call explicit,
which matters more here than convenience: this is the one place in the
pipeline that talks to a real external system, so its failure modes (rate
limits, 404s, auth errors) need to stay visible, not wrapped away behind a
general-purpose SDK. Every write operation (post_comment, add_label) is a
distinct, auditable function — graph/nodes/execute.py may only ever call
these (through tools/side_effects.py), never construct a request itself.

Reads fall back to the deployment's shared GITHUB_TOKEN when no token is
passed (ingest.py and local scripts depend on that). Writes do not: a write
must name the credential it acts as, so a missing user token can never
silently turn into a write under the deployment owner's identity.
"""

from __future__ import annotations

import os

import requests

GITHUB_API = "https://api.github.com"
TIMEOUT = 10


class IssueNotFound(requests.HTTPError):
    """GitHub answered 404 or 410 for the issue itself.

    GitHub also answers 404 for a private repo the token cannot see, so the
    message cannot say which it was. Still an HTTPError, so callers that
    catch that keep working.
    """


def _headers(token: str | None = None) -> dict:
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is not set and no per-request token was given")
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}


def _write_headers(token: str | None) -> dict:
    """Writes never fall back to the shared GITHUB_TOKEN."""
    if not token:
        raise PermissionError("GitHub writes require an explicit acting-user token")
    return {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}


def _raise_for_issue_status(resp: requests.Response, repo: str, issue_number: int) -> None:
    """raise_for_status() for reads addressed to one issue. All of them use
    this, not just get_issue: afetch_evidence runs them concurrently, and
    whichever fails first is the error the user sees."""
    if resp.status_code in (404, 410):
        raise IssueNotFound(
            f"Issue {repo}#{issue_number} was not found, or you don't have access to it", response=resp
        )
    resp.raise_for_status()


def get_issue(repo: str, issue_number: int, token: str | None = None) -> dict:
    resp = requests.get(
        f"{GITHUB_API}/repos/{repo}/issues/{issue_number}", headers=_headers(token), timeout=TIMEOUT
    )
    _raise_for_issue_status(resp, repo, issue_number)
    return resp.json()


def list_closed_issues(repo: str, count: int = 40, token: str | None = None) -> list[dict]:
    """Returns up to `count` closed issues, newest-updated first.

    The GitHub issues endpoint also returns pull requests (a PR is an issue
    under the hood) — each has a "pull_request" key that plain issues don't,
    so those are filtered out here rather than left for callers to notice.
    Paginates in pages of 100 (GitHub's max per_page) until `count` is met.
    """
    issues: list[dict] = []
    page = 1
    while len(issues) < count:
        resp = requests.get(
            f"{GITHUB_API}/repos/{repo}/issues",
            headers=_headers(token),
            params={"state": "closed", "sort": "updated", "per_page": 100, "page": page},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        issues.extend(item for item in batch if "pull_request" not in item)
        page += 1
    return issues[:count]


def get_comments(repo: str, issue_number: int, token: str | None = None) -> list[dict]:
    resp = requests.get(
        f"{GITHUB_API}/repos/{repo}/issues/{issue_number}/comments", headers=_headers(token), timeout=TIMEOUT
    )
    _raise_for_issue_status(resp, repo, issue_number)
    return resp.json()


def list_issue_comments(repo: str, issue_number: int, token: str | None = None, max_pages: int = 50) -> list[dict]:
    """Every comment on the issue, following pagination to the end.

    get_comments() returns only the first (oldest) page, which is fine for
    evidence but wrong for reconciliation: tools/side_effects.py looks for
    its own marker comment, which is usually among the newest. Raises if the
    issue has more than max_pages pages rather than returning a partial list
    that could make a posted comment look absent.
    """
    comments: list[dict] = []
    for page in range(1, max_pages + 1):
        resp = requests.get(
            f"{GITHUB_API}/repos/{repo}/issues/{issue_number}/comments",
            headers=_headers(token),
            params={"per_page": 100, "page": page},
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        batch = resp.json()
        comments.extend(batch)
        if len(batch) < 100:
            return comments
    raise RuntimeError(f"{repo}#{issue_number} has more than {max_pages * 100} comments; refusing a partial scan")


def get_check_runs(repo: str, ref: str, token: str | None = None) -> list[dict]:
    """`ref` is a commit SHA — callers must resolve it from a linked PR first.
    Returns [] if there's no PR yet, since an issue with no code changes has
    no CI to speak of.
    """
    resp = requests.get(
        f"{GITHUB_API}/repos/{repo}/commits/{ref}/check-runs", headers=_headers(token), timeout=TIMEOUT
    )
    resp.raise_for_status()
    return resp.json().get("check_runs", [])


def get_pull(repo: str, pr_number: int, token: str | None = None) -> dict:
    resp = requests.get(
        f"{GITHUB_API}/repos/{repo}/pulls/{pr_number}", headers=_headers(token), timeout=TIMEOUT
    )
    resp.raise_for_status()
    return resp.json()


def get_linked_pull_request(repo: str, issue_number: int, token: str | None = None) -> dict | None:
    """Finds the first PR that references this issue, via the issue timeline
    API's "cross-referenced" events — GitHub has no direct "linked PR" field
    on an issue over REST. Returns the full PR object (so callers get
    head.sha, merged, etc.) for the first match, or None if the issue has no
    linked PR yet.
    """
    resp = requests.get(
        f"{GITHUB_API}/repos/{repo}/issues/{issue_number}/timeline", headers=_headers(token), timeout=TIMEOUT
    )
    _raise_for_issue_status(resp, repo, issue_number)
    for event in resp.json():
        if event.get("event") != "cross-referenced":
            continue
        source_issue = event.get("source", {}).get("issue", {})
        if "pull_request" not in source_issue:
            continue
        pr_repo = source_issue.get("repository", {}).get("full_name", repo)
        return get_pull(pr_repo, source_issue["number"], token=token)
    return None


def get_codeowners(repo: str, token: str | None = None) -> str | None:
    for path in (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"):
        resp = requests.get(
            f"{GITHUB_API}/repos/{repo}/contents/{path}",
            headers={**_headers(token), "Accept": "application/vnd.github.raw"},
            timeout=TIMEOUT,
        )
        if resp.status_code == 200:
            return resp.text
    return None


def post_comment(repo: str, issue_number: int, body: str, token: str | None = None) -> dict:
    resp = requests.post(
        f"{GITHUB_API}/repos/{repo}/issues/{issue_number}/comments",
        headers=_write_headers(token),
        json={"body": body},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()


def add_label(repo: str, issue_number: int, label: str, token: str | None = None) -> dict:
    resp = requests.post(
        f"{GITHUB_API}/repos/{repo}/issues/{issue_number}/labels",
        headers=_write_headers(token),
        json={"labels": [label]},
        timeout=TIMEOUT,
    )
    resp.raise_for_status()
    return resp.json()
