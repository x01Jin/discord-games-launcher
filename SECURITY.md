# Security Policy

## Supported versions

Only the latest release on the `main` branch gets security fixes. Older releases are not patched.

| Version | Supported |
| --- | --- |
| Latest (`3.7.x` / `main`) | Yes |
| Older releases | No |

## Reporting a vulnerability

Do not open a public issue for a security bug. Report it privately through [GitHub Security Advisories](https://github.com/x01Jin/discord-games-launcher/security/advisories/new).

Include:

- A short description of what goes wrong and what it affects.
- Steps to reproduce it, or a small proof of concept.
- Your Windows version and app version (`v3.x.x`).

You should get an acknowledgement within a few days. Once a fix is ready and released, we can publish an advisory together and credit you if you want.

## Scope and known boundaries

- **Auto-updates** only download binaries over HTTPS from GitHub release hosts and verify SHA-256 checksums before swapping `dcgl.exe`.
- **Local Discord endpoint**: When the optional launch patch is turned on, Discord listens on `127.0.0.1` (`--remote-debugging-port=9223`). Any process running under the same Windows user account can reach loopback ports. If you do not want that port open, leave the launch patch off and use Dummy exe mode instead.
- **Discord account rules**: Discord enforces against quest automation and can restrict quest access on accounts. That is a platform policy risk, not a security vulnerability in this repo.
