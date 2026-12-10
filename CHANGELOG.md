# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

<!--
Template
## [{project-version}] - {YYYY-MM-DD}

### Added
### Changed
### Deprecated
### Removed
### Fixed
### Security
-->

## [1.0.0] - 2026-12-10

### Added
- 'A-Matthew Build Cards' composite action in `.github/actions/amatthew-build-cards`: fetches the public statistics of the user and the owners in the layout from GitHub's GraphQL API, and renders the profile dashboard - a grid of tiles - into one SVG per theme variant, with the Profile, Stats and Languages tiles; long names and locations are shortened to fit their tile.
- CD Orchestrator `cd.yml` (weekly and manual runs, from `trunk` or `main` only) and the reusable 'A-Matthew Build' workflow `amatthew-build.yml`, which runs 'A-Matthew Build Cards' in a pinned Python container and publishes the SVGs to the `cards` branch when they change; the token has no permissions unless a job grants them, and only the build may write.
- Dashboard configuration in `dashboard/`: the layout (user, owners, time zone, tiles), neutral sample data for local previews, and the 'dune' theme in `dashboard_themes.json`: a shared base pair, one accent per theme, and every chart colour a tone between them (a 'savanna' alternative is kept unused).
- Profile `README.md`, showing the dashboard from the `cards` branch in its light or dark variant, following the visitor's theme, at the full width of the page.
- Licence: GNU Affero General Public License v3.0 or later (`LICENSE`), with additional terms (attribution, name) in `NOTICE`.
- Repository setup based on 'A-Python-Template' 1.1.0: pull request, changelog and code owners templates, Python `.gitignore`, `pre-commit` hooks, and the `ruff` and `mypy` configuration in `pyproject.toml`, targeting Python 3.12.
