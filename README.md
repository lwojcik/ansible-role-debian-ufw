# lwojcik.debian_ufw

[![CircleCI](https://dl.circleci.com/status-badge/img/circleci/V1dwBRtheV4cbV1fcyMadH/P1SGszayUtaeQcGRcdQD1P/tree/main.svg?style=shield)](https://dl.circleci.com/status-badge/redirect/circleci/V1dwBRtheV4cbV1fcyMadH/P1SGszayUtaeQcGRcdQD1P/tree/main)

Sets up Debian's [ufw](https://wiki.debian.org/Uncomplicated%20Firewall%20%28ufw%29) firewall from lists of trusted IPs and open ports. It keeps the rules in step with your lists, so an address or port you remove is closed again.

Supported and tested: Debian 13 (trixie), ansible-core 2.21 or newer.

## Install

In `requirements.yml`:

```yaml
roles:
  - name: lwojcik.debian_ufw
    version: v0.2.2
```

Then `ansible-galaxy install -r requirements.yml`.

## Use

Run it with `become: true`. The rules are in place before ufw is turned on, so SSH stays reachable.

With `--check` on a server that does not have ufw yet, the role reports that it would be installed and skips the rest, which cannot be previewed without it.

```yaml
- hosts: servers
  become: true
  tasks:
    - ansible.builtin.include_role:
        name: lwojcik.debian_ufw
      vars:
        ufw_trusted_ips: [203.0.113.5]
        ufw_limit_tcp_ports: [22]
        ufw_logging: "off"
        ufw_block_metadata: true
    - ansible.builtin.include_role:
        name: lwojcik.debian_ufw
        tasks_from: allow
      vars:
        ufw_allow_name: web
        ufw_allow_rules:
          - {port: 80, proto: tcp}
          - {port: 443, proto: tcp}
```

| Entry point | What it does                                                                                              |
| ----------- | --------------------------------------------------------------------------------------------------------- |
| `main`      | Installs ufw, sets its policies and the lists of trusted IPs and ports, and turns it on.                  |
| `allow`     | Adds a named list of rules. Other playbooks can open their own ports, next to what needs them.            |

## Variables

| Variable                  | Default | Used by | What it does                                                                                                                                                        |
| ------------------------- | ------- | ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ufw_enabled`             | `true`  | all     | Set to `false` for servers that should not have ufw. The role then does nothing on them.                                                                            |
| `ufw_default_incoming`    | `deny`  | `main`  | ufw's policy for incoming traffic: `allow`, `deny` or `reject`.                                                                                                     |
| `ufw_default_outgoing`    | `allow` | `main`  | The same for outgoing traffic. With `deny`, only the outgoing ports below, DHCP and ICMP get out.                                                                   |
| `ufw_default_routed`      | `deny`  | `main`  | The same for forwarded traffic.                                                                                                                                     |
| `ufw_logging`             | `""`    | `main`  | `off`, `low`, `medium`, `high` or `full`. Empty keeps ufw's setting, `low`, which logs every blocked packet.                                                        |
| `ufw_keep_log_martians`   | `false` | `main`  | Stops ufw from setting `log_martians` to 0 at boot, over `/etc/sysctl.d/`. Applies from the next boot.                                                              |
| `ufw_trusted_ips`         | `[]`    | `main`  | Addresses or networks allowed on every port and never rate limited.                                                                                                 |
| `ufw_limit_tcp_ports`     | `[]`    | `main`  | TCP ports with ufw's rate limit, meant for SSH: an IP that opens 6 new connections within 30 seconds is blocked for the next 30.                                    |
| `ufw_allow_tcp_ports`     | `[]`    | `main`  | TCP ports open to everyone. A port may be a range such as `"8000:8100"`.                                                                                            |
| `ufw_allow_udp_ports`     | `[]`    | `main`  | UDP ports open to everyone.                                                                                                                                         |
| `ufw_allow_out_tcp_ports` | `[]`    | `main`  | Outgoing TCP ports, for `ufw_default_outgoing: deny`.                                                                                                               |
| `ufw_allow_out_udp_ports` | `[]`    | `main`  | Outgoing UDP ports, for `ufw_default_outgoing: deny`. DHCP (67 and 547) is added.                                                                                   |
| `ufw_block_metadata`      | `false` | `main`  | Blocks the provider's metadata service (169.254.169.254) for everyone except root, so a compromised app can't read cloud credentials or user data. DNS (port 53) to that address is still allowed, as some providers resolve names there. |
| `ufw_docker`              | `false` | `main`  | Makes ufw and Docker work together, see below. Run it before Docker is installed.                                                                                   |
| `ufw_comment_prefix`      | `ansible` | all     | Starts the comment of every rule the role adds (see Rules). Letters, digits, `_` and `-`. |
| `ufw_allow_name`          |         | `allow` | Required. Names a list, so it can be replaced or removed later. Letters, digits, `_` and `-`.                                                                       |
| `ufw_allow_rules`         |         | `allow` | Required. The rules: each has a `port` and/or `from_ip`, and optionally `proto` (`tcp` or `udp`), `direction` (`in` or `out`) and `rule` (`allow` or `limit`). `[]` removes the list. |

## Rules

Every rule the role adds has a comment such as `ansible:main:allow:in:tcp:443:-`, which is how it finds its own rules again. Rules you added by hand, without that comment, are never touched. Set `ufw_comment_prefix` to change the first word.

If you change the prefix on a server that has rules, the rules you still want get the new prefix. Rules that were no longer wanted are not removed: they keep the old prefix and are left alone, like rules you added by hand. Remove them with `ufw delete`.

Each list owns its rules: `main` the ones from its variables, and every `allow` list the ones it was given. Rules that are wanted and missing are added first, and rules that are no longer wanted are removed after, so a rule that stays is never absent for a moment.

Trusted IPs are put before all other rules, so they are allowed before the SSH rate limit sees them.

## Docker

Docker writes its own firewall rules, so ports it publishes skip ufw and anyone can reach them. With `ufw_docker: true`, the role adds rules in Docker's `DOCKER-USER` chain: containers can reach the network and each other, but new traffic from outside into a container is dropped.

Publish ports on `127.0.0.1` and put a reverse proxy on the host in front of them. Setting `ufw_docker` back to `false` empties the chain.

## License

MIT
