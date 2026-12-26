# Policies (enforced in mos/, explained here)

| Automatic | Owner signature required |
| --- | --- |
| Read permitted analytics and public pages | Publish or schedule public content |
| Local drafts, renders, audits | Email, DM, reply, follow-up |
| Local branch and tests | External PR, merge, deployment |
| Analyze results, propose experiments | Live tracking or experiment changes |
| Spend inside a reservation | New paid service, ad spend, cap increase |
| Store local evidence and reports | Upload confidential or public files |

- **Approval** covers one exact payload, account, schedule and set of asset hashes, and expires in 72 hours. Any change voids it.
- **Budget:** $25/month across all businesses is a code constant. Alert at 70%, generation pauses at 90%, hard stop at 100%.
  A reservation stays held until a receipt settles it. No automatic upgrade, no paid fallback.
- **Outreach:** published role contacts only, one signature per email. US law (CAN-SPAM) covers business email too: honest sender and subject,
  a real postal address, a working opt-out. Other countries may need consent first. No SMS without consent.
- **Claims:** a number, crowd, superlative, promise, health effect, deadline or endorsement passes only as a proven claim, quoted from its source. The project's own
  website cannot prove its own popularity, and the owner's word cannot prove a health effect or an endorsement.
- **Content:** disclose AI use where required (`config/platforms.json`; Instagram asks for its label on realistic AI voices). Rights manifest for every asset. No fake reviews, endorsements or engagement.
  Extra care with minors and student data.
- **Kill switch:** `kill <business|global> "<reason>"` cancels everything staged or approved. Resuming needs an owner-signed `policy.resume`.
- **Ads:** off. Not built.
