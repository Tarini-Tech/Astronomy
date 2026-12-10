# Security policy

Please report vulnerabilities **privately**, through GitHub's
[private vulnerability reporting](https://github.com/Tarini-Tech/Astronomy/security/advisories/new),
not in a public issue.

Include what you found, how to reproduce it and what an attacker could do
with it. We acknowledge reports within 5 working days and keep you updated
until a fix is released.

In scope: this package, the HTTP service in `server/`, its container image,
and the build and deploy workflows. The deployed service is private (every
request needs an authorised Google identity token), so please do not run
load or denial-of-service tests against it.
