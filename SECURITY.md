# Security policy

## Reporting a vulnerability

Please do not report exploitable vulnerabilities in a public issue. Use GitHub's
private vulnerability reporting feature for this repository. Include affected
versions, a concise impact description, and reproduction details that do not
expose real secrets or third-party data.

## Security expectations

ForgeCode can read source files and apply model-generated patches to a target
repository. Review the diff before using it on valuable code, keep provider
credentials out of source control, and use an isolated worktree for uncommitted
changes. The browser interface is intended for loopback use only.
