# How this profile updates itself

A GitHub Action ([refresh.yml](../.github/workflows/refresh.yml)) runs every Monday (and on demand from the Actions tab):

1. `refresh.py` fetches my public repos from the GitHub API once.
2. `build_header.py` redraws the terminal card (`assets/header-*.svg`) from [profile.json](../profile.json),
   filling the `Latest` row from GitHub, and regenerates the Skills list in the README.
3. `update_releases.py` rewrites the "Recently shipped" line between the `releases` markers.
4. If anything changed, the bot commits it.

Run locally: `python tools/refresh.py` (uses `GITHUB_TOKEN`, `GH_TOKEN`, or `gh auth token`).
`python tools/build_header.py --offline` rebuilds the card without network access.
`python tools/preview.py` renders the README with GitHub's Markdown API into `_preview.html`.
