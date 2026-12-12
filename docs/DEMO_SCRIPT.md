# Demo Video Script — 5 to 10 minutes

**Target length:** ~7:50. Record at 1280×720 or higher. Use a clean database
(`rm guidance.db && python app.py`) so the first request you file is G-0001.

---

## Before you hit record (2 minutes of prep)

1. Start the app: `python app.py`
2. Open two browser windows side by side or in two tabs:
   - Tab A: student account (`student@guidance.edu` / `student123`)
   - Tab B: counselor account (`counselor@guidance.edu` / `counselor123`)
3. Increase browser zoom to about 125% so text is readable in the video.
4. Close other tabs and notifications.
5. Say the section and names once at the start — the rubric requires identification.

---

## Scene 1 — Problem and intro (0:00 – 0:45)

**On screen:** the sign-in page with the loading screen visible on first load.

**Say:**

> "This is the Student Guidance Services Management System. A guidance office handles three
> kinds of work through one counter: counseling, referrals, and documents. Today they share
> one logbook, so a student in crisis can wait behind a routine certificate request.
> Our system fixes three things: it triages every request automatically, it finds any record
> instantly, and it tells students when their status changes."

**Point at:** the Guidance notices panel on the left of the login screen.

> "Even before signing in, students see office hours and the urgent-help notice."

---

## Scene 2 — Loading screen and sign-in (0:45 – 1:15)

**Do:** reload the login page, let the loader play, sign in as the student.

**Say:**

> "The loading screen is bounded: it fades by itself and never traps the user — four seconds
> maximum, or instantly if the page is already cached."

---

## Scene 3 — Student submits a routine request (1:15 – 2:15)

**Do:** choose **Good Moral Certificate**, type a concern, set days to deadline `7`, leave the
boxes unticked, submit.

**Say:**

> "The student picks a service and describes the concern. Notice the student does **not**
> choose a priority — the system derives it. This request has a seven-day deadline, so the
> triage tree classifies it as Routine and puts it in the FIFO lane."

**Point at:** the green confirmation and the new row in **My requests** with queue number
`G-0001`.

---

## Scene 4 — Student submits a crisis request (2:15 – 2:50)

**Do:** choose **Counseling Appointment**, tick **Urgent / safety concern**, submit.

**Say:**

> "Now a crisis request. One checkbox changes the path through the decision tree: it becomes
> Urgent, priority one, and it goes to the counselor-immediate lane — even though it was
> filed second."

**Point at:** the priority pill and queue number `G-0002`.

---

## Scene 5 — Counselor works the queue (2:50 – 4:15)

**Do:** switch to the counselor tab, refresh, then click **Queue** in the sidebar. Point at
the Overview numbers, the 14-day trend, and the priority donut, then open **Queue**.

**Say:**

> "On the staff side, the priority lane is a binary min-heap; the routine lane is a linked
> FIFO queue. The KPI cards read from the same records — there is one source of truth."

**Do:** press **Call next**.

**Say:**

> "Call next drains the heap first. It serves G-0002, the crisis request, even though G-0001
> arrived earlier. That is the whole point of the structure."

**Do:** open the row, press **Schedule** in the drawer, then **Complete**. For a crisis
row, show that **Complete** is refused until the risk assessment and supervisor sign-off
are recorded.

**Say:**

> "Each row only offers actions valid for its current state. Schedule sets tomorrow at nine,
> and Complete closes it. Every action writes an audit entry."

---

## Scene 6 — The student sees it live (4:15 – 5:00)

**Do:** switch back to the student tab. Do **not** reload. Wait for the bell badge or point at
the ticker.

**Say:**

> "The student never reloads. The notification bar polls every five seconds, so the banner
> and the bell update by themselves. The request also moved to Completed in the table."

**Do:** click the bell to open the panel.

**Say:**

> "Every transition produced a separate message: received, being reviewed, schedule
> confirmed, completed."

---

## Scene 7 — Lookup and the hash table (5:00 – 6:00)

**Do:** open **Requests**, search by reference `GR-2026-0002`, then by queue `G-0002`, then
by student ID. Press `Ctrl/Cmd + K` and jump to a request from the palette.

**Say:**

> "Search accepts any identifier. Each one is a key in a hash table, so lookup is O(1)."

**Do:** open **Insights** in the sidebar and point at the hash table panel, then open
**Casework** and scroll the drawer to the confidential notes, safety plan, and payment
ledger. Finish by signing in as the demo guardian to show the same student's appointments
and released documents — with no notes or messages on that page.

**Say:**

> "The console shows the structure live: capacity, records indexed, longest chain, and load
> factor. When the table passes 0.75 load, it doubles and rehashes — and the numbers here
> change immediately."

---

## Scene 8 — Benchmark (6:00 – 6:40)

**Do:** press **Run DSA benchmark**.

**Say:**

> "This compares three real strategies on the live records. Hash lookup stays flat as the
> data grows; the linear scan grows with it. At 2,000 records the gap is more than twenty
> times. The documentation has the full table and the method — CPU time, median of five
> rounds."

---

## Scene 9 — Tests and close (6:40 – 7:15)

**Do:** switch to a terminal and run:

```bash
python tests/test_dsa_core.py
python tests/test_decision_tree.py
python tests/test_api.py
python tests/test_flows.py
```

**Say:**

> "Ninety automated tests plus twenty-nine live HTTP checks, all passing, all on a
> throwaway database. That is how we know the flow survives a reload: the state lives in
> SQLite, not in the page."

**Close:**

> "Three structures — a FIFO queue, a hash table, and a binary min-heap — plus a decision
> tree, merge sort, and binary search. Thank you."

---

## Scene 10 — Student sign up (7:15 – 7:50)

**Do:** sign out, open `/signup`, fill in a new student (name, email, student ID
`2026-9101` — type only the eight digits, the dash is added for you —, program, year level,
password), submit.

**Say:**

> "Students can register themselves. The server checks the email, the student ID, the
> program, and the password, and it always creates a student — never an admin. The ID field
> uses the phone keypad and inserts the dash automatically, so nobody gets stuck on a
> keyboard that has no hyphen."

**Point at:** the red field-level errors when a rule fails, then the green welcome message
and the student's own empty dashboard.

---

## Recording checklist

- [ ] Section and names said aloud in Scene 1
- [ ] Both a routine and a crisis request shown
- [ ] Call next serves the crisis first (the key DSA moment)
- [ ] Student tab never reloaded in Scene 6
- [ ] Search by all three identifiers
- [ ] Benchmark numbers visible
- [ ] Test output shown
- [ ] Video length between 5:00 and 10:00
- [ ] Uploaded as unlisted/public link, or submitted as a file
