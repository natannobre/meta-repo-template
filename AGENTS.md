# Store workspace

This is a meta-repository: it holds no product code. The store is three
repositories, cloned into `apps/` by `bin/ws sync`, each with its own
history, CI and `AGENTS.md`. Start sessions here, at the root, so every agent
reads this map.

## The repositories

| Repo | What it is | Path | Read first |
|---|---|---|---|
| `api` | Orders, carts and shipping quotes. Node and Postgres. | `apps/api` | `apps/api/AGENTS.md` |
| `web` | Storefront and checkout. Calls `api` over HTTP. | `apps/web` | `apps/web/AGENTS.md` |
| `worker` | Emails and background jobs queued by `api`. | `apps/worker` | `apps/worker/AGENTS.md` |

Before changing a repository, read its own `AGENTS.md`: inside it, its rules
win over this file.

## How they talk

- `web` calls `api` over HTTP at `API_URL`. The contract is
  `apps/api/openapi.yaml`: change it in `api` first, then use it in `web`.
- `api` queues jobs in its database; `worker` runs them (emails, stock).
- More in `docs/architecture.md`.

## Commands

All from the root, with `bin/ws` (`bin/ws help` lists them):

- `bin/ws sync`: clone or update every repository.
- `bin/ws task create <name> <repo...>`: an isolated environment for a task
  (a worktree per repo, its own ports and database name, then each repo's
  `setup`). `bin/ws task remove <name> --delete-branch` cleans it up.
- `bin/ws dev start <task>` and `bin/ws dev stop <task>`: the task's stack.
- `bin/ws test --task <task>`: every repository's tests, the same way.
- `bin/ws doctor`: what this machine is missing.

## How a task goes

1. Create the task's environment and work only in `.worktrees/<task>/`,
   never in `apps/` directly.
2. Change the producer of a contract before its consumers (`api`, then
   `web`).
3. Run `bin/ws test --task <task>` and check the behavior with the task's
   stack running.
4. One pull request per repository, linked to each other, saying the merge
   order.

The skills in `skills/` hold the longer procedures (`implement-ticket`,
`qa`, and `setup-workspace` to add a repository).

## Rules

- Use `bin/ws` before running a repository's commands by hand: it sets the
  task's ports and database name and runs the guard.
- Run nothing against production. `bin/ws dev`, `test`, `each` and task
  setup refuse a `DATABASE_URL` or `API_URL` that is not this machine; do not
  work around it.
- Never print or commit secrets. `bin/ws doctor` says whether they are set.
- Keep this file a map. Details go in each repository's `AGENTS.md`, in
  `docs/` or in a skill.
