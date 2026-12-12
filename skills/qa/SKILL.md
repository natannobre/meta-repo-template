---
name: qa
description: Check a task's behavior end to end with its own stack running, and record the evidence in the pull requests. Use after the tests pass, before asking for review.
---

# QA

1. `bin/ws dev start <task>`; `bin/ws dev status <task>` shows the ports.
2. Go through each acceptance criterion the way a user would: the page in
   `web` (a browser tool if you have one), the request to `api`.
3. Record what you checked and what you saw in each pull request: the step,
   the result, a screenshot or the response.
4. `bin/ws dev stop <task>`.
