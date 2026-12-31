# How this profile builds itself

`README.md` and `assets/header-*.svg` are generated. Don't edit them by hand: the next refresh overwrites them.

## What you edit

| You want to change | Edit |
|---|---|
| Featured cards and their order | Your **GitHub pins**. All six pinned repos are Featured, in pin order |
| Which XIDA games the Games list shows | `feed.show` of the Games category in [data/showcase.json](../data/showcase.json). Their text and genres come from the website |
| Extra Featured cards, such as games | `featured.extra` in [data/showcase.json](../data/showcase.json) |
| A project's name, description, link or topics | The **repo itself** on GitHub: description, website, topics, README heading |
| Intro prose, section order, footer | [templates/README.md](../templates/README.md) |
| Header card rows, work line, tagline | [data/identity.json](../data/identity.json) |
| Skills lists | [data/skills.json](../data/skills.json) |
| Project categories and order, projects from other owners, name exceptions, gist picks, thumbnails | [data/showcase.json](../data/showcase.json) |
| Timeline rows | [data/history.json](../data/history.json) |

Pushing a change to `data/`, `templates/` or `tools/` regenerates the profile within a minute.

## Where each section comes from

- **Header card:** rows from `identity.json`.
  - `{years}` is counted from `coding_since_roughly`, a round year, and shown floored to 5 (25+, 30+), so it never reveals an exact age.
  - `{languages}` is the size of the Skills language list.
  - `{repos}`, `{gists}` and `{stars}` are exact counts from GitHub (stars cover repos and gists).
- **Intro:** the template's prose, filled with the same counts. The first year comes from your oldest repo or gist.
- **Featured:** the `extra` cards from `showcase.json`, then your repository pins (GitHub allows six).
  - Extra cards show in the order of the list. To feature a game from the Games list, add `{"name": "PinHall"}`: its link, description and genres come from that list. For anything else, also give a `url`, a `description` and `genres`.
  - `"source"` adds a Source link to its GitHub repository.
  - `"status": "Soon"` adds an extra label after the genres. Remove it when the project is out.
  - `"wide": true` makes an extra card fill the whole row. Its picture is the share image (`og:image`) of its web page, read on every refresh, stored under `assets/featured/` and cropped to 2:1 so the cards line up (a wide card keeps its own shape). It is downloaded again when its address changes, so the address must carry a version, such as `share.png?v=2928025e`. `alt` describes it. Without a share image, a title card is drawn. To remove a card, delete its entry.
  - Shape: every picture is 2:1, like GitHub social previews (1280x640), so the rows line up.
  - Labels: two beside the name. For a repository they come from its **GitHub topics**. `featured.labels` in `showcase.json` maps topics to labels: the first match in `kind`, then the first in `field`. The main language fills a gap.
  - Name: an exception in `showcase.json` names, else the repo README's first heading, else the slug in Title Case.
  - Image: the repo's social preview from its GitHub settings (cached under `assets/featured/`), else a generated title card. No picture is picked by hand.
- **Page layout:** Featured, Games, Tools, Agent skills and Libraries are open. Skills, Projects, Gists and Timeline are collapsed sections, in that order.
- **Recently shipped:** each repo's latest release from the last 90 days, newest first, at the top of the Projects section.
- **Games, Tools, Agent skills, Libraries and More projects:** the categories in `showcase.json`.
  - A repo joins the category whose `repos` list names it. Otherwise it joins the first category with a matching topic.
  - Featured repos are listed here too, so you can change your pins without losing a project from the page. Undescribed repos are skipped. Archived repos only show when a category's `repos` list names them.
  - Sorted by stars, then newest. A category's `first` list puts the named repos on top, in that order, and its `last` list puts them at the bottom.
  - `extra_repos` adds public repos of other owners, such as `XIDA/pinertia`. Their name, description, link, stars and releases are read live like your own, but they don't count in your repo and star totals or the Timeline.
  - `homepages` gives a repo a website link while its website field on GitHub is empty. Once that field is set, it wins.
  - `links` in a category adds projects without a public repo, such as XIDA Games: a name, a link and a description, written by hand. A game's `genres` show as labels beside its name, main genre first. `"status"` adds a label at the end of the description, such as `Contributor`. `"old": true` moves one into a collapsed "Archived" list at the end of the category. They come before the category's repos, have no Source link and don't count in your totals.
  - `feed` in a category adds games from a website's catalog, read on every refresh. Every game there is listed, in the catalog's order. `hide` is the blacklist: the ids of the games to leave out. The id is the last part of a game's address, such as `pinhall` in `games.xida.net/?pinhall`. The name, the first line of the description, up to two genres, the link and the state come from the website (an `archived` game goes into the "Archived" list, a `playtest` one gets a `Playtest` label), so change them there. A new game shows by itself, and one that the website no longer lists goes away. If the website is unreachable, its catalog is faulty, or it marks the answer as temporary (`no-store`, such as during an upload), the last games stay.
  - Categories marked `open` get their own heading. The rest sit in the collapsed Projects section.
  - To add a project, give it a matching topic on GitHub. Until you do, a repo created in the last 180 days still shows under "Other recent projects" (up to five), and the run log mentions it.
  - Warnings in the run log flag entries in `showcase.json` for repos or gists that were renamed or deleted.
- **Gists:** the most starred gists (older stars count for less, so old gists don't crowd out recent work), plus your newest from the last 60 days. Put a gist id in `include` to always show it.
  - Titles come from the first file name; `titles` in `showcase.json` overrides one.
  - All gists sit in the collapsed Gists section: Popular first, then Recent (newer gists favored), then a per-language count.
- **Skills:** `skills.json`.
- **Timeline:** your rows from `history.json`.
  - The Shared column counts repos and gists created in each period.
  - `{gists:WORD}` counts matching gists, rounded to 10.
  - Years after your last row get an automatic row built from your repos.

## The refresh

[refresh.yml](../.github/workflows/refresh.yml) runs:

- daily
- on pushes to the inputs
- from the Actions tab
- on a `repository_dispatch` of type `refresh-profile`

A release workflow in another repo can call `gh api repos/Shilo/Shilo/dispatches -f event_type=refresh-profile`. That needs a token with access to this repo.

1. `github.py` fetches the profile, pins and every public repo (including its README heading) in one GraphQL query, plus the `extra_repos` and all public gists. It saves the result to `generated/github.json`, which is only committed along with a visible change, so a new star alone makes no commit.
2. `feed.py` reads the game catalogs, kept in the same file. `render.py` builds the README from the template, the data files and that snapshot. `build_header.py` draws the card, and `update_featured.py` builds the cards.
3. The bot commits only when something changed. After 50 quiet days it makes an empty commit, so GitHub doesn't pause the schedule.

**Gist stars:** the Actions token can't read gists through GraphQL. Without help, the refresh reads them through REST, which has no stars, and keeps the star counts from the last snapshot. For live stars, add a repository secret `PROFILE_TOKEN`: a classic personal access token with **no scopes** (public data only). If it expires, runs fall back to the Actions token and warn you; nothing breaks.

**A run never fails because of GitHub.** Token order: `PROFILE_TOKEN`, then the Actions token, then no token for public endpoints. Brief network or server errors are retried. A failed pin or gist fetch reuses the last snapshot, and if GitHub is unreachable the whole page is rebuilt from it. If the push collides with another change, the run rebuilds on the latest `main` and retries. Only a failing test stops a run, so broken code never overwrites the README.

## Local commands

```sh
python tools/refresh.py            # fetch and rebuild (GITHUB_TOKEN, GH_TOKEN, or `gh auth token`)
python tools/refresh.py --offline  # rebuild from generated/github.json, no network
python tools/preview.py            # render with GitHub's Markdown API into _preview.html
python -m unittest discover -s tools
```

`generated/github.json` is a cache, not a live record: it is committed together with visible changes, so data that isn't shown (such as stars on unlisted repos) can lag behind GitHub.
