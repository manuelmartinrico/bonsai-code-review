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
# Repos to review, separated by commas
REPOS=owner/repo,owner/other
# GitHub token for those repos only: Contents read, Pull requests write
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

All the repos in `REPOS` must have the same audience: a review may quote the notes of any of them. On GitHub, add
one webhook to `/webhook` for the `pull_request` events, with content type `application/json` and the
`WEBHOOK_SECRET` that `run.py` generates in `.env`: one per repo, or a single one for a whole organization. The
receiver listens only on `127.0.0.1:8644`, so GitHub needs something in front of it: see [On a server](#on-a-server).

`NOTES_REMOTE=https://github.com/owner/notes.git` in `.env` also keeps the notes in that repo, which the token must
be able to write: clone it and open it with Obsidian. Where a person and Hermes changed the same lines of a note,
the person's lines stay.

Reviews and notes run one at a time, in the order they arrive. A review that fails leaves a short notice on the
PR; the reason is in `docker logs hermes` (or `podman logs hermes`). An event that could
not be fetched shows as a failed delivery in the webhook settings on GitHub, where it can be sent again.

## On a server

`deploy/` creates one small AWS machine with Terraform. GitHub reaches it through CloudFront, which gives it an
HTTPS address with no domain to buy; nothing else gets in, and there is no SSH. Every push to `main` updates it
from GitHub Actions, with no AWS keys stored on GitHub.

1. Save the server's `.env` in AWS. It needs the lines above plus `WEBHOOK_SECRET=` (64 random characters) and
   `BIND=0.0.0.0`: `aws ssm put-parameter --name /hermes/env --type SecureString --value file://.env`
2. `cd deploy && terraform init && terraform apply -var region=us-east-1 -var repo=owner/hermes-code-review`
3. Copy the three `github_settings` it prints into the repo, under Settings > Secrets and variables > Actions.
4. Run the Deploy workflow by hand once (Actions > Deploy > Run workflow): it builds and starts Hermes.
5. Use the `webhook_url` it printed in the GitHub webhooks.

To change a secret, repeat step 1 with `--overwrite` and run the Deploy workflow again.

## What is here

| File | What it is for |
|---|---|
| `scripts/receiver.py` | Checks the signature of each GitHub event and decides which ones start a job |
| `skills/pr-review`, `skills/pr-notes` | Instructions for the review and the notes, including their language |
| `scripts/fetch_pr.py`, `scripts/fetch_merged.py` | Fetch the PR code and conversation |
| `scripts/engine.py` | Runs Claude Code or OpenCode and limits what it can read and write |
| `scripts/gh_reviews_only.py` | Lets only reviews be posted, and never with a key inside |
| `Dockerfile`, `run.py`, `test.py` | Container, startup and checks |
| `deploy/`, `.github/workflows/deploy.yml` | The AWS server and its automatic updates |

The notes live in `obsidian/`, which is not committed either: open it with the Obsidian app.

## Credits

The review instructions include [ponytail](https://github.com/DietrichGebert/ponytail) and
[ub-mode](https://github.com/unclebob/ub-mode), both MIT: see `THIRD_PARTY_LICENSES.md`. Checking each finding with
an agent that has no context comes from
[elephant-goldfish-model](https://github.com/google/elephant-goldfish-model). The reviews are written with
Claude Code or with [OpenCode](https://github.com/anomalyco/opencode).

## License

MIT, see `LICENSE`.
