# 06: Careers pages with several roles

**What to build:** Sometimes a Lead's link leads to a careers page or job board listing several roles rather than to a form. In that case the agent asks the user which role or roles they want, as buttons. Each role picked becomes its own Lead with its own role-specific Apply URL. The listing page itself never becomes an Application.

**Blocked by:** 05

**Status:** ready-for-agent

- [ ] A listing fixture produces a chat message with one button per role and no Application for the listing itself.
- [ ] Picking two roles creates two Leads and two Applications, each with its role's Apply URL.
- [ ] Picked roles are subject to the normal dedup rules.
