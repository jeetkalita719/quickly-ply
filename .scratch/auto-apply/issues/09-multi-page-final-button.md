# 09: Multi-page forms and the final-button rule

**What to build:** The agent can fill forms that span several pages. During Filling it may click Next, Continue or Save to reach later pages. Any button that is, or might be, the final one is never pressed outside Submitting. Reviews show one screenshot per page as an album. Replay at submit time walks the same pages.

**Blocked by:** 03

**Status:** ready-for-agent

- [x] A three-page fixture produces one Fill Plan covering all pages and a review with a three-screenshot album.
- [x] During Filling, the agent never clicks a button labelled like Submit, Apply, Send or Finish, or a button it can't confidently classify. The fixture records any such click as a failure.
- [x] Approval replays across all pages and the fixture receives every value.
- [x] The known non-final controls in the spec's final-button rule may be pressed during Filling: dropdown triggers, upload helpers, "Save and Continue", error summaries, navigation menus, and the job page's Apply / Apply Manually. A fixture carrying each one is filled without any of them being recorded as a final click.

## Comments

**Implemented (2026-12-06).** Every criterion is covered in `tests/test_multi_page.py`, driven through the in-memory chat. Notes for review and later tickets:

- **Walking pages.** Form work fills a page, takes a screenshot of it, then presses its Next, Continue or "Save and Continue" button and waits for the page to go. A page has gone when none of the fields read from it is visible any more and the page text has changed. The last page is the first one without such a button. If a page won't go, for example because it says a field needs an answer, the Application is Blocked with "the form wouldn't go past page N". Forms are capped at 20 pages.
- **Planning a page at a time.** Each page with fields gets its own Fill Plan builder call. The text of every page so far goes along, so tailoring sees the job description from page 1. Each page's plan is merged into one Fill Plan, and fields and entries carry a `page` number. A Missing Answer stops the fill on its page. Once answered, `fill_application(..., planned)` replays the pages already planned and plans only the ones after. This replaces `fill_answered`.
- **Replay** walks the same pages and verifies each page's fields before pressing Next. It presses the final button only on the last page. If the Fill Plan has entries for a page the form no longer reaches, the Application is Blocked before anything is sent.
- **The final-button rule.** During Filling, Form work presses only three kinds of control:
  - a dropdown's own trigger, identified as a dropdown field;
  - `_NEXT` buttons, matched on the whole label, so "Continue and submit" doesn't count;
  - a job page's Apply links.

  Anything else is never pressed, so a final-looking or unclassifiable button can't be. Upload helpers, error summaries and navigation menus are allowed but never needed, so they're left alone.
- **Apply / Apply Manually** are still followed only as links, never as buttons, keeping ticket 22's protection against one-click Apply buttons. Up to three Apply links are followed in a row while the page has no fields, which covers Workday's job page → Apply → Apply Manually. This happens only on the first page a fill opens: a later page's Apply may be the final button.
- **Extraction** now clears the tags left by an earlier read. A file input still counts while hidden behind its upload widget, but not when what hides it hides other controls too, as a hidden page does. So on a single-document multi-page form, a resume field on a hidden page isn't read, or tailored, as part of page 1.
- **A page that redraws itself** to show an error has new elements, so it can look like a new page. If the page reached after Next has exactly the same field labels as the one just left, the form didn't move on: the Application is Blocked rather than planned twice.
- **Album.** `Outgoing.photo` became `photos`. The Telegram adapter sends one photo as before. Several go out via `sendMediaGroup` in albums of up to 10, falling back to documents if Telegram refuses the photos, and the text with its buttons follows. The tracker keeps one screenshot file per page, in a new `screenshot_files` column. Rows written before this ticket fall back to their single `screenshot_file`.
- **Not covered:** a CAPTCHA in front of a later page pauses the fill and resumes on that page, but no fixture exercises it.

**Review (2026-12-06).** The Standards review found no breaches of documented standards. The Spec review found no path that presses a final button before Submitting. The fixes are noted above: the file-input rule and redrawn pages. Left open:

- The non-final upload helpers, error summary and ☰ menu are carried by the fixture but never pressed. The rule allows pressing them, and no form so far has needed it, so the test proves only that they're no obstacle.
- A Next or Continue made as a link, not a button, isn't pressed. That form is treated as ending on that page, which fails safe: replay finds no final button, or a shorter plan.
- After a CAPTCHA at submit, only the last page is verified again, since the earlier pages are gone by then. Each was verified before Next took the form past it.
- If a form gains pages after review, replay walks them with no entries. Ticket 10 (form changed) should catch unplanned pages and fields.
- Judgement calls not taken: merging the fill and replay page walks, which differ in planning versus verifying, and a type for a field's page and label.

**Done (2026-12-06).** All acceptance criteria are met. Merged into `main` (#11).
