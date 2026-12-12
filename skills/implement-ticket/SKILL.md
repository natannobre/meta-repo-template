---
name: implement-ticket
description: Take a ticket from its description to one pull request per repository in this workspace. Use when asked to implement a ticket, issue or feature that touches the store's repositories.
---

# Implement a ticket

1. Read the ticket and `AGENTS.md`. Name the repositories it touches and the
   contract between them. Ask only what the ticket and the code don't answer.
2. `bin/ws task create <short-name> <repo...>`. Work only in
   `.worktrees/<short-name>/`.
3. Read the `AGENTS.md` of each repository you will change.
4. Change the producer of the contract first (`api`), then its consumers.
5. `bin/ws test --task <short-name>` until every repository passes. Then
   check the behavior with the `qa` skill.
6. Commit in each worktree. Open one pull request per repository with the
   same title; link them to each other and state the merge order.
7. After the merges: `bin/ws task remove <short-name> --delete-branch`.
