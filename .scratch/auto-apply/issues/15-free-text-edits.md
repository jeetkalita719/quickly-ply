# 15: Free-text edits

**What to build:** On a review, the user can reply in plain words ("change notice period to 30 days", "put the LangGraph project back") instead of tapping Submit or Skip. The agent:
1. turns the reply into a structured change set against the current Fill Plan and Tailored Resume;
2. makes a new Fill Plan version;
3. sends a fresh review showing old → new for each change.

An ambiguous instruction gets a clarifying question instead of a guess. Approving always applies to the version the user was last shown.

**Blocked by:** 11

**Status:** ready-for-agent

- [ ] A field edit produces a new review showing the old and new value, and a new Fill Plan version is stored.
- [ ] A resume edit produces a new PDF and change list in the new review.
- [ ] A scripted ambiguous instruction produces a clarifying question and no change.
- [ ] A scripted edit that touches the wrong field is visible as such in the old → new list.
- [ ] Tapping Submit on an older review after an edit submits nothing and points the user to the latest version.
