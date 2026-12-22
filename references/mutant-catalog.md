# Mutant catalog

Subtle, realistic bugs to plant. Each one is the kind of mistake that survives code review. Pick the categories that match what the code actually does; a pure math function has no concurrency mutants.

Avoid crude mutants (delete the body, return null everywhere, throw unconditionally). Nearly every suite catches those, so they only inflate the score.

## Contents
1. Boundaries and comparisons
2. Arithmetic and units
3. Conditions and logic
4. Collections and iteration
5. Strings and parsing
6. Error handling
7. State, order, and side effects
8. Async and concurrency
9. Configuration and constants
10. Security-relevant behaviour
11. Dates and times

---

## 1. Boundaries and comparisons
| Original | Mutant | Bug it simulates |
|---|---|---|
| `x >= limit` | `x > limit` | threshold value handled wrong |
| `i < len(a)` | `i <= len(a)` / `i < len(a) - 1` | off-by-one at the end |
| `range(1, n)` | `range(n)` / `range(1, n + 1)` | first or last element skipped or doubled |
| `a[0]` | `a[-1]` | wrong end of the list |
| `slice(0, n)` | `slice(0, n - 1)` | truncated page / result |
| `age >= 18` | `age > 18` | birthday edge case |
| `date < deadline` | `date <= deadline` | inclusive vs exclusive dates |
| `if not items: return []` | guard removed | empty input crashes or is silently accepted instead of returning nothing |
| `for i in range(len(items) - 1)` | `range(len(items))` | the pairwise loop runs off the end on the last item |
| `has_next = offset + limit < total` | `offset + limit <= total` | the last page promises another page that is empty |

## 2. Arithmetic and units
| Original | Mutant | Bug it simulates |
|---|---|---|
| `price * qty` | `price` | quantity ignored |
| `total * (1 - rate)` | `total * rate` / `total - rate` | discount applied wrongly |
| `round(x, 2)` | `x` / `int(x)` | rounding lost or truncation instead |
| `ms / 1000` | `ms / 100` / `ms` | unit conversion wrong |
| `a // b` (Py) | `a / b` | integer vs float division |
| `Math.floor` | `Math.round` | rounding mode changed |
| `amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)` | `round(amount, 2)` | half-cent ties round differently under the default half-even Decimal context (`Decimal("1.005")` becomes `1.01` vs `1.00`) |
| `+ tax` | `- tax` | sign flip |
| `percent / 100` | `percent` | percentage treated as fraction |
| `Decimal("0.10") + Decimal("0.20")` | `0.10 + 0.20` | money as float: the sum is `0.30000000000000004`, not `0.30` |

## 3. Conditions and logic
| Original | Mutant | Bug it simulates |
|---|---|---|
| `a and b` | `a or b` | guard too permissive |
| `if not user.is_admin` | `if user.is_admin` | inverted permission |
| `if x is None` | `if not x` | `0`, `""`, `[]` now treated as missing |
| `elif` branch | removed | rare case silently falls through |
| `country != "US"` | `country == "CA"` | only one of many cases handled |
| `default=False` | `default=True` | wrong default for an optional flag |
| `==` (JS) | `===` or the reverse | type coercion differences |

## 4. Collections and iteration
| Original | Mutant | Bug it simulates |
|---|---|---|
| `sorted(xs, reverse=True)` | `sorted(xs)` | wrong order |
| `sorted(xs, key=f)` | `sorted(xs)` | sort key ignored |
| `set(xs)` | `xs` | duplicates not removed |
| `xs.append(x)` | `xs.insert(0, x)` | order of results changes |
| `break` | `continue` | loop doesn't stop at first match |
| `filter(pred, xs)` | `xs` | filter skipped |
| `dict.get(k, default)` | `dict.get(k)` | missing key returns None |
| `return results` (after loop) | `return results` (inside loop) | only first item processed |

## 5. Strings and parsing
| Original | Mutant | Bug it simulates |
|---|---|---|
| `code.upper()` | `code` | case-sensitivity bug |
| `s.strip()` | `s` | whitespace not trimmed |
| `split(",")` | `split(", ")` | parsing fragile to spacing |
| `int(s)` | `int(float(s))` | accepting "3.7" silently |
| `startswith` | `in` / `endswith` | partial match too loose |
| `encoding="utf-8"` | removed | breaks on non-ASCII |
| regex `^...$` | regex without anchors | validation accepts junk |

## 6. Error handling
| Original | Mutant | Bug it simulates |
|---|---|---|
| `raise ValueError(...)` | `return default` | invalid input silently accepted |
| `raise NotFound` | `raise ValueError` | wrong error type (catches the wrong handler) |
| `except KeyError:` | `except Exception:` | real bugs swallowed |
| `retries=3` | `retries=1` | retry policy lost |
| status `404` | `500` / `200` | wrong HTTP status |
| error message text | changed text | callers parsing the message break |
| `finally: conn.close()` | removed | resource leak |

## 7. State, order, and side effects
| Original | Mutant | Bug it simulates |
|---|---|---|
| validate then save | save then validate | invalid data persisted |
| apply discount, then check threshold | check threshold on pre-discount value | business rule order wrong |
| `cache.invalidate(k)` | removed | stale data served |
| `copy.deepcopy(x)` | `x` | caller's object mutated |
| `db.commit()` | removed | write silently dropped |
| event emitted after success | emitted before | notification for a failed action |
| `user.updated_at = now()` | removed | audit trail missing |
| `send_receipt(to=order.receipt_contact)` | `send_receipt(to=order.shipping_contact)` | receipt uses the shipping contact instead when the two differ |
| `export_summary(include_totals=options.include_totals)` | `export_summary(include_totals=True)` | the export includes totals even when the caller turns them off |
| `if processed.exists(key): return` | guard removed | a retry charges or emails twice; one request key leaves one charge, not two |
| `write(); notify(); rollback on failure` | `write(); notify()` with no rollback | the notification fails, but the write is still committed or its error is swallowed |

For a mocked collaborator, `assert_called_once()` passes for these mutants as well as the originals. Use inputs that differ and check the exact arguments: with distinct receipt and shipping contacts, assert `send_receipt.assert_called_once_with(to="receipt@example.test")`; with totals turned off, assert `export_summary.assert_called_once_with(include_totals=False)`.

## 8. Async and concurrency
| Original | Mutant | Bug it simulates |
|---|---|---|
| `await save()` | `save()` | fire-and-forget, errors lost |
| `Promise.all` | `Promise.race` / sequential with early return | partial results |
| `with lock:` | removed | race condition (only killable with a concurrency test) |
| `timeout=30` | `timeout=None` | hang on a dead service |

## 9. Configuration and constants
| Original | Mutant | Bug it simulates |
|---|---|---|
| `MAX_UPLOAD = 10 * 1024 * 1024` | `10 * 1000 * 1000` | MB vs MiB |
| `PAGE_SIZE = 50` | `20` | pagination math wrong |
| one entry in a lookup table | changed value | wrong rate / price / mapping |
| feature flag default | flipped | feature on for everyone |

## 10. Security-relevant behaviour
Worth planting whenever the code touches auth, input, or money; survivors here matter most.
| Original | Mutant | Bug it simulates |
|---|---|---|
| `if not owner == user: deny` | removed | access to other users' data |
| `hmac.compare_digest(a, b)` | `a == b` | timing-unsafe compare (hard to test; note, don't force) |
| input length check | removed | oversized input accepted |
| `escape(s)` | `s` | injection / XSS |
| `token_expired(t)` check | removed | expired tokens accepted |
| `role in allowed_roles` | `True` | authorization bypass |

---

## 11. Dates and times
| Original | Mutant | Bug it simulates |
|---|---|---|
| `add_calendar_month(day)` (clamp to the last valid day) | `day + timedelta(days=30)` | a monthly renewal on `2024-01-31` lands on `2024-02-29` vs `2024-03-01` |
| `when.astimezone(timezone.utc)` | `when.replace(tzinfo=timezone.utc)` | relabelling an aware time changes the instant: `2024-03-10 03:30` in `America/New_York` becomes `07:30 UTC` vs `03:30 UTC` |
| `(end.astimezone(UTC) - start.astimezone(UTC))` | `end - start` with the same `ZoneInfo` | a DST jump becomes elapsed time: `2024-03-10 01:30` to `03:30` New York is 1 hour, not 2 |
| `a.astimezone(UTC) <= b.astimezone(UTC)` | `a <= b` when one side is naive | `TypeError: can't compare offset-naive and offset-aware datetimes` |
| `now = clock.now(); expires = now + ttl` | `expires = clock.now() + ttl` | a second `now()` moves the deadline: a clock going from `12:00:00` to `12:00:05` gives `12:05:00` vs `12:05:05` with a five-minute TTL |

Fixed inputs for these rows: `start = datetime(2024, 3, 10, 1, 30, tzinfo=ZoneInfo("America/New_York"))`
and `end = datetime(2024, 3, 10, 3, 30, tzinfo=ZoneInfo("America/New_York"))` give a 1-hour
UTC difference but a 2-hour wall-clock difference. `datetime(2024, 1, 1, 12, tzinfo=UTC) <=
datetime(2024, 1, 1, 12)` is the mixed-pair `TypeError` case. The float sum `0.10 + 0.20` is
`0.30000000000000004`.

## Is it equivalent?
A mutant is equivalent when no input can make it behave differently. Common cases:
- Clamping a value that can never reach the clamp (`max(x, 0)` where `x` is always positive).
- Changing a loop bound when the extra iteration always does nothing.
- Reordering independent statements with no side effects between them.
- Changing a branch that is dead code.

If you can name an input that would show the difference, it's not equivalent: write the test. If you can't, mark it `"equivalent": true` with a one-line reason.
