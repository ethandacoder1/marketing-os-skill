# Roadmap

Not built, in rough order. Issues and pull requests are welcome.

- **Read-only analytics connections** (Search Console, product analytics). Today you hand it an export, or let it read a page you have open.
- **Posting for you.** A Buffer adapter exists and is tested against fakes, but it is not switched on. It needs a place to keep the credential that
  the agent cannot read. See [SECURITY.md](../SECURITY.md).
- **An off-machine backup.** Backups are made and test-restored daily, on the same computer.
- **A fixed set of AI-search questions**, asked the same way each month.
- **Paid AI images and clips, and ads.** These spend money, so they need a budget and a review of their own.

Known gaps: provider prices in `config/provider_prices.json` are placeholders, so every paid call is refused. That is deliberate.
