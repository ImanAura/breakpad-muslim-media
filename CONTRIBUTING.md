# Contributing to Breakpad Muslim Media

Jazakallahu khayran for helping. Breakpad stays small and calm on purpose, so every change is weighed against one
question: does it help someone keep up with what truly matters, without the pull of social media?

## Ways to help

- **Suggest a trusted source.** Islamic scholars and institutes, non-English outlets and regional news are the most
  welcome. Open a [source suggestion](https://github.com/ImanAura/breakpad-muslim-media/issues/new?template=source.yml).
- **Report a bug.** Open a [bug report](https://github.com/ImanAura/breakpad-muslim-media/issues/new?template=bug.yml).
- **Send a pull request.** For anything larger than a small fix, please open an issue first so we can agree on the
  approach.
- **Security problems** are never reported in public issues: see [SECURITY.md](SECURITY.md).

## What fits Breakpad

- Sources with an editorial standard: newsrooms, scholars, research institutions and first-hand announcements.
- No entertainment, celebrity gossip, sports scores, memes, rage bait or sectarian debate.
- Nothing that tracks readers, adds accounts or ads, or ranks by likes and views.
- Religious text (Quran, hadith, prayer times) always comes from public sources, never from an AI.

## Run it for development

```bash
cd backend
uv sync
uv run uvicorn breakpad.main:app --reload --port 8000
```

Then open http://localhost:8000. The frontend in `frontend/` has no build step: edit and reload. When you change
anything in `frontend/`, raise `VERSION` in `frontend/sw.js` so installed apps pick up the change.

Useful commands:

```bash
uv run python -m breakpad.cli stats      # what is in the database
uv run python -m breakpad.cli recluster  # regroup stories after changing the grouping settings
```

## Adding a source

Every source is one line in `backend/breakpad/catalog.py`. Before adding one, check that:

1. its feed works without an account or API key;
2. it is a trusted outlet, not an aggregator or a content farm;
3. its category fits (World, AI, Tech, Science, Business, Islam and the others in `CATEGORY_LABELS`).

## Pull requests

- Keep each pull request to one change, and describe what it changes for readers.
- Never commit keys, `.env` files or the `backend/data/` folder.
- CI runs Breakpad from a fresh copy and builds the Docker image; please make sure it passes.

By contributing you agree that your work is published under the [MIT licence](LICENSE).
