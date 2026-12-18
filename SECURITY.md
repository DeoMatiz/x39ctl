# Security policy

## Supported versions

The project is in alpha; only the latest release receives fixes.

## Reporting a vulnerability

Please open a private security advisory on GitHub
(`Security` → `Advisories` → `Report a vulnerability`) instead of a public issue.
Include the version, operating system and a minimal reproduction.

## Hardware risk

`x39ctl` writes to the mouse's configuration memory. A wrong value can change or disable a
button, DPI stage or lighting effect until it is restored. The library mitigates this with:

- automatic timestamped backups before writes;
- read-back verification of every write;
- a `--dry-run` mode that logs writes without sending them;
- address validation and a small, explicit protocol surface.

Keep a known-good preset (`x39ctl preset save good.json`) and avoid experimenting with
unknown registers. The authors are not responsible for damage to hardware or lost settings.

## Scope

Reports about the HID protocol, malformed responses, stale reads, permission handling and
the CLI are in scope. Vulnerabilities in third-party dependencies should be reported upstream.