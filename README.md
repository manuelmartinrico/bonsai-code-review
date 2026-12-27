# Hermes: automatic PR reviews

When someone opens or updates a PR, Hermes checks out the code, reviews it and leaves a comment. When the PR is
merged, it writes down in Obsidian what the application does, and uses those notes in the next reviews.

## Example

One finding from a real review of a test PR, translated from Spanish and shortened:

> **Deleting completed items affects every user** (`Todo.Api/Todos/TodoApi.cs:53-58`)
> - **Problem:** `Where(todo => todo.IsComplete).ExecuteDeleteAsync()` does not filter by `OwnerId`. Any signed-in
>   user who calls `DELETE /todos/completed` deletes everyone else's completed items.
> - **Fix:** take `CurrentUser owner` and filter with `todo.OwnerId == owner.Id && todo.IsComplete`.
> - **If not fixed:** one user can delete everyone's history, and there is no way to get it back.

## Run it

You need Python 3 and either Docker (with its buildx plugin) or Podman; with both installed, Docker is used.
Create a `.env` file (never committed):

```
# GitHub token for the reviewed repo only: Contents read, Pull requests write
GH_TOKEN=...
# One of these two. From `claude setup-token`, for individual use:
CLAUDE_CODE_OAUTH_TOKEN=...
# Or an OpenRouter key; then OpenCode writes the reviews:
OPENROUTER_API_KEY=...
```

Keep comments on their own lines: anything after the `=` is part of the value. With both keys, the Claude account
is used. `MODEL=...` picks another model: a Claude Code name such as `MODEL=sonnet`, or an OpenRouter one such as
`MODEL=z-ai/glm-5.4`. With OpenRouter, the code under review is sent to OpenRouter and to the company behind that
model.

```
./run.py    # start or restart
./test.py   # check that everything answers, without posting anything
```

Set the reviewed repos in `REPOS`, at the top of `scripts/receiver.py`. All of them must have the same audience:
a review may quote the notes of any of them. On GitHub each repo needs two `pull_request` webhooks with content
type `application/json`, using the `WEBHOOK_SECRET` that `run.py` generates in `.env`: one to `/webhooks/pr` and
one to `/webhooks/notes`. The receiver listens only on `127.0.0.1:8644`, so GitHub needs a tunnel or a reverse
proxy in front of it.

Reviews and notes run one at a time, in the order they arrive. A review that fails leaves a short notice on the
PR; the reason is in `docker logs hermes` (or `podman logs hermes`). An event that could
not be fetched shows as a failed delivery in the webhook settings on GitHub, where it can be sent again.

## What is here

| File | What it is for |
|---|---|
| `scripts/receiver.py` | Checks the signature of each GitHub event and decides which ones start a job |
| `skills/pr-review`, `skills/pr-notes` | Instructions for the review and the notes, including their language |
| `scripts/fetch_pr.py`, `scripts/fetch_merged.py` | Fetch the PR code and conversation |
| `scripts/engine.py` | Runs Claude Code or OpenCode and limits what it can read and write |
| `scripts/gh_reviews_only.py` | Lets only reviews be posted, and never with a key inside |
| `Dockerfile`, `run.py`, `test.py` | Container, startup and checks |

The notes live in `obsidian/`, which is not committed either: open it with the Obsidian app.

## Credits

The review instructions include [ponytail](https://github.com/DietrichGebert/ponytail) and
[ub-mode](https://github.com/unclebob/ub-mode), both MIT: see `THIRD_PARTY_LICENSES.md`. Checking each finding with
an agent that has no context comes from
[elephant-goldfish-model](https://github.com/google/elephant-goldfish-model). The reviews are written with
Claude Code or with [OpenCode](https://github.com/anomalyco/opencode).

## License

MIT, see `LICENSE`.
