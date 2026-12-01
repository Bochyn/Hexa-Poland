# Contributing to Hexa Poland

Thank you for wanting to make the map better. Hexa Poland shows Poland's official data on one interactive hex map, and
it grows with every dataset, correction and idea that people bring. You do not need to write code to help.

## Ways to help

| You have | Do this |
|---|---|
| A public dataset the map should hold | Open [Propose a dataset](https://github.com/Bochyn/Hexa-Poland/issues/new?template=dataset.yml) |
| A number, name or link that looks wrong | Open [Report a problem](https://github.com/Bochyn/Hexa-Poland/issues/new?template=problem.yml) |
| An idea: a lens, a view, a comparison | Open [Share an idea](https://github.com/Bochyn/Hexa-Poland/issues/new?template=idea.yml) |
| A fix or a feature in code | Open a pull request against `dev`; for a larger change, say so in an issue first (see below) |

A good dataset proposal names the publisher, links to the file (not only to a web page), states the licence or terms of
use, and says what one row describes: a gmina, a powiat, a voivodeship or a point on the map. The map shows only what a
publisher's file says, so a dataset without a downloadable file cannot be added.

## How a change gets in

Most contributions need no code: a dataset, a correction or an idea goes through the issue forms, and the maintainer
takes it from there.

For code, the path is short and deliberate:

1. Fork the repository and untick "Copy the `main` branch only", so that your fork has `dev`. For anything larger
   than a small fix, open an issue first and say what you would like to build, so the maintainer can agree on the
   change with you before you write it.
2. Create a branch from `dev` in your fork and make the change, with a test for any logic that is not trivial.
3. Run the checks listed under "Before you open a pull request".
4. Open a pull request and set its base branch to `dev` (GitHub offers `main` first). Say what changed and why.

The maintainer reviews every pull request. Nothing is merged automatically, and the live site is published by the
maintainer by hand from `main`, so a pull request can never change the site on its own. Small pull requests that do one
thing are reviewed fastest.

`main` holds the released version. `dev` is where work is collected before a release.

## Run it

You need [uv](https://docs.astral.sh/uv/), Node 22 or newer for the browser tests and the packaged pages, and
[ripgrep](https://github.com/BurntSushi/ripgrep) for the pre-push scan.

```bash
uv run --frozen python -m pipeline serve                 # the site on http://127.0.0.1:8765
uv run --frozen python -m unittest discover -s tests     # all tests
uv run --frozen python -m pipeline check                 # validate web/data
uv run --frozen python -m pipeline all                   # fetch, process, build, then check
HEXA_BROWSER_TESTS=1 uv run --frozen python -m unittest tests.test_browser_phone   # the map on a phone, in a real browser
```

Always run `uv` with `--frozen`; `uv.lock` does not change.

The last command is not part of the default run. It opens the map in headless Chrome as a phone, once at full speed and
once as a slow device (a touch screen, a processor slowed four times, no graphics card), and checks that a drag, a pinch
and a flight to a powiat never wait for a full redraw and that the map sharpens afterwards. It needs Chrome, found on its
usual path or through `CHROME_PATH`, and nothing else. The same file tests the Safari engine when `HEXA_PLAYWRIGHT`
points at a `playwright-core` folder installed outside the repository, with its WebKit build downloaded. Run it after any
change to drawing or gestures: the Safari engine and slow phones fail in ways desktop Chrome does not show.

Developer tools: `node web/dev/cards/pages.mjs --base <site address>/ --out dist` writes the static powiat pages without
a browser, `web/dev/art.html` shows every drawn icon, and `node web/dev/trailer/render.mjs --out <dir>` renders the
32-second trailer from the live data.

## Where things live

| Path | What |
|---|---|
| `pipeline/` | The data pipeline in Python: sources, builders, checks, packaging |
| `web/` | The site: plain ES modules and Canvas 2D. `web/data/` is built by the pipeline and tracked |
| `web/dev/` | Developer pages: the powiat page generator, the trailer renderer, the art gallery |
| `docs/DATA_CONTRACTS.md` | The contract of every file in `web/data/` |
| `tests/` | The test suite; `test_web_*.py` run the browser code under Node |
| `tests/browser/` | Scripts that drive a real browser for `test_browser_phone.py` |
| `tools/` | The pre-push scan and its hook installer |

## Data rules

These rules are what makes the map trustworthy. A change that breaks one of them is not merged.

1. **Sources only.** Every entry and every number in `web/data/` comes from a publisher's file. Nothing is written from
   memory. Missing data is `null`, never 0.
2. **Rules are data.** Every selection rule, estimate and caveat is written as text in the data file, and the site
   shows it. An estimate carries a flag and the sign "≈".
3. **Contract first.** Change `docs/DATA_CONTRACTS.md`, then the pipeline, then the site. Changes are additive: a field
   the site reads stays until the site stops reading it.
4. **Two languages.** Text fields in the data are English with the Polish text beside them in a `_pl` field;
   `pipeline check` fails when one is missing. Interface strings live in `web/js/i18n/` in both languages. Proper names
   stay as published.
5. **Polite downloads.** One request at a time per host with a pause, always through `pipeline/core/fetch.py` and its
   cache. A source that defends itself against automated clients (CAPTCHA, bot protection, login) is downloaded by a
   person or left out.
6. **A memorial is not an attraction.** The Auschwitz-Birkenau memorial site has its own category, no rank and no
   visitor count, and no text calls it a wonder.

## Code rules

- Python uses the standard library only. JavaScript is plain ES modules. No new dependencies and no build step.
- The code carries no comments. Names say what a thing is, tests say what it must do, and anything a reader of the map
  needs to know is a rule in the data file, shown on the site. Explanations for developers belong in this file and in
  `docs/DATA_CONTRACTS.md`.
- All art is drawn in code. No assets, fonts, screenshots or trademarks from any game.
- The site loads nothing from other hosts. `web/index.html` has no inline script or style, so the packaged
  Content-Security-Policy stays strict.
- Every piece of data text passes through the escaping helper before it joins HTML.
- Logos of companies and sports clubs are the two exceptions to drawn art. Each comes from Wikimedia Commons or the
  owner's own website, is stored with its source address, stays the copyright and the trademark of its owner, and is
  removed on the owner's request (see [NOTICE.md](NOTICE.md)).

## Before you open a pull request

```bash
uv run --frozen python -m unittest discover -s tests
uv run --frozen python -m pipeline check
tools/prepush_scan.sh
```

All three pass, and the site starts without an error in the browser console. Please keep out of commits: secrets, keys
and tokens, personal data, local absolute paths, raw downloads (`data/` is not tracked) and anything taken from a game.
`tools/install_hooks.sh` installs a pre-push hook that runs the scan for you; it also runs your own script first if you
keep an executable one at `.git/info/pre-push-local`.

Commits are in English: one sentence that says what changed and why.

## Licence of contributions

The code is under the MIT licence (see [LICENSE](LICENSE)). By opening a pull request you agree that your contribution
is published under the same licence. Data stays under the terms of its publisher, listed in [NOTICE.md](NOTICE.md).

## Conduct and security

Everyone taking part follows the [code of conduct](CODE_OF_CONDUCT.md). If you find a security problem, please do not
open a public issue: follow [SECURITY.md](SECURITY.md).
