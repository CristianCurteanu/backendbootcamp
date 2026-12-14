---
title: "Time and Durations"
linkTitle: "Time and Durations"
description: "Work with time.Time and time.Duration correctly: formats, parsing, time zones, daylight saving, monotonic clocks, comparisons and injectable clocks for tests."
weight: 3
---

{{< part "concept" "Time is full of traps" >}}

The `time` package has two central types:
- **`time.Duration`** is an `int64` count of **nanoseconds**, printed in a readable form (`1h30m`, `250ms`). Build one with constants: `5 * time.Second`. Never multiply two durations by mistake: `time.Second * time.Second` compiles and means nothing.
- **`time.Time`** is an **instant** with a **location** (time zone) and, when it came from `time.Now()`, a **monotonic clock reading** used for `Sub`, `Since` and `Until`, so that measuring elapsed time is immune to clock changes.

Rules that prevent most bugs:
- **Store and transmit time in UTC** (`time.Now().UTC()`), as RFC 3339 text or as a Unix timestamp. Convert to a local zone only for display.
- **Compare with `Before`, `After` and `Equal`**, never `==`, because `==` also compares the location and monotonic reading.
- **Formats use a reference time**, not letters: the layout is how `Mon Jan 2 15:04:05 MST 2006` would look, so `2006-01-02` is year-month-day. Use the constants `time.RFC3339`, `time.DateOnly`, `time.DateTime`.
- **`Add(d)`** adds an exact duration. **`AddDate(y, m, d)`** adds calendar units, which depends on the zone (days are not always 24 hours). `AddDate` **normalizes** overflow: January 31 plus one month is not February 31.
- **Time zones** come from the system database (`time.LoadLocation("Europe/Berlin")`). A zone name is not an offset. The offset changes with daylight saving time. Import `time/tzdata` to **embed** the database in the binary, for minimal containers that have none.

{{< part "code" "Durations, formats, zones and daylight saving time" >}}

```go {output=auto}
package main

import (
	"fmt"
	"time"
	_ "time/tzdata" // embeds the zone database, so the example runs on any machine
)

func main() {
	d := 90*time.Minute + 30*time.Second
	fmt.Println(d, "|", d.Hours(), "hours |", d.Round(time.Hour), "|", d.Truncate(time.Hour), "|", time.Duration(1500)*time.Microsecond)

	parsed, err := time.ParseDuration("2h45m30.5s")
	fmt.Println(parsed, parsed.Seconds(), err)
	_, err = time.ParseDuration("3 days")
	fmt.Println("no days unit:", err)

	t := time.Date(2025, time.March, 9, 14, 5, 9, 0, time.UTC)
	fmt.Println(t.Format(time.RFC3339), "|", t.Format("Mon, 02 Jan 2006 15:04"), "|", t.Format(time.DateOnly), "|", t.Weekday(), t.YearDay())
	fmt.Println(t.Unix(), t.UnixMilli(), time.Unix(1741529109, 0).UTC().Equal(t))

	fromText, err := time.Parse(time.RFC3339, "2025-03-09T14:05:09+02:00")
	fmt.Println(fromText, "| in UTC:", fromText.UTC(), err)
	_, err = time.Parse("2006-01-02", "09/03/2025")
	fmt.Println("wrong layout:", err)

	newYork, _ := time.LoadLocation("America/New_York")
	before := time.Date(2025, time.March, 8, 12, 0, 0, 0, newYork)
	fmt.Println("24 hours later: ", before.Add(24*time.Hour).Format("Mon 15:04 MST"))
	fmt.Println("one day later:  ", before.AddDate(0, 0, 1).Format("Mon 15:04 MST"), "(the clocks changed that night)")
	fmt.Println("same instant in Tokyo:", before.In(time.FixedZone("JST", 9*3600)).Format("Mon 15:04 MST"))

	jan31 := time.Date(2025, time.January, 31, 0, 0, 0, 0, time.UTC)
	fmt.Println("Jan 31 + 1 month =", jan31.AddDate(0, 1, 0).Format(time.DateOnly))
	fmt.Println("last day of December:", time.Date(2025, 12, 1, 0, 0, 0, 0, time.UTC).AddDate(0, 1, -1).Format(time.DateOnly))

	a := time.Date(2025, 1, 1, 12, 0, 0, 0, time.UTC)
	b := a.In(newYork)
	fmt.Println("== says", a == b, "| Equal says", a.Equal(b), "| Before:", a.Before(a.Add(time.Nanosecond)))
	fmt.Println("difference:", a.Sub(a.AddDate(0, 0, -3)), "|", a.Truncate(24*time.Hour).Equal(a.Add(-12*time.Hour)))

	start := time.Now()
	time.Sleep(20 * time.Millisecond)
	elapsed := time.Since(start)
	fmt.Println("elapsed time is measured with the monotonic clock:", elapsed >= 20*time.Millisecond && elapsed < time.Second)

	var zero time.Time
	fmt.Println("zero time:", zero.IsZero(), zero.Format(time.RFC3339))
}
```

```text {filename="Output"}
1h30m30s | 1.5083333333333333 hours | 2h0m0s | 1h0m0s | 1.5ms
2h45m30.5s 9930.5 <nil>
no days unit: time: unknown unit " days" in duration "3 days"
2025-03-09T14:05:09Z | Sun, 09 Mar 2025 14:05 | 2025-03-09 | Sunday 68
1741529109 1741529109000 true
2025-03-09 14:05:09 +0200 EET | in UTC: 2025-03-09 12:05:09 +0000 UTC <nil>
wrong layout: parsing time "09/03/2025" as "2006-01-02": cannot parse "09/03/2025" as "2006"
24 hours later:  Sun 13:00 EDT
one day later:   Sun 12:00 EDT (the clocks changed that night)
same instant in Tokyo: Sun 02:00 JST
Jan 31 + 1 month = 2025-03-03
last day of December: 2025-12-31
== says false | Equal says true | Before: true
difference: 72h0m0s | true
elapsed time is measured with the monotonic clock: true
zero time: true 0001-01-01T00:00:00Z
```

Read the results:
- `d.Round` and `d.Truncate` work on durations. `ParseDuration` knows `ns`, `us`, `ms`, `s`, `m` and `h`, and **no days**, because a day is not always 24 hours.
- The layout `2006-01-02` is the reference date written in the target form. A wrong layout gives an error that points to the first mismatch.
- On the night of March 8 to 9, 2025, New York skipped an hour. `Add(24*time.Hour)` moved 24 real hours and landed at 13:00 on Sunday, and `AddDate(0, 0, 1)` kept the same wall clock time, 12:00.
- **Jan 31 plus one month** became March 3, because February 31 was normalized. To find the end of a month, use day 0 of the next month, or `AddDate(0, 1, -1)` from the first.
- `==` on two times for the same instant in different zones was `false`, and `Equal` was `true`.

{{< part "ops" "Time in production" >}}

- **Use UTC inside the system and convert at the edges.** Storing local time without the zone makes data ambiguous twice a year, when the clock goes back.
- **Do not use `time.Now()` deep inside logic.** Pass a `now func() time.Time` or a `Clock` interface, so tests can set the date. Tests that call `time.Now()` fail near midnight, month end and leap days.
- **Measure durations with `time.Since`,** not by subtracting wall clock readings. The monotonic clock ignores NTP jumps and manual changes.
- **Know what to do with the user's zone.** Store the zone **name** of the user (`Europe/Berlin`) for future events such as meetings, and not a fixed offset. Offsets change with the rules, and a rule change may need a new `tzdata` release.
- **Schedule with care.** "Every day at 02:30" does not exist on the day clocks skip forward, and happens twice when they go back. Decide the policy, or schedule in UTC.
- **Do not use `time.After` in hot loops, and always stop tickers.** Use `time.NewTimer` with `Reset` for repeated waits.
- **Use `time.Duration` in APIs and config,** not integers with an implied unit. A parameter named `timeout int` is a bug waiting to happen, and `timeout time.Duration` is not.
- **Beware leap seconds and the year 2038 in other systems.** Go uses 64-bit values, but a database column, a protocol or a C library may not.

{{< part "impact" "What you can do now" >}}

- Use `time.Duration` and `time.Time` correctly, with `Equal`, `Before` and `After`.
- Format, parse and convert times with layouts and time zones, and explain daylight saving behavior.
- Design code that can be tested by injecting the clock, and store times in UTC.

{{< callout type="exercise" title="Exercise: Business days and an injectable clock" >}}
Write `AddBusinessDays(start time.Time, days int) time.Time` that skips Saturdays and Sundays (for `days >= 0`), keeps the time of day and location, and `IsExpired(issued time.Time, ttl time.Duration, now func() time.Time) bool`. Test: Friday plus 1 is Monday, Friday plus 5 is the next Friday, Saturday plus 1 is Monday, zero days returns the same date, and expiry exactly at and just after the deadline, using a fake clock.
{{< /callout >}}

<details>
<summary>Show a solution</summary>

```go {gotest=true check=true}
package main

import (
	"testing"
	"time"
)

func AddBusinessDays(start time.Time, days int) time.Time {
	current := start
	for added := 0; added < days; {
		current = current.AddDate(0, 0, 1)
		if wd := current.Weekday(); wd != time.Saturday && wd != time.Sunday {
			added++
		}
	}
	return current
}

func IsExpired(issued time.Time, ttl time.Duration, now func() time.Time) bool {
	return now().After(issued.Add(ttl))
}

func TestAddBusinessDays(t *testing.T) {
	friday := time.Date(2025, time.January, 17, 9, 30, 0, 0, time.UTC)
	saturday := friday.AddDate(0, 0, 1)
	tests := []struct {
		name  string
		start time.Time
		days  int
		want  time.Time
	}{
		{"friday plus 1 is monday", friday, 1, time.Date(2025, 1, 20, 9, 30, 0, 0, time.UTC)},
		{"friday plus 5 is next friday", friday, 5, time.Date(2025, 1, 24, 9, 30, 0, 0, time.UTC)},
		{"saturday plus 1 is monday", saturday, 1, time.Date(2025, 1, 20, 9, 30, 0, 0, time.UTC)},
		{"zero days", friday, 0, friday},
		{"across a month end", time.Date(2025, 1, 30, 8, 0, 0, 0, time.UTC), 3, time.Date(2025, 2, 4, 8, 0, 0, 0, time.UTC)},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			if got := AddBusinessDays(tt.start, tt.days); !got.Equal(tt.want) {
				t.Errorf("got %v, want %v", got, tt.want)
			}
		})
	}
}

func TestIsExpired(t *testing.T) {
	issued := time.Date(2025, 1, 1, 12, 0, 0, 0, time.UTC)
	clock := issued
	now := func() time.Time { return clock }
	ttl := time.Hour

	clock = issued.Add(ttl)
	if IsExpired(issued, ttl, now) {
		t.Error("a token is still valid exactly at its deadline")
	}
	clock = issued.Add(ttl + time.Nanosecond)
	if !IsExpired(issued, ttl, now) {
		t.Error("a token is expired right after the deadline")
	}
}
```

</details>

{{< quiz id="time1" q="How should two time.Time values be compared for the same instant?" options="With the Equal method|With the == operator|By comparing their String output" answer="0" explain="The == operator also compares the location and the monotonic clock reading, so equal instants can compare as different. Equal compares the instant only." >}}

**Further reading**

- [Package time](https://pkg.go.dev/time)
- [Falsehoods programmers believe about time](https://infiniteundo.com/post/25326999628/falsehoods-programmers-believe-about-time)
- [Package time: Timer](https://pkg.go.dev/time#Timer)
