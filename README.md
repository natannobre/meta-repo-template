# meta-repo-template

A starting point for a **meta-repository**: one repository that holds the
map, the commands and the rules of a product split across several
repositories, so every coding session with an agent (Claude Code, Codex,
Cursor) starts from the whole product instead of from zero. The article
[How a meta-repository improves your coding sessions](https://natannobre.com/blog/how-a-meta-repository-improves-your-coding-sessions/)
walks through it.

It holds no product code. The product's repositories are cloned into a
gitignored `apps/` and keep their own history, CI and permissions. The
example is a made-up online store with three repositories: `api`, `web` and
`worker`.

The store doesn't exist. `workspace.yaml` points to placeholder repositories
(`your-org/store-*`), so `apps/` stays empty until you replace them with
yours; `bin/ws sync` stops with a clone error on the placeholders.

## Layout

```text
.
├── AGENTS.md                    # the map agents read: repos, how they talk, commands, rules
├── workspace.yaml               # the manifest: repos, branches, ports, commands, env
├── workspace.local.yaml.example # your machine's overrides (copy to workspace.local.yaml)
├── bin/
│   └── ws                       # the CLI: one Python file, standard library only
├── skills/                      # procedures agents load when needed
│   ├── setup-workspace/SKILL.md # turns this template into your product's workspace
│   ├── implement-ticket/SKILL.md
│   └── qa/SKILL.md
├── .claude/skills/              # links to skills/ for Claude Code
├── .agents/skills/              # links to skills/ for Codex
├── docs/
│   └── architecture.md          # how the repos fit together
├── test/                        # tests for bin/ws
├── apps/                        # gitignored: api/, web/, worker/ cloned by `ws sync`
└── .worktrees/                  # gitignored: one folder per task, a worktree per repo
```

## Use it

The quickest way is to paste this into the agent of your choice. Replace
`~/code/my-workspace` with the folder where you want the workspace, and the
two example paths with the absolute paths of your repositories, one per line:

```text
Clone https://github.com/natannobre/meta-repo-template into ~/code/my-workspace
and follow its skills/setup-workspace/SKILL.md. My repositories are:
- /absolute/path/to/repo-one
- /absolute/path/to/repo-two
```

The `setup-workspace` skill reads your repositories without changing them and
rewrites the manifest, the map and the docs for your product. It clones
everything into `apps/`, copies the files git ignores, such as `.env`, without
reading their values, and runs a trial task. It asks before the trial and
before committing, and never pushes.

By hand:

1. Click "Use this template" (or clone it), then replace the three repos in
   `workspace.yaml` with yours: URL, branch, port, and the `setup`, `dev` and
   `test` commands each one already has.
2. Rewrite `AGENTS.md` for your product. Keep it a map: what each repo is,
   where it lives, how they talk, the commands and the rules that matter
   everywhere. Details go in each repo's own `AGENTS.md`, in `docs/` or in a
   skill.
3. `bin/ws sync` clones everything into `apps/`; `bin/ws doctor` says what
   the machine is missing.
4. Start your agent at the root of this repository.

A task, from start to pull requests:

```bash
bin/ws task create delivery-date api web   # a worktree per repo, own ports and database name
bin/ws dev start delivery-date             # the task's stack, next to any other task's
bin/ws test --task delivery-date           # every repo's tests, the same way
bin/ws task remove delivery-date --delete-branch   # refuses uncommitted work; deletes branches already merged
```

Things to know:

- There is no `CLAUDE.md` on purpose. Claude Code (v2.1.277 or later) and
  Codex both read `AGENTS.md` themselves, and Claude Code also reads a
  repository's own `AGENTS.md` when it opens a file there. A `CLAUDE.md` at
  the root would turn that off: Claude Code then reads `CLAUDE.md` files
  only. On older Claude Code versions, add a `CLAUDE.md` containing
  `@AGENTS.md`.
- `--delete-branch` uses `git branch -d`, so it deletes a task branch only
  when your local checkout already contains it (run `bin/ws sync` first; a
  squash merge is not detected, and the branch is kept).
- `workspace.yaml` uses a small subset of YAML (nested maps, one-line
  values, lists, `~` to drop a key in `workspace.local.yaml`), read by
  `bin/ws` itself so every machine reads it the same way.
- Files a repo needs that git ignores (`.env`, local keys) go in its
  `local_files`. Put them in `apps/<repo>` once; every task's worktree gets a
  copy, `bin/ws` refuses a file git would track, and `bin/ws doctor` names
  the ones missing. Secrets kept in your shell go in `secrets` instead.
- A task's database is only a name (`{db}` in `env`); each repo's `setup`
  creates it. Files that `setup` writes should be gitignored in that repo,
  or every task looks like it has uncommitted work.
- Ports move by 100 per task, counted per clone of this repository: two
  clones on one machine need different `port` values in their
  `workspace.local.yaml`.
- `dev`, `test`, `each` and task setup refuse to run when a variable listed
  in `guard.local_only` points to a host that is not this machine.

`bin/ws help` lists every command. Run the CLI's tests with
`python3 -m unittest discover -s test`.

## Start small

You don't need all of it on day one. Add each level when the previous one
stops being enough:

1. **A home repo**: `AGENTS.md` with one pointer per repository, how they
   talk and a few rules, plus the skills you share, in one copy. Clone your
   repositories inside it, gitignored.
2. **Manifest and CLI**: `workspace.yaml` and `bin/ws` with the three
   commands you repeat most.
3. **Isolated tasks and guardrails**: worktrees, ports and databases per
   task, and checks in code (the CLI refuses a database that is not this
   machine; `doctor` never prints a secret).

## What it costs

- `bin/ws` becomes a second product: it needs tests and care like any code.
- `AGENTS.md` grows by accretion. Every line is read in every session; prune
  it.
- Docs drift from the code. Point to files instead of copying them.
- A change across repositories is several pull requests with a merge order,
  not one atomic commit.
- Skills are written for the models you have today. When you switch models,
  revisit them: a check the new model already does on its own only adds
  cost.

## Credits

The pattern has many names and parents: Google's `repo` tool, the `meta`
tool, and the home repo pattern described on AI Hero. This template is one
way to put the pieces together.

## License

MIT
