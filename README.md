# meta-repo-template

A starting point for a **meta-repository**: one repository that holds the
map, the commands and the rules of a product split across several
repositories, so every coding session with an agent (Claude Code, Codex,
Cursor) starts from the whole product instead of from zero.

It holds no product code. The product's repositories are cloned into a
gitignored `apps/` and keep their own history, CI and permissions. The
example is a made-up online store with three repositories: `api`, `web` and
`worker`.

## Layout

```text
.
├── AGENTS.md                    # the map agents read: repos, how they talk, commands, rules
├── CLAUDE.md                    # one line, @AGENTS.md, so Claude Code reads the same map
├── workspace.yaml               # the manifest: repos, branches, ports, commands, env
├── workspace.local.yaml.example # your machine's overrides (copy to workspace.local.yaml)
├── bin/
│   └── ws                       # the CLI: one Python file, standard library only
├── skills/                      # procedures agents load when needed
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
bin/ws task remove delivery-date --delete-branch   # refuses uncommitted work; deletes merged branches
```

Things to know:

- `workspace.yaml` uses a small subset of YAML (nested maps, one-line
  values, lists, `~` to drop a key in `workspace.local.yaml`), read by
  `bin/ws` itself so every machine reads it the same way.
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
