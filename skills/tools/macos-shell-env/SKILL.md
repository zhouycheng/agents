---
name: macos-shell-env
description: Deploy and troubleshoot this workstation project's zsh environment, completions, proxy functions and Flutter shell source while preserving unrelated user configuration.
---

# macOS shell environment

Use `~/Worker.localized/dev-env` as the project root. Read its README before applying changes.

Run `dev-env check shell` first. The source is `manifest/zsh/zshrc.snippet`. Preserve user content outside the managed section. After an authorized `dev-env apply shell`, run `dev-env verify shell` and check completion in a fresh shell.

Verify only the affected component with `dev-env verify`.

`proxy on|off|status` controls terminal variables and managed Gradle JVM options. It does not switch system proxy, TUN or an already-running IDE. `flutter_source mirror|official|status` controls shell and future GUI processes; restart an IDE to observe GUI changes. For a completion failure use [zsh-completion.md](references/zsh-completion.md), selecting only the relevant diagnostic section.
