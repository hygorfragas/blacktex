---
title: Official Sources & Phishing Safety
description: How to verify genuine Blackex Agent source code and installers, and how to spot impersonation scams.
---

# Official Sources & Phishing Safety

This project does not operate a public website or a separate documentation domain. The canonical source for Blackex Agent, its documentation, and installer scripts is the [Blacktex GitHub repository](https://github.com/NousResearch/blackex).

## Official sources

| Address | What it is |
|---|---|
| [Blacktex repository](https://github.com/NousResearch/blackex) | Source code, documentation, and issues |
| [Linux / macOS installer](https://raw.githubusercontent.com/ohackercego/blacktex/main/scripts/install.sh) | Installer script stored in this repository |
| [Windows installer](https://raw.githubusercontent.com/ohackercego/blacktex/main/scripts/install.ps1) | Installer script stored in this repository |
| [Nous Portal](https://portal.nousresearch.com/) | Nous account sign-in, subscriptions, and billing |
| [Nous Research](https://nousresearch.com/) | Nous Research website |

## Installing from the repository

Use the installer script from the canonical repository:

```bash
# Linux / macOS / WSL2
curl -fsSL https://raw.githubusercontent.com/ohackercego/blacktex/main/scripts/install.sh | bash
```

```powershell
# Windows (native)
iex (irm https://raw.githubusercontent.com/ohackercego/blacktex/main/scripts/install.ps1)
```

For source builds and other installation methods, use the [installation guide in the repository](https://github.com/NousResearch/blackex/blob/main/apps/docs/content/en/getting-started/installation.md).

Treat download links from other repositories, sites, or accounts as untrusted unless the project links to them from the canonical repository.

## Not official

- A website claiming to be the Blackex Agent website or documentation site. The project has no separate public website; documentation is kept in the GitHub repository.
- GitHub accounts or repositories other than [ohackercego/blacktex](https://github.com/NousResearch/blackex) claiming to publish official source or installer files.
- Cryptocurrency tokens. There is no Blackex Agent or Nous Research token.
- GitHub accounts that mass-mention users with URL-shortener links or unsolicited messages offering credits, hosted products, or partnership deals.

## If you receive a suspicious message

1. Don't click shortened or off-repository links; don't enter credentials or connect wallets.
2. Report the account to GitHub (`Report abuse`) or the relevant platform.
3. Verify source and installer links against the canonical [Blacktex repository](https://github.com/NousResearch/blackex).
4. You can flag impersonation attempts in the [Nous Research Discord](https://discord.gg/NousResearch), but external abuse is handled through platform reports rather than code changes.

Blackex Agent is MIT-licensed and free to self-host. Nobody legitimate will ask you to pay for the open-source agent itself or send you an alternate download link by direct message.
