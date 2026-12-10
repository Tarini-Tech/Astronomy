# Contributing

This project is **open source, not open contribution**.

The code is public under the AGPL so anyone can read, run, study, fork and
modify it. Changes to *this* repository are made by the maintainers only,
because its output is what our production services compute. That is why:

- Pull requests from outside the Tarini-Tech organisation are not merged. You
  are welcome to open an issue describing a bug or a wrong result, ideally with
  the inputs, what you got and what you expected, and a reference (an
  almanac, an ephemeris). If we agree, we make the change ourselves.
- Workflows on pull requests from forks run only after a maintainer approves
  them, with a read-only token and no secrets.
- Everything that reaches `main` goes through a pull request with passing
  tests, and every deploy is approved by a maintainer.

You are free to fork and change the code under the terms of the
[LICENSE](LICENSE). If you run a modified version as a network service, the
AGPL requires you to offer its users your modified source.

Security issues: see [SECURITY.md](SECURITY.md), not the issue tracker.
