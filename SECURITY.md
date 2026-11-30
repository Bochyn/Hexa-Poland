# Security

Hexa Poland is a static site: plain files, no accounts, no forms and no server-side code. The packaged site ships a
strict Content-Security-Policy and loads nothing from other hosts. Problems can still exist, for example a way to make
the page show text or run code that a data file or a link should not be able to inject.

## Reporting a problem

Please do not open a public issue for a security problem.

- Use **Report a vulnerability** on the repository's Security tab (GitHub private vulnerability reporting), or
- write to the maintainer through [mateuszbochynski.com/pl/contact](https://mateuszbochynski.com/pl/contact).

Say what you found, where (a file, a link or an address that shows it) and how to reproduce it. The maintainer reads
every report and answers as soon as possible. If you wish, you are credited when the fix is released.

## Scope

In scope: the code in this repository and the site built from it.

Out of scope: the publishers' own services that the pipeline downloads from, and automated scanning that puts load on
them. The pipeline is written to make one polite request at a time; please test the same way.

## Supported version

Only the latest release, the head of `main`, is supported.
