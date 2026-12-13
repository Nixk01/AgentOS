# Security policy

AgentOS enforces access rules on the context it prepares, so bypasses of its policy engine are
treated as security issues.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's private vulnerability reporting for this
repository (Security tab, "Report a vulnerability"). Include a minimal policy, source and query
that reproduce the problem, and the version.

Maintainers should enable private vulnerability reporting in the repository settings before the
first release and add a contact here if they prefer another channel.

## Scope

In scope: a denied item (by source, label, pattern or age) reaching `ContextResult.context`; a
policy being silently ignored or widened; fail-open behavior on errors or malformed policies;
a source being able to relabel items to evade source rules.

Out of scope: content your application adds to the prompt outside AgentOS; secrets that no
configured pattern or label identifies (`SECRET_PATTERNS` is best-effort); denial of service by a
source that returns huge result sets; tokenizer estimate error.

## Supported versions

Only the latest 0.x release receives fixes while the project is in alpha.
