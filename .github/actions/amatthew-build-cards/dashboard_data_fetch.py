# ================================
# Name: 'a-matthew'/.github/actions/amatthew-build-cards/dashboard_data_fetch.py
# Source: https://github.com/a-matthew/a-matthew
# SPDX-License-Identifier: AGPL-3.0-or-later
# Year: 2026
# Comments: Fetches the public statistics of a user and the owners in the layout from GitHub's GraphQL API, and writes them as the dashboard's data file.
# ================================

import argparse
import json
import os
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

GRAPHQL_URL = "https://api.github.com/graphql"
PAGE_SIZE = 100

QUERY_USER = """
query ($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    id
    createdAt
    location
    organizations(first: 100) { nodes { login } }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE]) { totalCount }
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""

QUERY_REPOSITORIES = """
query ($login: String!, $cursor: String, $author: ID!) {
  repositoryOwner(login: $login) {
    repositories(first: 100, after: $cursor, isFork: false, privacy: PUBLIC) {
      pageInfo { hasNextPage endCursor }
      nodes {
        nameWithOwner
        stargazerCount
        primaryLanguage { name }
        defaultBranchRef {
          target { ... on Commit { history(author: {id: $author}) { totalCount } } }
        }
      }
    }
  }
}
"""

QUERY_COMMITS = """
query ($owner: String!, $name: String!, $author: ID!, $since: GitTimestamp!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    defaultBranchRef {
      target {
        ... on Commit {
          history(author: {id: $author}, since: $since, first: 100, after: $cursor) {
            pageInfo { hasNextPage endCursor }
            nodes { authoredDate }
          }
        }
      }
    }
  }
}
"""

QUERY_SEARCH = """
query ($query: String!) {
  search(query: $query, type: ISSUE, first: 1) { issueCount }
}
"""


def graphql_request(token: str, query: str, variables: dict[str, Any]) -> dict[str, Any]:
    request = urllib.request.Request(
        GRAPHQL_URL,
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "amatthew-build-cards",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        content = json.loads(response.read().decode("utf-8"))
    if content.get("errors"):
        raise RuntimeError(f"GraphQL errors: {content['errors']}")
    return content["data"]


def repositories_fetch(token: str, owners: list[str], author: str) -> list[dict[str, Any]]:
    repositories = []
    for owner in owners:
        cursor = None
        while True:
            data = graphql_request(
                token, QUERY_REPOSITORIES, {"login": owner, "cursor": cursor, "author": author}
            )
            if data["repositoryOwner"] is None:
                raise ValueError(f"Unknown owner '{owner}'.")
            page = data["repositoryOwner"]["repositories"]
            repositories.extend(page["nodes"])
            if not page["pageInfo"]["hasNextPage"]:
                break
            cursor = page["pageInfo"]["endCursor"]
    return repositories


def commits_count(repository: dict[str, Any]) -> int:
    # An empty repository has no default branch, so it counts no commits.
    branch = repository["defaultBranchRef"]
    return branch["target"]["history"]["totalCount"] if branch else 0


def commit_dates_fetch(
    token: str, repository: dict[str, Any], author: str, since: datetime
) -> list[str]:
    owner, name = repository["nameWithOwner"].split("/")
    dates: list[str] = []
    cursor = None
    while True:
        data = graphql_request(
            token,
            QUERY_COMMITS,
            {
                "owner": owner,
                "name": name,
                "author": author,
                "since": since.isoformat(),
                "cursor": cursor,
            },
        )
        branch = data["repository"]["defaultBranchRef"]
        if branch is None:
            return dates
        history = branch["target"]["history"]
        dates.extend(node["authoredDate"] for node in history["nodes"])
        if not history["pageInfo"]["hasNextPage"]:
            return dates
        cursor = history["pageInfo"]["endCursor"]


def search_count(token: str, query: str) -> int:
    return graphql_request(token, QUERY_SEARCH, {"query": query})["search"]["issueCount"]


def contributions_monthly_calculate(user: dict[str, Any]) -> list[dict[str, Any]]:
    months: Counter[str] = Counter()
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    for week in weeks:
        for day in week["contributionDays"]:
            months[day["date"][:7]] += day["contributionCount"]
    # The calendar spans 53 weeks and may start inside a month, so only the last 12 whole or current months are kept.
    return [
        {"month": datetime.strptime(month, "%Y-%m").strftime("%b %Y"), "count": months[month]}
        for month in sorted(months)[-12:]
    ]


def languages_calculate(repositories: list[dict[str, Any]]) -> list[dict[str, Any]]:
    languages: dict[str, dict[str, Any]] = {}
    for repository in repositories:
        if repository["primaryLanguage"] is None:
            continue
        name = repository["primaryLanguage"]["name"]
        language = languages.setdefault(name, {"name": name, "repositories": 0, "commits": 0})
        language["repositories"] += 1
        language["commits"] += commits_count(repository)
    return sorted(languages.values(), key=lambda language: language["name"])


def commits_hourly_calculate(dates: list[str], time_zone: ZoneInfo) -> list[int]:
    hours = [0] * 24
    for date in dates:
        # The author date is used, as squash merges would move the committer date to the merge time.
        moment = datetime.fromisoformat(date.replace("Z", "+00:00")).astimezone(time_zone)
        hours[moment.hour] += 1
    return hours


def dashboard_data_fetch() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--layout", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    arguments = parser.parse_args()
    path_layout: Path = arguments.layout
    path_output: Path = arguments.output
    token = os.environ["GITHUB_TOKEN"]

    layout = json.loads(path_layout.read_text(encoding="utf-8"))
    login: str = layout["user"]
    owners: list[str] = layout["owners"]
    time_zone = ZoneInfo(layout["time_zone"])

    now = datetime.now(timezone.utc).replace(microsecond=0)
    year_ago = now - timedelta(days=365)
    user = graphql_request(
        token,
        QUERY_USER,
        {"login": login, "from": year_ago.isoformat(), "to": now.isoformat()},
    )["user"]
    if user is None:
        raise ValueError(f"Unknown user '{login}'.")

    repositories = repositories_fetch(token, owners, user["id"])
    dates = [
        date
        for repository in repositories
        if commits_count(repository)
        for date in commit_dates_fetch(token, repository, user["id"], year_ago)
    ]
    scope = " ".join(f"user:{owner}" for owner in owners)

    data = {
        "comment": "Fetched from GitHub's GraphQL API (public data only).",
        "profile": {
            "organizations": [node["login"] for node in user["organizations"]["nodes"]],
            "joined": int(user["createdAt"][:4]),
            "location": user["location"] or "",
            "time_zone": layout["time_zone"],
        },
        "stats": {
            "stars": sum(repository["stargazerCount"] for repository in repositories),
            "commits": sum(commits_count(repository) for repository in repositories),
            "pull_requests": search_count(token, f"type:pr author:{login} {scope}"),
            "issues": search_count(token, f"type:issue author:{login} {scope}"),
            "contributed_to": user["repositoriesContributedTo"]["totalCount"],
        },
        "contributions_monthly": contributions_monthly_calculate(user),
        "languages": languages_calculate(repositories),
        "commits_hourly": commits_hourly_calculate(dates, time_zone),
    }
    path_output.parent.mkdir(parents=True, exist_ok=True)
    path_output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    dashboard_data_fetch()
