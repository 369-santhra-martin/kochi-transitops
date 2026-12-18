# Commit identity and review safety

The original development range from 08d624b exclusive to f2b46ce inclusive contains seven commits with Dinu Johnson in both Git fields. In order they are aab3fcc, 9a6c4c7, 9f49ef8, bba9903, 75e3264, 21b3e92 and f2b46ce. The home configuration supplied this identity. The repository configuration now takes precedence. A fresh clone will need the local settings again.

Before each session, in the intended checkout, run

```sh
git config --local user.name "Santhra Martin"
git config --local user.email "370574090+369-santhra-martin@users.noreply.github.com"
git config --show-origin --get-regexp '^(user|author|committer)\.'
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
```

If either identifier differs, inspect GIT_AUTHOR_*, GIT_COMMITTER_*, GIT_CONFIG_* and command overrides without printing secrets. Do not commit until both match. Use the Git CLI and include the Codex co-author trailer. A publishing service that creates its own commits can choose different metadata. Push existing objects directly. Compare local and fetched head IDs, inspect both names and emails with git log and verify GitHub's raw commit fields. Hosted workflows remain unconfirmed, so include [skip ci] on the tip of each push and do not dispatch workflows.

## Optional historical correction, approval required

1. Freeze writes and confirm the current remote tip, merge base, branch protections, outstanding reviews and PR #1. Save a local backup ref and verify a bundle of the original chain.
2. Only with explicit approval, reconstruct the linear branch on an isolated temporary local ref rooted at unchanged 08d624b. Reuse each original tree and original message, preserving dates, order and any attribution trailers. Change both identities for the seven listed commits. Add a Codex co-author trailer where absent, leaving original engineering text intact. Reparent later commits with their metadata unchanged. Stop on unexpected merges or signatures.
3. Compare every tree and message in order, review the trailer-only differences, rerun checks and obtain confirmation of the replacement tip. Descendant hashes change and GitHub may dismiss previous reviews.
4. Only with explicit rewrite and push permission, use a lease pinned to the recorded remote SHA for the development ref alone. Abort on drift. Verify PR #1 still targets unchanged main and inspect the fetched identities. Retain the backup for a separately approved rollback. No rewrite has been performed.
