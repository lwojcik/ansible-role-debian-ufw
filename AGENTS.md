# Working in this repository

This is the Ansible role `lwojcik.debian_ufw`. It supports Debian 13 (trixie) and ansible-core 2.21 or newer. [README.md](README.md) describes how to use it.

Entry point names, variable names, the comments of the rules it adds (`<prefix>:<owner>:...`) and the files installed on servers are the public interface. Treat renaming or removing any of them as a breaking change.

The role depends on no other role or collection. ufw is Debian's own; add to it, and change it only for what a variable asks for. `library/ufw_managed_rules.py` calls the `ufw` command, because `ufw` has quirks the community module does not handle: IPv4 and IPv6 rules are numbered in separate lists, and `insert` fails on an empty list.

## Checks

```sh
pip install -r requirements-test.txt
```

| Command | Checks | Needs |
|---|---|---|
| `ansible-lint` | Ansible and YAML | |
| `shellcheck --shell=sh .githooks/commit-msg tests/*.sh` | Shell scripts | |
| `tests/molecule.sh` | The role converges, is idempotent, changes and removes rules, and refuses bad settings | Docker with privileged containers, `rsync` |

## Conventions and releases

Conventional Commits (`git config core.hooksPath .githooks`), tests in CircleCI, releases through the Release workflow, which uses [lwojcik/github-action-ansible-galaxy-release](https://github.com/lwojcik/github-action-ansible-galaxy-release) and has a dry run option. The version is the git tag; do not tag or edit `CHANGELOG.md` by hand. The workflow needs the secrets `GALAXY_API_KEY` and `RELEASE_TOKEN`.
