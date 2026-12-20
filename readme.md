# Adventure Guild: a booking management web app

A web app for running bookable sessions with limited places. One manager creates the activities and puts them on a weekly calendar, and users browse the calendar, book places, and change or cancel their bookings. The theme is a fantasy guild, so activities are "quests", users are "adventurers" and the manager is the "Guild Master", but underneath it's a booking system.

**[Try it live](https://mehranyom.pythonanywhere.com/)** (test accounts are [below](#test-accounts))

![Homepage with the weekly program and filters](docs/home.jpg)
![Guild Master dashboard with reserved places per role](docs/dashboard.jpg)

## What it does

Adventurers can:

- filter the weekly program by day, type, difficulty, and how many places are still free in each role
- book up to 2 places in a session, and up to 3 places in a week
- change or cancel a booking until 8 hours before the session starts

The Guild Master can:

- create quests and schedule sessions for them
- see how many places are reserved in each session, split by role
- edit or cancel a session, as long as nobody has booked it yet

The server checks every booking. It refuses one if the role is full, if the weekly limit is reached, or if the session overlaps with another one the user has joined. It also won't let two sessions use the same location at the same time. If two people go for the last places at the same moment, only one of them gets in, because the check and the save happen in one database transaction.

## The database

The data is in SQLite, in four tables:

| Table | What a row is | Linked to |
| --- | --- | --- |
| `users` | an account, either Adventurer or Guild Master | |
| `quests` | an activity, with its duration, type and difficulty | |
| `sessions` | a quest scheduled on a day, at a time and place | `quests` |
| `participations` | a booking: role and number of places | `sessions`, `users` |

I wrote the SQL by hand, without an ORM. All of it is in [`db.py`](db.py). Free places are never stored. They're calculated from the bookings each time, so the two can't disagree.

For example, this is the part of the homepage query that keeps only sessions with enough free places in a role. It subtracts the places already booked from the role's capacity:

```sql
SELECT sessions.SId, sessions.day, sessions.start_time, sessions.location,
       quests.title, quests.quest_type, quests.difficulty, quests.duration
FROM sessions
JOIN quests ON sessions.QId = quests.QId
WHERE ? - (
    SELECT COALESCE(SUM(places_reserved), 0)
    FROM participations
    WHERE participations.SId = sessions.SId
      AND participations.party_role = ?
) >= ?
```

The Guild Master's dashboard gets its numbers from one query as well. It joins quests, sessions and bookings, and adds up the places per role. It uses left joins, so quests with no sessions and sessions with no bookings still show up.

## Built with

Python and Flask, SQLite, Jinja templates and Bootstrap. Passwords are stored as hashes, and forms are protected against CSRF.

## Run it locally

```bash
git clone https://github.com/mehranyom/guild-booking-app.git
cd guild-booking-app
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5001. The repository includes a database with sample data.

The tests cover the booking rules and use their own temporary database:

```bash
python -m unittest -v
```

## Test accounts

All accounts use the password `123698745Kc`.

| Username | Role | Bookings in the sample data |
| --- | --- | --- |
| `juan` | Guild Master | |
| `mia_wallace` | Adventurer | 3 places, so the weekly limit is reached |
| `pablo` | Adventurer | 3 places |
| `satoshi` | Adventurer | 3 places |
| `icarus` | Adventurer | 2 places |
| `vincent_v`, `stefano_gm` | Adventurer | none |

These accounts are shared, so their profiles can't be edited. Register your own account to try that page.

The app runs in a made-up week where it's always Monday, 11:00. That makes the time rules easy to try:

- **8-hour rule:** log in as `mia_wallace` and open the profile page. The two Monday bookings are locked, and the Sunday one can still be changed.
- **Weekly limit:** still as `mia_wallace`, try to book any other upcoming session.
- **Full role:** as `vincent_v`, open the Friday 10:00 session. Both Healer places are taken, so the role is greyed out.
- **Overlap:** as `vincent_v`, book one place on Thursday at 19:30, then try the Thursday 20:00 session.
- **Locked session:** as `juan`, try to edit the Monday 15:00 session, which already has bookings. Then edit Tuesday 09:00, which has none.

## About

I built this as the exam project for Introduction to Web Applications, during my Computer Engineering degree at Politecnico di Torino.
