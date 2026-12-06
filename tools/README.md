# How this profile updates itself

A GitHub Action ([refresh.yml](../.github/workflows/refresh.yml)) runs every Monday (and on demand from the Actions tab):

1. `refresh.py` fetches public repos, the gist count, and ordered profile pins from GitHub.
2. `build_header.py` redraws the terminal card (`assets/header-*.svg`) from [profile.json](../profile.json),
   filling the `Latest` row from GitHub, and regenerates the Skills list in the README.
3. `update_releases.py` rewrites the "Recently shipped" line between the `releases` markers.
4. `update_featured.py` rewrites Featured from the first four public repository pins. Reorder the
   GitHub pins to change the cards. Gists are skipped, and an empty set of repository pins hides the section.
5. If anything changed, the bot commits it.

Featured uses the repo description without URLs, the homepage when set, and the repository for
Source. [profile.json](../profile.json) holds display names, existing thumbnails, and two description
exceptions. For a new pin, upload a custom GitHub social preview if you want an image. The refresh
caches a copy under `assets/featured/`. A pin with no available image gets a generated
16:9 terminal-style thumbnail with a pixel emblem derived from the repository
name, the profile website above the title, and an amber cursor after the last title line.
The emblem keeps the height of a website label plus a single-line title, even when the title wraps.
Run **Refresh profile** from the Actions tab to apply a pin change before Monday.
If the runner cannot read gist counts, the existing intro stays in place and
the rest of the profile still refreshes. A local run with a GitHub CLI session
that can read the count also updates the intro.

Run locally: `python tools/refresh.py` (uses `GITHUB_TOKEN`, `GH_TOKEN`, or `gh auth token`).
`python tools/build_header.py --offline` rebuilds the card without network access.
`python tools/preview.py` renders the README with GitHub's Markdown API into `_preview.html`.
