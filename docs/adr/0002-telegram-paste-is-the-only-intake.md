# Leads arrive only by pasting into a private Telegram bot

Leads come from a WhatsApp channel, but the agent never touches WhatsApp: unofficial WhatsApp automation risks a ban on the user's number, and the official Business API needs a separate number, Meta verification and templates. Instead the user copies posts from WhatsApp and pastes them into a private Telegram bot that answers only their user ID; the same bot carries reviews, approvals and handoffs. Chat exports were tried on paper and dropped because each export repeats the whole history.

## Considered Options

- Reading the WhatsApp channel automatically: rejected for ban risk, and because choosing jobs stays the user's job anyway.
- A WhatsApp Business API bot: rejected for cost and setup overhead for a one-user tool.
- LinkedIn and Naukri: out of scope entirely; both ban automation.
