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

You need Podman and Python 3. Create a `.env` file (never committed):

```
GH_TOKEN=...                  # GitHub token for the reviewed repo only: Contents read, Pull requests write
CLAUDE_CODE_OAUTH_TOKEN=...   # from `claude setup-token`; for individual use
```

Instead of a Claude account you can use `OPENCODE_ZEN_API_KEY`, `OPENCODE_GO_API_KEY` or `OPENROUTER_API_KEY`.
`MODEL=...` overrides the model.

```
./run.py    # start or restart
./test.py   # check that everything answers, without posting anything
```

Set the reviewed repo in `config.yaml`, in both routes, and in `test.py`. On GitHub it needs two `pull_request`
webhooks, using the `WEBHOOK_SECRET` that `run.py` generates in `.env`: one to `/webhooks/pr` and one to
`/webhooks/notes`.

## What is here

| File | What it is for |
|---|---|
| `config.yaml` | Which GitHub events are accepted and what each task may do |
| `skills/pr-review`, `skills/pr-notes` | Instructions for the review and the notes, including their language |
| `scripts/fetch_pr.py`, `scripts/fetch_merged.py` | Fetch the PR code and conversation |
| `scripts/claude_code.py` | Does the work with the Claude Code account |
| `scripts/gh_reviews_only.py` | Lets only reviews be posted, and never with a key inside |
| `plugins/notes` | Permission to write notes when Claude Code is not used |
| `Dockerfile`, `run.py`, `test.py` | Container, startup and checks |

The notes live in `obsidian/`, which is not committed either: open it with the Obsidian app.

## Credits

The review instructions include [ponytail](https://github.com/DietrichGebert/ponytail) and
[ub-mode](https://github.com/unclebob/ub-mode), both MIT: see `THIRD_PARTY_LICENSES.md`. Checking each finding with
an agent that has no context comes from
[elephant-goldfish-model](https://github.com/google/elephant-goldfish-model). It runs on
[Hermes Agent](https://github.com/NousResearch/hermes-agent).

## License

MIT, see `LICENSE`.
