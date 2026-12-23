"""Shared rules for programs that run under sandbox-exec."""

# Any program can ask macOS for the arguments and environment of another one of
# the same user. The two calls behind it are covered by different rules, and both
# are needed. Place this after every allow rule, since the last match wins.
PRIVATE_PROCESSES = (
    '(deny sysctl-read (sysctl-name-prefix "kern.proc"))'
    "(deny process-info*)(allow process-info* (target same-sandbox))"
)
