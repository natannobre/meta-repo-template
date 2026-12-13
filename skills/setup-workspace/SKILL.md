---
name: setup-workspace
description: Turn this template into the meta-repository of your own product. Reads the repositories you point to by absolute path, writes the manifest, the map and the docs, clones everything into apps/, copies the files git ignores (.env, local keys) without reading their values, and proves the commands work. Use right after cloning the template, or to add a repository to the workspace later.
---

# Set up this workspace

The template describes a made-up store (`api`, `web`, `worker`). This skill
replaces it with the person's product. It reads the person's repositories and
never changes them: the workspace clones them again into `apps/`.

Throughout:

- Never print, read into the conversation or commit a secret value. Learn
  variable names only (the command is below) and move secret files with `cp`,
  without opening them.
- The person's folders are read-only: no commit, checkout, pull or edit there.
- Ask only what the files don't answer, all the questions together.
- Commit only after the person confirms the diff. Never push.

## 1. The repositories

Take the absolute paths from the person's message; if there are none, ask for
one absolute path per repository. Check each one with
`git -C <path> rev-parse --show-toplevel`.

## 2. Read each repository

For each path, find:

- **name**: the folder name, lowercase, with dashes.
- **url**: `git -C <path> remote get-url origin`. With no remote, put
  `url: <the absolute path>` in `workspace.local.yaml` (it is personal) and a
  placeholder in `workspace.yaml`, and tell the person.
- **branch**: `git -C <path> symbolic-ref --short refs/remotes/origin/HEAD`
  without `origin/`, or else `main` or `master`, whichever exists.
- **what it is**: its README, its own `AGENTS.md` or `CLAUDE.md`, its package
  description.
- **setup, dev, test**: the commands the repository already documents or
  scripts (`package.json`, `Makefile`, `pyproject.toml`, `Gemfile`, `go.mod`,
  `docker-compose.yml`). `setup` installs dependencies from the lockfile and
  prepares the database when a script for it exists.
- **port**: from the dev script, its config, `.env.example` or the
  framework's default. `bin/ws` gives each repository its port in `$PORT`,
  moved per task: the `dev` command must use it (`npm run dev -- --port $PORT`
  when the server doesn't read `PORT` by itself). Two repositories never share
  a port.
- **how it talks to the others**: a variable whose value points at another
  repository's local port becomes an `env` entry with `{<repo>.port}`; a
  database URL becomes one whose database name ends in `{db}`, for example
  `postgres://localhost:5432/<repo>_{db}`. Note contract files (OpenAPI,
  GraphQL schema, protobuf) for the map.
- **tools**: what `requires` lists (`node`, `python3`, `docker`, `ruby`...).

## 3. What git doesn't bring

A clone has none of the files git ignores, and a repository often needs some
to run. List the candidates by name, never by content:

```bash
git -C <path> ls-files --others --ignored --exclude-standard \
  | grep -Ev '(^|/)(node_modules|vendor|dist|build|tmp|log|coverage|\.venv|__pycache__)/' \
  | grep -Ei '(^|/)\.env|secret|credential|master\.key|\.key$|\.pem$|\.npmrc$'
```

Variable names in an env file, without values:
`sed -n 's/^\(export \)\{0,1\}\([A-Za-z_][A-Za-z0-9_]*\)=.*/\2/p' <file>`.

Show the person what you found, per repository, and ask which files the
workspace should bring. Then:

- Each confirmed file goes in that repository's `local_files`. After the clone
  (step 5), copy it with `cp -p <path>/<file> apps/<repo>/<file>`, creating
  folders as needed. `bin/ws` copies it into every task's worktree and refuses
  a file git would track.
- Variables the person keeps outside files (their shell, a password manager)
  go in `secrets`, by name. `bin/ws doctor` says whether each one is set,
  without printing it.
- Every variable in `env` that points at a database or another repository
  also goes in `guard.local_only`. `bin/ws` sets these in the environment of
  each command, and most `.env` loaders keep a variable that is already set,
  so the manifest's value wins over the copied file. If a repository's loader
  overrides the environment, tell the person: there the copied `.env` decides.

## 4. Write the workspace

Replace the store everywhere:

- `workspace.yaml`: `requires`, one entry per repository (`url`, `branch`,
  `port`, `setup`, `dev`, `test`, `env`, `secrets`, `local_files`) and
  `guard.local_only`. Keep it in the YAML subset its header describes;
  `bin/ws status` names the line if something is out of it.
- `AGENTS.md`: the title, the table of repositories, how they talk, the
  contract rule and the variables in the rules. Keep it a map of about 60
  lines; details stay in each repository's own docs.
- `docs/architecture.md`: how the repositories fit together.
- `skills/implement-ticket` and `skills/qa`: the product's repositories in
  place of `api` and `web`.
- `workspace.local.yaml.example`: the same example with one of the product's
  repositories.
- `README.md`: a short README for this workspace (what it is, the
  repositories, a teammate's first steps: `bin/ws sync`, copy the local files,
  `bin/ws doctor`, start the agent at the root), ending with a line saying it
  started from meta-repo-template.

Leave `bin/ws`, `test/` and the links in `.claude/skills` and `.agents/skills`
as they are.

## 5. Clone and check

1. `bin/ws sync` clones every repository into `apps/`. Copy the confirmed
   local files (step 3).
2. `bin/ws doctor` should end with everything `ok`; each `FAIL` says what to
   do.
3. Ask before the trial, saying what it does: it runs each repository's setup
   and tests, starts the stack, and may create databases ending in
   `_setup_check`. On yes:
   - `bin/ws task create setup-check <every repo>`
   - `bin/ws test --task setup-check`
   - `bin/ws dev start setup-check`; `bin/ws dev status setup-check` shows the
     ports. Check that each one answers, read `.ws/logs/setup-check/` for one
     that doesn't, then `bin/ws dev stop setup-check`.
   - `bin/ws task remove setup-check --delete-branch`
4. Fix the manifest for what failed and run the trial again. What you cannot
   fix goes in the report.

## 6. Finish

- If `origin` is the template, rename it: `git remote rename origin template`.
  A push then never goes to the template, and the person adds their own
  `origin` later.
- Show `git status` and a summary of the diff. On the person's yes, commit
  (`Set up the workspace for <product>`). Never push.
- Report in your reply, not in a file: the repositories, what the trial proved, what failed and why, the
  files copied (names only), the secrets still to set, the databases the
  trial left, and that new sessions should start at the root of this
  workspace.
