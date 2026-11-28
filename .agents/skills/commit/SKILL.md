---
name: commit
description: Use when asked to make Git commits for work in this repository.
---

# Commit changes

1. Read `git status --short` and the relevant diffs, including staged changes. Inspect new files before staging them.
2. Group the requested changes by purpose. Stage the files or hunks for one purpose at a time and review the staged diff. Preserve unrelated work, including anything the user already staged.
3. Write a short subject starting with a verb that names the change, such as `Add the research note workflow`. Add a body only when the reason would be hard to infer from the diff.
4. Create the commit, then inspect the new commit and working tree. Report its short hash and subject. Push only when requested.
