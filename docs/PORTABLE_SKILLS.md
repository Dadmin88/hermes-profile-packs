# Portable skills: settings and prerequisites

A skill here has to work for a team it has never met. One team has a monorepo, another ten repositories. One reviews on GitHub, another on GitLab. This page is for skills whose procedure depends on such differences. A skill that works the same everywhere needs none of it.

## 1. Settings, not assumptions

What differs between teams is a **setting**, declared in the skill's frontmatter:

```yaml
metadata:
  hermes:
    config:
      - {key: delivery.default_branch, description: "Default branch name, or detect", default: "detect"}
```

Hermes stores the value in the profile's `config.yaml`, under `skills.config.<key>`:

```bash
hermes -p <profile> config set skills.config.delivery.default_branch trunk
```

Hermes saves the value with a notice that the key is not a built-in one; `--force` skips the notice.

**How the agent sees the value.** When a skill is started as a command or preloaded, Hermes adds a `[Skill config]` block with the current values. When the agent opens the skill itself, it sees only the declared defaults. So the skill says where to look, in these words or equivalent:

> Current values are in the `[Skill config]` block. When there is none, run `hermes config get skills.config --json`; a key missing there has its default.

**In the body**, a `## Configuration` section says what each setting changes. For `detect`, it says how to detect the value. Never fall back silently to one team's habit.

### Setting registry

Two skills that declare the same key read the same value, so a key has one meaning and one default, listed here.

| Key | Values | Default | Meaning |
|---|---|---|---|
| `delivery.code_host` | github, gitlab, bitbucket, other, detect | detect | Where code is reviewed. Decides the CLI and the words (pull request or merge request). Detect from `git remote get-url origin`. |
| `delivery.repo_layout` | single, monorepo, multi-repo, detect | detect | How the code is split across repositories. |
| `delivery.repos` | paths or URLs, comma-separated | (empty) | The working copies this profile may read or change. Empty: the current directory. |
| `delivery.default_branch` | a branch name, detect | detect | The default branch. Detect: what follows `origin/` in the output of `git symbolic-ref --short refs/remotes/origin/HEAD`; never assume `main`. |

Add a key with the first skill that reads it, and only when no row fits.

Commands for a common value, such as `gh` for github, are examples. For any other value, give the generic step.

## 2. Prerequisites

A skill that needs access says so before it starts, and stops cleanly without it. Declare it in the frontmatter:

- `required_environment_variables` and `required_credential_files`: Hermes checks these, and marks the skill as needing setup when one is missing;
- `metadata.hermes.prerequisites.commands`: the command-line tools the procedure may run. Hermes does not check these, so the body does.

In the body, a short `## Prerequisites` section lists each need, why it is needed and how to check it. It ends with the stop rule: say what is missing, what it blocks, and the smallest access that would unblock it. Never replace data that could not be read with an estimate, and never report "nothing found" when the lookup failed.

## 3. What is checked

`python scripts/check_skill_settings.py` runs in `python validate.py`. It looks only at role-owned skills that declare settings:

- each key is in the registry, with the registry's default;
- the skill's `## Configuration` section explains each key;
- each registry row is read by at least one skill.

`fresh-main-evidence`, in the software architect profile, is a complete example.
