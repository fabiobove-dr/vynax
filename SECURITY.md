# Security policy

## Supported versions

Vynax is pre-alpha. Until `v1.0.0`, only the latest release and the `develop`
branch receive fixes.

| Version | Supported |
|---|---|
| `develop` | ✅ |
| Latest `v0.x.y` release | ✅ |
| Everything else | ❌ |

Vulnerabilities inherited from AutoDock Vina should also be reported to
[forlilab/AutoDock-Vina](https://github.com/forlilab/AutoDock-Vina), so that
upstream users are protected too. Tell us if you have done so, and we will
coordinate rather than disclose ahead of them.

## Reporting a vulnerability

**Do not open a public issue.**

Use [GitHub private vulnerability reporting](https://github.com/fabiobove-dr/vynax/security/advisories/new),
which is enabled on this repository.

Please include:

- What the issue is and why it matters.
- Affected version, commit or branch.
- Reproduction steps, and an input file if the bug is triggered by one.
- Your assessment of the impact.

**Response targets**

| | |
|---|---|
| Acknowledgement | 72 hours |
| Initial assessment | 7 days |
| Fix or mitigation plan | 30 days |

We will keep you informed, credit you in the advisory unless you prefer
otherwise, and coordinate the disclosure date with you.

## Scope

Vynax is a scientific computing tool that parses untrusted structure files and
runs long computations. In practice the realistic threat is a malformed or
malicious input file.

**In scope**

- Memory-safety bugs reachable from file parsing — PDBQT, map files,
  configuration files, SDF.
- Out-of-bounds reads or writes, use-after-free, integer overflow leading to a
  bad allocation.
- Path traversal or arbitrary file write through output path handling.
- Command injection in the benchmark framework's engine adapters.
- Dependency vulnerabilities that are actually reachable from Vynax.
- Supply-chain issues in the release pipeline: a tampered artifact, a wrong
  checksum, a missing or incorrect SBOM.

**Out of scope**

- A docking result being scientifically wrong. That is a bug — a serious one —
  but it belongs in the issue tracker with the `bug` label, not here.
- Resource exhaustion from an input the user chose to run. Docking is
  deliberately expensive; a large box and a high exhaustiveness consuming a lot
  of CPU and memory is the program working.
- Vulnerabilities in reference engines that Vynax only invokes as external
  processes. Report those to their maintainers.
- Issues that require an attacker to already have the ability to run arbitrary
  code as the user.

## Hardening

If you run Vynax on input you did not create:

- Run it as an unprivileged user, in a container or sandbox.
- Keep input files in a directory separate from anything you care about.
- Use absolute output paths you control, rather than paths derived from input
  file contents.

The benchmark framework runs external executables by design. Only point it at
engine binaries you trust. Full performance benchmarks are run on dedicated,
isolated runners, never on infrastructure that holds anything private — see
`AGENTS.md`.

## Supply chain

Every release carries SHA-256 checksums and an SBOM. Dependency licences and
versions are checked in CI on every pull request. Dependabot is enabled.

If a published artifact's checksum does not match the one in the release notes,
treat it as a security report and tell us privately.
