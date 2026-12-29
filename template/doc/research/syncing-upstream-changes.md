Q: With `recopy`, I saw a list where copier detected a conflict and then decided to overwrite or skip. For those files I already changed in the consumer repo, I would still like to use copier for "merging in" updates made in this repo. Apart from copying things over manually, how can copier assist me? I was hoping for some mechanism similar to a Rails upgrade: when the upgrade detects conflicting files, you can at least diff the changes and use that diff to generate a consolidated version. So a "diff and merge" approach is roughly what I'm looking for. Any recommendations?

---

Opus 5.6:

Yes, `copier update` does this: it's a three-way merge, whereas `recopy` only knows overwrite or skip. **The catch is that this template excludes the starter files from updates**, so those need a small Git command instead.

I tested both cases going from v0.2.0 to v0.3.0 with local edits.

## Skills, `.ai-commit/`, `.githooks/`, `doc/ai-log/README.md`

```bash
uvx copier@latest update
```

Copier compares the old template version, the new one and your file:
- **Separate changes:** both are kept automatically.
- **Changes to the same lines:** you get conflict markers, and Git lists the file as unmerged. You can resolve it in VS Code's merge editor or with `git mergetool`.

If you prefer separate reject files to markers, add `--conflict rej`.

## `AGENTS.md`, `README.md`, `doc/README.md` and the other starter files

Git can do the same merge. For example, for `AGENTS.md`:

```bash
git clone https://github.com/emboss/text-first-starter /tmp/tfs
git -C /tmp/tfs show v0.2.0:template/AGENTS.md > /tmp/base   # version your file came from
git -C /tmp/tfs show v0.3.0:template/AGENTS.md > /tmp/new    # version you want
git merge-file -L mine -L base -L template AGENTS.md /tmp/base /tmp/new
```

In my test this added the new plan rules to `AGENTS.md` and kept a local rule. To see which starter files changed at all:

```bash
git -C /tmp/tfs diff v0.2.0 v0.3.0 -- template/AGENTS.md template/README.md template/doc template/.gitattributes
```

Between these two versions, only `AGENTS.md` and `doc/plans/README.md` did. The output also includes `doc/ai-log/README.md`, which `update` already handles.

## If you already ran `recopy`

`recopy` sets `_commit` in `.copier-answers.yml` to the new version, so `update` then has nothing left to merge. If it overwrote edits you want to keep, undo it with Git (restore the files, or revert the commit) and run `update` instead. For the starter files, use the `_commit` value from before the `recopy` as the base. `git log -p .copier-answers.yml` shows it.

## Recommendation

Use `update` as your default, and keep `recopy --force` for resetting to the template. Merge the starter files by hand only when the diff shows a change you want. If you expect to do that often, I could add the `merge-file` steps to "Getting updates" in the README.