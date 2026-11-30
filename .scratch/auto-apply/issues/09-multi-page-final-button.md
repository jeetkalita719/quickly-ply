# 09: Multi-page forms and the final-button rule

**What to build:** The agent can fill forms that span several pages. During Filling it may click Next, Continue or Save to reach later pages. Any button that is, or might be, the final one is never pressed outside Submitting. Reviews show one screenshot per page as an album. Replay at submit time walks the same pages.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] A three-page fixture produces one Fill Plan covering all pages and a review with a three-screenshot album.
- [ ] During Filling, the agent never clicks a button labelled like Submit, Apply, Send or Finish, or a button it can't confidently classify. The fixture records any such click as a failure.
- [ ] Approval replays across all pages and the fixture receives every value.
- [ ] The known non-final controls in the spec's final-button rule may be pressed during Filling: dropdown triggers, upload helpers, "Save and Continue", error summaries, navigation menus, and the job page's Apply / Apply Manually. A fixture carrying each one is filled without any of them being recorded as a final click.
