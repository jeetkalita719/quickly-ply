# 10: Form changed at submit, so re-review

**What to build:** At replay time, the form may no longer match the approved Fill Plan: fields may have been added, removed or relabelled, or have different options. When that happens, the agent does not submit. It rebuilds the Fill Plan and sends a fresh review showing what changed, returning the Application to Awaiting Review. If the rebuild itself is Blocked, the Application goes to Needs Me.

**Blocked by:** 03

**Status:** ready-for-agent

- [ ] A fixture that changes its fields between visits causes Submitting → Awaiting Review, with a review listing the differences. Nothing is submitted.
- [ ] Approving the new review submits the rebuilt Fill Plan.
- [ ] A fixture that breaks on the second visit causes Submitting → Needs Me.
