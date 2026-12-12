"""One-pass collection analytics with explicitly defined metric semantics."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta
import json
import math
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple

from .models import (
    AvailabilityReason,
    BrowseTarget,
    BrowseTargetKind,
    BuriedStats,
    DashboardFacts,
    DashboardSnapshot,
    DateCoverage,
    DayDomainState,
    DayFacts,
    DayRelation,
    EventItem,
    FilterScope,
    LastSevenDaysStats,
    LongTermStats,
    QueueStats,
    RateMetric,
    TodayStats,
    ValueState,
    ValueStatus,
    VerseContent,
)


SECONDS_PER_DAY = 86_400
REVLOG_MANUAL_RESCHEDULE = 4
REVLOG_RESCHEDULED = 5


def scheduling_today(day_cutoff: int) -> date:
    """Return the civil label of the active Anki scheduling day.

    ``day_cutoff`` is the end of the active scheduler day.  Its local calendar
    date therefore labels the next day, regardless of the configured rollover
    clock time.
    """
    cutoff_date = datetime.fromtimestamp(max(0, int(day_cutoff))).astimezone().date()
    return cutoff_date - timedelta(days=1)


def pace_lower_bound(day_cutoff: int, days: int) -> int:
    """Return the start of Anki's fixed-length rollover-relative period."""
    return int(day_cutoff) - max(1, int(days)) * SECONDS_PER_DAY


def history_start_date(config: Mapping[str, Any], today: date, visible: bool) -> date | None:
    heatmap = config["heatmap"]
    candidates: List[date] = []
    ignore_before = heatmap.get("ignore_before")
    if isinstance(ignore_before, str) and ignore_before:
        try:
            candidates.append(date.fromisoformat(ignore_before))
        except ValueError:
            pass
    if visible and int(heatmap.get("history_days", 0)) > 0:
        candidates.append(today - timedelta(days=int(heatmap["history_days"]) - 1))
    return max(candidates) if candidates else None


def calculate_long_term(rows: Iterable[Sequence[object]], today: date) -> LongTermStats:
    counts: Dict[date, int] = {}
    total_answers = 0
    total_again = 0
    retention_passed = 0
    retention_failed = 0
    rate_data_available = False
    exact_retention_available = False
    for row in rows:
        if len(row) < 2:
            continue
        iso_date, raw_count = row[0], row[1]
        try:
            parsed = date.fromisoformat(str(iso_date))
        except (TypeError, ValueError):
            continue
        count = max(0, int(raw_count or 0))
        if count:
            counts[parsed] = counts.get(parsed, 0) + count
            total_answers += count
        if len(row) >= 6:
            rate_data_available = True
            exact_retention_available = True
            retention_passed += max(0, int(row[4] or 0))
            retention_failed += max(0, int(row[5] or 0))
        elif len(row) >= 3:
            rate_data_available = True
            again = max(0, int(row[2] or 0))
            total_again += min(count, again)
    if not counts:
        return LongTermStats()
    active_dates = sorted(counts)
    longest = 1
    run = 1
    for previous, current in zip(active_dates, active_dates[1:]):
        if current == previous + timedelta(days=1):
            run += 1
            longest = max(longest, run)
        else:
            run = 1
    latest = active_dates[-1]
    current_streak = run if latest in {today, today - timedelta(days=1)} else 0
    span = max(1, (today - active_dates[0]).days + 1)
    if exact_retention_available:
        retention = RateMetric.from_counts(
            retention_passed,
            retention_passed + retention_failed,
        )
    else:
        retention = (
            RateMetric.from_counts(total_answers - total_again, total_answers)
            if rate_data_available
            else RateMetric()
        )
    return LongTermStats(
        average_reviews_per_active_day=(
            2 * sum(counts.values()) + len(counts)
        ) // (2 * len(counts)),
        active_days_percent=round(100 * len(counts) / span),
        longest_streak=longest,
        current_streak=current_streak,
        lifetime_retention=retention,
        lifetime_cards_studied=total_answers,
    )


def calculate_last_seven_days(
    rows: Iterable[Sequence[object]],
    scheduling_date: date,
) -> LastSevenDaysStats:
    """Aggregate the active scheduler day and its six preceding days."""

    start = scheduling_date - timedelta(days=6)
    answers = 0
    new_cards = 0
    again = 0
    retention_passed = 0
    retention_failed = 0
    exact_retention_available = False
    for row in rows:
        if len(row) < 3:
            continue
        try:
            study_date = date.fromisoformat(str(row[0]))
            count = max(0, int(row[1] or 0))
            missed = max(0, int(row[2] or 0))
        except (TypeError, ValueError, OverflowError):
            continue
        if not start <= study_date <= scheduling_date:
            continue
        answers += count
        again += min(count, missed)
        if len(row) >= 4:
            try:
                new_cards += max(0, int(row[3] or 0))
            except (TypeError, ValueError, OverflowError):
                pass
        if len(row) >= 6:
            exact_retention_available = True
            try:
                retention_passed += max(0, int(row[4] or 0))
                retention_failed += max(0, int(row[5] or 0))
            except (TypeError, ValueError, OverflowError):
                pass
    retention_denominator = retention_passed + retention_failed
    retention = (
        RateMetric.from_counts(retention_passed, retention_denominator)
        if exact_retention_available
        else RateMetric.from_counts(answers - again, answers)
    )
    again_rate = (
        RateMetric.from_counts(retention_failed, retention_denominator)
        if exact_retention_available
        else RateMetric.from_counts(again, answers)
    )
    return LastSevenDaysStats(
        cards_studied=answers,
        new_cards_studied=new_cards,
        retention=retention,
        again_rate=again_rate,
    )


def _safe_first(db: Any, sql: str, *args: object) -> Tuple[Any, ...]:
    row = db.first(sql, *args)
    if not row:
        # Every caller issues an aggregate query, which must return one row
        # even when its count is zero. A missing row is therefore unavailable
        # data, not evidence of a numeric zero.
        raise RuntimeError("aggregate query returned no row")
    return tuple(row)


def _safe_all(db: Any, sql: str, *args: object) -> List[Tuple[Any, ...]]:
    return [tuple(row) for row in (db.all(sql, *args) or [])]


def _scheduler_day_bounds_ms(col: Any, study_date: date) -> Tuple[int, int]:
    """Return Anki's exact 86,400-second bounds for one scheduler-day label."""
    cutoff = int(col.sched.day_cutoff)
    current = scheduling_today(cutoff)
    offset = (study_date - current).days
    upper = cutoff + offset * SECONDS_PER_DAY
    return (upper - SECONDS_PER_DAY) * 1000, upper * 1000


def _excluded_deck_ids(col: Any, configured: Sequence[int]) -> Set[int]:
    result = {int(deck_id) for deck_id in configured if int(deck_id) > 0}
    children = getattr(getattr(col, "decks", None), "children", None)
    if not callable(children):
        return result
    for parent in list(result):
        try:
            descendants = children(parent)
        except Exception:
            continue
        for child in descendants or []:
            candidate = child[1] if isinstance(child, (tuple, list)) and len(child) > 1 else getattr(child, "id", 0)
            try:
                result.add(int(candidate))
            except (TypeError, ValueError, OverflowError):
                pass
    return result


def resolve_filter_scope(col: Any, config: Mapping[str, Any]) -> FilterScope:
    """Resolve the one dashboard filter scope, including excluded descendants."""
    heatmap = config["heatmap"]
    return FilterScope(
        excluded_deck_ids=tuple(sorted(_excluded_deck_ids(col, heatmap.get("excluded_deck_ids", [])))),
        exclude_manual_reschedules=bool(heatmap.get("exclude_manual_reschedules", True)),
        exclude_deleted_cards=bool(heatmap.get("exclude_deleted_cards", False)),
        include_rescheduled_new_cards=bool(config["new_cards"].get("include_rescheduled", True)),
        ignore_before=str(heatmap.get("ignore_before") or ""),
    )


def _deck_scope_condition(
    scope: FilterScope,
    alias: str = "",
) -> Tuple[Optional[str], List[object]]:
    """Return a deck exclusion condition for normal and filtered-deck cards."""
    if not scope.excluded_deck_ids:
        return None, []
    prefix = "{}.".format(alias) if alias else ""
    placeholders = ",".join("?" for _ in scope.excluded_deck_ids)
    return (
        "{prefix}did NOT IN ({ids}) AND "
        "({prefix}odid = 0 OR {prefix}odid NOT IN ({ids}))".format(
            prefix=prefix,
            ids=placeholders,
        ),
        list(scope.excluded_deck_ids) + list(scope.excluded_deck_ids),
    )


def browse_target_for_day(
    selected: date,
    scheduling_date: date,
    scope: FilterScope,
    card_ids: Sequence[int] = (),
    available: bool = True,
) -> BrowseTarget:
    """Return an exact, backend-owned card set for a covered scheduler date."""
    if not available:
        return BrowseTarget()
    del scope  # Scope was already applied by the query that produced card_ids.
    kind = BrowseTargetKind.REVIEWED if selected <= scheduling_date else BrowseTargetKind.DUE
    resolved = tuple(sorted({int(card_id) for card_id in card_ids if int(card_id) > 0}))
    if not resolved:
        return BrowseTarget()
    query = "cid:{}".format(",".join(str(card_id) for card_id in resolved))
    return BrowseTarget(kind=kind, query=query, exact=True, card_ids=resolved)


def _browse_target_for_ids(kind: BrowseTargetKind, card_ids: Sequence[int]) -> BrowseTarget:
    """Build an exact target from IDs already counted by the canonical query."""

    resolved = tuple(sorted({int(card_id) for card_id in card_ids if int(card_id) > 0}))
    if not resolved:
        return BrowseTarget()
    return BrowseTarget(
        kind=kind,
        query="cid:{}".format(",".join(str(card_id) for card_id in resolved)),
        exact=True,
        card_ids=resolved,
    )


def _history_join(scope: FilterScope) -> bool:
    return bool(scope.excluded_deck_ids or scope.exclude_deleted_cards)


def _history_filter_conditions(
    scope: FilterScope,
    alias: str = "r",
) -> Tuple[List[str], List[object]]:
    conditions = ["{}.ease > 0".format(alias)]
    args: List[object] = []
    if scope.exclude_manual_reschedules:
        conditions.append("{}.type NOT IN (?, ?)".format(alias))
        args.extend((REVLOG_MANUAL_RESCHEDULE, REVLOG_RESCHEDULED))
    deck_condition, deck_args = _deck_scope_condition(scope, "c")
    if deck_condition:
        conditions.append(deck_condition)
        args.extend(deck_args)
    return conditions, args


def _history_conditions_for_day(
    col: Any,
    scope: FilterScope,
    study_date: date,
) -> Tuple[List[str], List[object]]:
    lower, upper = _scheduler_day_bounds_ms(col, study_date)
    # revlog.id is the indexed review timestamp in milliseconds. Keep it on
    # its own side of the predicate so date actions seek directly to one day.
    conditions = ["r.id >= ?", "r.id < ?"]
    args: List[object] = [lower, upper]
    filtered, filter_args = _history_filter_conditions(scope)
    conditions.extend(filtered)
    args.extend(filter_args)
    return conditions, args


def _new_card_condition(alias: str, include_rescheduled: bool) -> str:
    condition = (
        "{0}.type IN (0, 3) AND {0}.lastIvl = 0 AND "
        "NOT ({0}.type = 3 AND {0}.factor = 0)"
    ).format(alias)
    if not include_rescheduled:
        condition += (
            " AND NOT EXISTS (SELECT 1 FROM revlog prior "
            "WHERE prior.cid = {alias}.cid AND prior.id < {alias}.id "
            "AND prior.ease > 0 AND prior.type NOT IN (4, 5) "
            "AND NOT (prior.type = 3 AND prior.factor = 0))"
        ).format(alias=alias)
    return condition


def _retention_eligible_condition(alias: str = "r") -> str:
    """Mirror Anki 26.8.1's native true-retention eligibility predicate."""
    return (
        "{0}.ease > 0 AND NOT ({0}.type = 3 AND {0}.factor = 0) AND "
        "({0}.type = 1 OR {0}.lastIvl <= -86400 OR {0}.lastIvl >= 1)"
    ).format(alias)


class _HistoryDay(NamedTuple):
    date: str
    answers: int
    new_cards: int
    again: int
    passed: int
    failed: int
    millis: int
    new_answers: int
    new_millis: int


def _history_facts_query(
    col: Any,
    config: Mapping[str, Any],
    today: date,
    visible: bool,
    scope: Optional[FilterScope] = None,
) -> List[_HistoryDay]:
    """Aggregate disjoint scheduler-day ranges using the revlog primary key.

    Grouping by a function of id makes SQLite sort every review. Seeking to
    each half-open day window instead needs temporary space for only one
    day's distinct new cards. The scalar subquery returns its eight counters
    together so each range is scanned once, including both ETA inputs.
    """
    resolved = scope or resolve_filter_scope(col, config)
    conditions, args = _history_filter_conditions(resolved)
    start = history_start_date(config, today, visible)
    if start and start > today:
        return []
    lower = _scheduler_day_bounds_ms(col, start)[0] if start else 0
    new = _new_card_condition("r", resolved.include_rescheduled_new_cards)
    eligible = _retention_eligible_condition()
    join = "JOIN cards c ON c.id = r.cid" if _history_join(resolved) else ""
    day_ms = SECONDS_PER_DAY * 1000
    # Anki's DB proxy needs the statement to start with SELECT to preserve undo.
    sql = f"""
        SELECT day_index, (
            SELECT json_array(
                count(*),
                count(DISTINCT r.cid) FILTER (WHERE {new}),
                count(*) FILTER (WHERE r.ease = 1),
                count(*) FILTER (WHERE {eligible} AND r.ease != 1),
                count(*) FILTER (WHERE {eligible} AND r.ease = 1),
                coalesce(sum(r.time), 0),
                count(*) FILTER (WHERE {new}),
                coalesce(sum(r.time) FILTER (WHERE {new}), 0)
            )
            FROM revlog r {join}
            WHERE r.id >= days.end_ms - {day_ms} AND r.id < days.end_ms
              AND {" AND ".join(conditions)}
        ) AS counters
        FROM (
            WITH RECURSIVE ranges(day_index, end_ms) AS (
                SELECT 0, ? * 1000
                UNION ALL
                SELECT day_index - 1, end_ms - {day_ms}
                FROM ranges
                WHERE end_ms - {day_ms} > (SELECT min(id) FROM revlog WHERE id >= ?)
            )
            SELECT day_index, end_ms FROM ranges
        ) AS days
        ORDER BY day_index
    """.strip()
    result = []
    for index, counters in _safe_all(col.db, sql, *args, int(col.sched.day_cutoff), lower):
        values = json.loads(counters)
        if values[0]:
            day = today + timedelta(days=int(index))
            result.append(_HistoryDay(day.isoformat(), *(max(0, int(v)) for v in values)))
    return result


def _history_query(
    col: Any,
    config: Mapping[str, Any],
    today: date,
    visible: bool,
) -> List[Tuple[str, int, int]]:
    """Backward-compatible projection of the canonical history query."""
    return [
        (row.date, row.answers, row.new_cards)
        for row in _history_facts_query(col, config, today, visible)
    ]


def _history_day_counts(
    col: Any,
    scope: FilterScope,
    study_date: date,
) -> Tuple[int, int, int, Tuple[int, ...]]:
    conditions, args = _history_conditions_for_day(col, scope, study_date)
    new_card_condition = _new_card_condition("r", scope.include_rescheduled_new_cards)
    row = _safe_first(
        col.db,
        "SELECT count(*), "
        "count(DISTINCT CASE WHEN {new_cards} THEN r.cid END), "
        "coalesce(sum(CASE WHEN r.ease = 1 THEN 1 ELSE 0 END), 0), "
        "group_concat(DISTINCT CASE WHEN EXISTS "
        "(SELECT 1 FROM cards existing WHERE existing.id = r.cid) THEN r.cid END) "
        "FROM revlog r {join} WHERE {where}".format(
            new_cards=new_card_condition,
            join="JOIN cards c ON c.id = r.cid" if _history_join(scope) else "",
            where=" AND ".join(conditions),
        ),
        *args,
    )
    raw_ids = str(row[3] or "").split(",") if len(row) > 3 else []
    card_ids = tuple(sorted({int(value) for value in raw_ids if value.isdigit() and int(value) > 0}))
    return (
        max(0, int(row[0] or 0)) if row else 0,
        max(0, int(row[1] or 0)) if len(row) > 1 else 0,
        max(0, int(row[2] or 0)) if len(row) > 2 else 0,
        card_ids,
    )


def _due_source(col: Any, scope: FilterScope) -> Tuple[str, List[object]]:
    """Share Anki's filtered-deck and timestamp rules across counts and clicks."""
    effective_due = "CASE WHEN odid != 0 THEN odue ELSE due END"
    raw_offset = (
        f"CASE WHEN {effective_due} > 1000000000 "
        f"THEN CAST(({effective_due} - ?) / {SECONDS_PER_DAY} AS INTEGER) "
        f"ELSE {effective_due} - ? END"
    )
    conditions = ["type != 0", "queue != -1"]
    args: List[object] = [int(col.sched.day_cutoff), int(getattr(col.sched, "today", 0))]
    deck_condition, deck_args = _deck_scope_condition(scope)
    if deck_condition:
        conditions.append(deck_condition)
        args.extend(deck_args)
    return (
        f"SELECT id, queue, {raw_offset} AS raw_offset FROM cards "
        f"WHERE {' AND '.join(conditions)}",
        args,
    )


def _future_due_counts(
    col: Any,
    scope: FilterScope,
    max_offset: int,
) -> Dict[int, int]:
    """Only transfer one aggregate per day, even with the forecast disabled."""
    source, args = _due_source(col, scope)
    rows = _safe_all(
        col.db,
        "SELECT max(0, raw_offset) AS due_offset, count(*) "
        f"FROM ({source}) AS eligible_due "
        "WHERE raw_offset <= ? AND NOT (raw_offset <= 0 AND queue IN (-2, -3)) "
        "GROUP BY due_offset ORDER BY due_offset",
        *args,
        max(0, int(max_offset)),
    )
    return {int(offset): int(count) for offset, count in rows}


def _scheduled_due_details_for_day(
    col: Any, scope: FilterScope, offset: int,
) -> Tuple[int, Tuple[int, ...]]:
    source, args = _due_source(col, scope)
    if offset > 0:
        condition = "raw_offset = ?"
        args.append(offset)
    else:
        condition = "raw_offset <= 0 AND queue NOT IN (-2, -3)"
    rows = _safe_all(col.db, f"SELECT id FROM ({source}) WHERE {condition} ORDER BY id", *args)
    ids = tuple(int(row[0]) for row in rows)
    return len(ids), ids


def _forecast_facts_query(
    col: Any,
    config: Mapping[str, Any],
    today: date,
    scope: Optional[FilterScope] = None,
) -> Dict[str, Tuple[int, Tuple[int, ...]]]:
    heatmap = config["heatmap"]
    if int(heatmap.get("forecast_days", 0)) <= 0:
        return {}
    resolved = scope or resolve_filter_scope(col, config)
    forecast_days = int(heatmap["forecast_days"])
    output: Dict[str, Tuple[int, Tuple[int, ...]]] = {}
    for offset, count in _future_due_counts(
        col,
        resolved,
        forecast_days - 1,
    ).items():
        if offset >= forecast_days:
            continue
        day = (today + timedelta(days=offset)).isoformat()
        output[day] = (count, ())
    return output


def _forecast_query(col: Any, config: Mapping[str, Any], today: date) -> Dict[str, int]:
    """Backward-compatible count projection of canonical scheduled demand."""
    return {
        iso_date: count
        for iso_date, (count, _card_ids) in _forecast_facts_query(col, config, today).items()
    }


def _lifetime_paces(history: Sequence[_HistoryDay]) -> Tuple[float | None, float | None]:
    answers = sum(row.answers for row in history)
    millis = sum(row.millis for row in history)
    new_answers = sum(row.new_answers for row in history)
    new_millis = sum(row.new_millis for row in history)
    return (
        millis / 1000.0 / answers if answers and millis else None,
        new_millis / 1000.0 / new_answers if new_answers and new_millis else None,
    )


def _today(
    config: Mapping[str, Any], history: Sequence[_HistoryDay], scheduling_date: date,
) -> Tuple[TodayStats, float | None, float | None]:
    """Use the same [rollover - 86,400, rollover) bucket as the calendar."""
    iso = scheduling_date.isoformat()
    current = history[-1] if history and history[-1].date == iso else None
    answers = current.answers if current else 0
    new_cards = current.new_cards if current else 0
    seconds = current.millis / 1000.0 if current else 0.0
    unit = str(config["study"].get("pace_unit"))
    seconds_per_card = seconds / answers if answers and seconds else None
    lifetime, new_pace = _lifetime_paces(history)
    estimate = seconds_per_card if answers >= 10 and seconds_per_card else lifetime
    pace = seconds_per_card
    if unit == "cards_per_minute" and seconds_per_card:
        pace = answers * 60.0 / seconds
    return TodayStats(answers, new_cards, seconds, pace, unit), estimate, new_pace


def _queue(
    col: Any,
    estimate_pace: float | None,
    new_pace: float | None,
    scope: Optional[FilterScope] = None,
) -> QueueStats:
    """Return one scoped workload for Today’s Progress.

    Candidate cards come from active queue types only, so already buried and
    suspended cards are excluded. Each category is capped recursively by
    Anki's full due tree, preserving collection-wide top-level deck allowances,
    parent/daily limits, and dashboard deck exclusions. The selected deck must
    not change this collection-wide result.

    Categories follow Anki's scheduler queues rather than card types: queue 0
    is New, queues 1/3/4 are Learning, and queue 2 is Review. The due tree is
    the authority for learn-ahead and remaining scheduler capacity.
    """
    resolved = scope or FilterScope()
    conditions = [
        "(queue = 0 OR "
        "(queue IN (1, 4) AND due < ?) OR "
        "(queue IN (2, 3) AND due <= ?))"
    ]
    args: List[object] = [
        int(col.sched.day_cutoff),
        int(getattr(col.sched, "today", 0)),
    ]
    deck_condition, deck_args = _deck_scope_condition(resolved)
    if deck_condition:
        conditions.append(deck_condition)
        args.extend(deck_args)
    rows = _safe_all(
        col.db,
        "SELECT "
        "did, "
        "coalesce(sum(CASE WHEN queue = 0 THEN 1 ELSE 0 END), 0), "
        "coalesce(sum(CASE WHEN "
        "((queue IN (1, 4) AND due < ?) OR (queue = 3 AND due <= ?)) "
        "THEN 1 ELSE 0 END), 0), "
        "coalesce(sum(CASE WHEN queue = 2 AND due <= ? "
        "THEN 1 ELSE 0 END), 0) "
        "FROM cards WHERE {} GROUP BY did".format(" AND ".join(conditions)),
        int(col.sched.day_cutoff),
        int(getattr(col.sched, "today", 0)),
        int(getattr(col.sched, "today", 0)),
        *args,
    )
    raw_new_by_deck: Dict[int, int] = {}
    raw_learning_by_deck: Dict[int, int] = {}
    raw_review_by_deck: Dict[int, int] = {}
    for row in rows:
        if len(row) != 4:
            raise RuntimeError("remaining-work query returned an invalid row")
        try:
            deck_id = int(row[0])
            raw_new = max(0, int(row[1] or 0))
            raw_learning = max(0, int(row[2] or 0))
            raw_review = max(0, int(row[3] or 0))
        except (TypeError, ValueError, OverflowError) as exc:
            raise RuntimeError("remaining-work query returned invalid values") from exc
        if deck_id <= 0:
            raise RuntimeError("remaining-work query returned an invalid deck")
        if raw_new:
            raw_new_by_deck[deck_id] = raw_new_by_deck.get(deck_id, 0) + raw_new
        if raw_learning:
            raw_learning_by_deck[deck_id] = (
                raw_learning_by_deck.get(deck_id, 0) + raw_learning
            )
        if raw_review:
            raw_review_by_deck[deck_id] = (
                raw_review_by_deck.get(deck_id, 0) + raw_review
            )
    new, learning, review = _scheduler_limited_remaining_counts(
        col,
        raw_new_by_deck,
        raw_learning_by_deck,
        raw_review_by_deck,
        resolved,
    )
    total = new + learning + review
    estimate: int | None = None
    if total == 0:
        estimate = 0
    elif estimate_pace and estimate_pace > 0:
        effective_new_pace = new_pace if new_pace and new_pace > 0 else estimate_pace
        raw_seconds = new * effective_new_pace + (learning + review) * estimate_pace
        estimate = max(60, math.ceil(raw_seconds / 60.0) * 60)
    return QueueStats(new, learning, review, total, estimate)


def _limited_new_for_deck_node(
    node: Any,
    raw_new_by_deck: Mapping[int, int],
    excluded_deck_ids: Set[int],
    seen_deck_ids: Set[int],
) -> int:
    """Apply one node's remaining limit after recursively limiting children."""

    return _limited_count_for_deck_node(
        node,
        raw_new_by_deck,
        excluded_deck_ids,
        seen_deck_ids,
        "new_count",
    )


def _limited_count_for_deck_node(
    node: Any,
    raw_by_deck: Mapping[int, int],
    excluded_deck_ids: Set[int],
    seen_deck_ids: Set[int],
    count_attribute: str,
) -> int:
    """Apply one collection-wide scheduler limit recursively."""

    try:
        deck_id = int(getattr(node, "deck_id"))
        limit = int(getattr(node, count_attribute))
        children = getattr(node, "children")
    except (AttributeError, TypeError, ValueError, OverflowError) as exc:
        raise RuntimeError("Anki returned an invalid due-tree node") from exc
    if deck_id <= 0 or limit < 0 or children is None or deck_id in seen_deck_ids:
        raise RuntimeError("Anki returned an invalid due-tree node")
    seen_deck_ids.add(deck_id)
    if deck_id in excluded_deck_ids:
        return 0
    available = max(0, int(raw_by_deck.get(deck_id, 0)))
    for child in children:
        available += _limited_count_for_deck_node(
            child,
            raw_by_deck,
            excluded_deck_ids,
            seen_deck_ids,
            count_attribute,
        )
    return min(available, limit)


def _scheduler_limited_remaining_counts(
    col: Any,
    raw_new_by_deck: Mapping[int, int],
    raw_learning_by_deck: Mapping[int, int],
    raw_review_by_deck: Mapping[int, int],
    scope: FilterScope,
) -> Tuple[int, int, int]:
    """Return selection-invariant collection-wide scheduler counts."""

    deck_due_tree = getattr(getattr(col, "sched", None), "deck_due_tree", None)
    if not callable(deck_due_tree):
        raise RuntimeError("Anki's due tree is unavailable")
    try:
        root = deck_due_tree()
        children = getattr(root, "children")
    except Exception as exc:
        raise RuntimeError("Anki's due tree is unavailable") from exc
    if children is None:
        raise RuntimeError("Anki returned an invalid due tree")

    excluded_deck_ids = set(scope.excluded_deck_ids)
    specifications = (
        (raw_new_by_deck, "new_count"),
        (raw_learning_by_deck, "learn_count"),
        (raw_review_by_deck, "review_count"),
    )
    totals: List[int] = []
    for raw_by_deck, count_attribute in specifications:
        seen_deck_ids: Set[int] = set()
        total = sum(
            _limited_count_for_deck_node(
                child,
                raw_by_deck,
                excluded_deck_ids,
                seen_deck_ids,
                count_attribute,
            )
            for child in children
        )
        missing = {
            deck_id for deck_id, count in raw_by_deck.items() if count > 0
        } - seen_deck_ids
        if missing:
            raise RuntimeError("Anki's due tree omitted active card decks")
        totals.append(total)
    return totals[0], totals[1], totals[2]


def _scheduler_limited_new_remaining(
    col: Any,
    raw_new_by_deck: Mapping[int, int],
    scope: FilterScope,
) -> int:
    """Sum independently limited top-level deck counts from Anki's due tree."""

    return _scheduler_limited_remaining_counts(
        col,
        raw_new_by_deck,
        {},
        {},
        scope,
    )[0]


def _scheduler_hidden_buried(col: Any, scope: FilterScope) -> BuriedStats:
    """Read the selected deck's grey +counts from Anki's overview calculation."""
    empty = BuriedStats(0, 0, 0)
    if scope.excluded_deck_ids:
        # The built queue cannot exclude dashboard-only decks. Comparing it
        # with a scoped due tree would mislabel excluded work as buried.
        return empty
    try:
        deck_id = col.decks.get_current_id()
        queued = col.sched.get_queued_cards(fetch_limit=0)
        node = col.sched.deck_due_tree(deck_id)
        if node is None or node.deck_id != deck_id:
            return empty
        return BuriedStats(
            max(0, int(node.new_count) - int(queued.new_count)),
            max(0, int(node.learn_count) - int(queued.learning_count)),
            max(0, int(node.review_count) - int(queued.review_count)),
        )
    except Exception:
        # Older schedulers or a temporarily unavailable queue must not discard
        # the independently available persisted buried-card count.
        return empty


def _buried(col: Any, scope: Optional[FilterScope] = None) -> BuriedStats:
    """Return due buried cards plus siblings Anki will hide for today's study.

    New cards have no scheduler-day due date, so every explicitly buried New
    card is eligible. Learning/relearning cards may store either a scheduler
    day or an intraday timestamp; Review cards store a scheduler day. Future
    Learning/Review cards are excluded. The selected deck's native grey +counts
    cover siblings hidden by queue construction before they enter -2/-3, as in
    Progressbar. Do not compare that unfiltered queue with dashboard exclusions.
    """
    resolved = scope or FilterScope()
    hidden = _scheduler_hidden_buried(col, resolved)
    scheduler_today = int(getattr(col.sched, "today", 0))
    day_cutoff = int(getattr(col.sched, "day_cutoff", 0))
    conditions = [
        "queue IN (-2, -3)",
        "(type = 0 OR "
        "(type IN (1, 3) AND ((due < 1000000000 AND due <= ?) OR "
        "(due >= 1000000000 AND due < ?))) OR "
        "(type = 2 AND due <= ?))",
    ]
    args: List[object] = [scheduler_today, day_cutoff, scheduler_today]
    deck_condition, deck_args = _deck_scope_condition(resolved)
    if deck_condition:
        conditions.append(deck_condition)
        args.extend(deck_args)
    row = _safe_first(
        col.db,
        "SELECT "
        "coalesce(sum(CASE WHEN type = 0 THEN 1 ELSE 0 END), 0), "
        "coalesce(sum(CASE WHEN type IN (1, 3) THEN 1 ELSE 0 END), 0), "
        "coalesce(sum(CASE WHEN type = 2 THEN 1 ELSE 0 END), 0) "
        "FROM cards WHERE {}".format(" AND ".join(conditions)),
        *args,
    )
    return BuriedStats(
        hidden.new + (max(0, int(row[0] or 0)) if row else 0),
        hidden.learning + (max(0, int(row[1] or 0)) if len(row) > 1 else 0),
        hidden.review + (max(0, int(row[2] or 0)) if len(row) > 2 else 0),
    )


def _events(config: Mapping[str, Any], today: date) -> List[EventItem]:
    items: List[EventItem] = []
    for item in config["events"].get("items", []):
        if item.get("archived"):
            continue
        try:
            event_date = date.fromisoformat(str(item["date"]))
        except (KeyError, ValueError):
            continue
        items.append(EventItem(str(item["id"]), str(item["name"]), event_date.isoformat(), (event_date - today).days))
    order = config["events"].get("sort")
    if order == "name":
        return sorted(
            items,
            key=lambda item: (item.name.casefold(), item.date, item.event_id),
        )
    return sorted(
        items,
        key=lambda item: (item.date, item.name.casefold(), item.event_id),
        reverse=order == "descending",
    )


def _relation(selected: date, scheduling_date: date) -> DayRelation:
    if selected < scheduling_date:
        return DayRelation.PAST
    if selected > scheduling_date:
        return DayRelation.FUTURE
    return DayRelation.CURRENT


def _unavailable_int(reason: AvailabilityReason) -> ValueState[int]:
    return ValueState.unavailable(reason)


def _materialize_day_facts(
    selected: date,
    scheduling_date: date,
    scope: FilterScope,
    history_coverage: ValueState[DateCoverage],
    forecast_coverage: ValueState[DateCoverage],
    history_record: Optional[Tuple[int, int, int, Tuple[int, ...]]],
    forecast_record: Optional[Tuple[int, Tuple[int, ...]]],
    day_events: ValueState[Tuple[EventItem, ...]],
) -> DayFacts:
    iso_date = selected.isoformat()
    relation = _relation(selected, scheduling_date)
    if relation == DayRelation.FUTURE:
        completed = new_cards = again = _unavailable_int(
            AvailabilityReason.HISTORY_OUT_OF_RANGE
        )
        history_ids: Tuple[int, ...] = ()
    elif history_coverage.status == ValueStatus.LOADING:
        completed = new_cards = again = ValueState.loading()
        history_ids = ()
    elif not history_coverage.is_available:
        completed = new_cards = again = _unavailable_int(history_coverage.reason)
        history_ids = ()
    elif not history_coverage.value.contains(iso_date):
        completed = new_cards = again = _unavailable_int(AvailabilityReason.HISTORY_OUT_OF_RANGE)
        history_ids = ()
    else:
        answer_count, new_count, again_count, history_ids = history_record or (0, 0, 0, ())
        completed = ValueState.available(answer_count)
        new_cards = ValueState.available(new_count)
        again = ValueState.available(again_count)

    if relation == DayRelation.PAST:
        due = _unavailable_int(AvailabilityReason.FORECAST_OUT_OF_RANGE)
        due_ids: Tuple[int, ...] = ()
    elif forecast_record is not None:
        due_count, due_ids = forecast_record
        due = ValueState.available(due_count)
    elif forecast_coverage.status == ValueStatus.LOADING:
        due = ValueState.loading()
        due_ids = ()
    elif not forecast_coverage.is_available:
        due = _unavailable_int(forecast_coverage.reason)
        due_ids = ()
    elif not forecast_coverage.value.contains(iso_date):
        due = _unavailable_int(AvailabilityReason.FORECAST_OUT_OF_RANGE)
        due_ids = ()
    else:
        due = ValueState.available(0)
        due_ids = ()

    if relation == DayRelation.FUTURE:
        if due.status == ValueStatus.LOADING:
            domain_state = DayDomainState.LOADING
        elif not due.is_available:
            domain_state = DayDomainState.UNAVAILABLE
        elif int(due.value) > 0:
            domain_state = DayDomainState.FUTURE_DUE
        else:
            domain_state = DayDomainState.NO_DUE
        browse_available = due.is_available and int(due.value) > 0 and bool(due_ids)
        browse_ids = due_ids
        browse_kind = BrowseTargetKind.DUE
    else:
        if completed.status == ValueStatus.LOADING:
            domain_state = DayDomainState.LOADING
        elif not completed.is_available:
            domain_state = DayDomainState.UNAVAILABLE
        elif int(completed.value) == 0:
            domain_state = DayDomainState.NO_HISTORICAL_ACTIVITY
        elif int(again.value) == 0:
            domain_state = DayDomainState.NO_AGAIN
        else:
            domain_state = DayDomainState.TROUBLE
        if (
            relation == DayRelation.CURRENT
            and completed.is_available
            and int(completed.value) == 0
            and due.is_available
            and int(due.value) > 0
        ):
            browse_ids = due_ids
            browse_available = bool(due_ids)
            browse_kind = BrowseTargetKind.DUE
        else:
            browse_ids = history_ids
            browse_available = (
                completed.is_available
                and int(completed.value) > 0
                and bool(browse_ids)
            )
            browse_kind = BrowseTargetKind.REVIEWED

    return DayFacts(
        date=iso_date,
        scheduling_date=scheduling_date.isoformat(),
        relation=relation,
        reviews_completed=completed,
        new_cards_studied=new_cards,
        reviews_due=due,
        again_count=again,
        events=day_events,
        browse_target=(
            _browse_target_for_ids(browse_kind, browse_ids)
            if browse_available
            else BrowseTarget()
        ),
        filter_scope=scope,
        domain_state=domain_state,
    )


def _inclusive_iso_dates(start: date, end: date) -> Iterable[str]:
    """Yield a bounded inclusive date range without sparse-value inference."""
    if start > end:
        return
    for ordinal in range(start.toordinal(), end.toordinal() + 1):
        yield date.fromordinal(ordinal).isoformat()


def _revision(col: Any, scope: FilterScope, cutoff: int) -> str:
    raw_mod = getattr(col, "mod", 0)
    try:
        collection_mod = raw_mod() if callable(raw_mod) else raw_mod
    except Exception:
        collection_mod = 0
    return "{}:{}:{}:{}:{}:{}:{}:{}".format(
        collection_mod or 0,
        int(getattr(col.sched, "today", 0)),
        cutoff,
        ",".join(str(deck_id) for deck_id in scope.excluded_deck_ids),
        int(scope.exclude_manual_reschedules),
        int(scope.exclude_deleted_cards),
        int(scope.include_rescheduled_new_cards),
        scope.ignore_before,
    )


def collect_dashboard_facts(
    col: Any,
    config: Mapping[str, Any],
    calendar_today: Optional[date] = None,
) -> DashboardFacts:
    """Collect every dashboard consumer through one resolved filter scope."""
    cutoff = int(col.sched.day_cutoff)
    scheduling_date = scheduling_today(cutoff)
    civil_today = calendar_today or date.today()
    scope = resolve_filter_scope(col, config)

    try:
        history_rows = _history_facts_query(col, config, scheduling_date, False, scope)
        rate_rows = [
            (r.date, r.answers, r.again, r.new_cards, r.passed, r.failed)
            for r in history_rows
        ]
        recent = calculate_last_seven_days(rate_rows, scheduling_date)
        recent_start = (scheduling_date - timedelta(days=6)).isoformat()
        recent_millis = sum(r.millis for r in history_rows if r.date >= recent_start)
        last_seven_days = ValueState.available(replace(recent, seconds=recent_millis / 1000.0))
        long_term = ValueState.available(calculate_long_term(rate_rows, scheduling_date))
        visible_start = history_start_date(config, scheduling_date, True)
        coverage = DateCoverage(
            visible_start.isoformat() if visible_start else (
                history_rows[0].date if history_rows else scheduling_date.isoformat()
            ),
            scheduling_date.isoformat(),
        )
        visible_history = {
            r.date: (r.answers, r.new_cards, r.again, ())
            for r in history_rows if coverage.contains(r.date)
        }
        history_coverage: ValueState[DateCoverage] = ValueState.available(coverage)
    except Exception:
        visible_history = {}
        last_seven_days = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)
        long_term = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)
        history_coverage = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)

    heatmap = config["heatmap"]
    forecast_days = max(0, int(heatmap.get("forecast_days", 0)))
    forecast_enabled = forecast_days > 0
    try:
        if forecast_enabled:
            forecast = _forecast_facts_query(col, config, scheduling_date, scope)
            forecast_coverage: ValueState[DateCoverage] = ValueState.available(DateCoverage(
                scheduling_date.isoformat(),
                (scheduling_date + timedelta(days=forecast_days - 1)).isoformat(),
            ))
        else:
            current_due = _future_due_counts(col, scope, 0).get(0, 0)
            forecast = {scheduling_date.isoformat(): (current_due, ())}
            forecast_coverage = ValueState.unavailable(AvailabilityReason.FORECAST_DISABLED)
    except Exception:
        forecast = {}
        forecast_coverage = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)

    # Normalize against positive workload only.  Zero days must not pull the
    # robust percentile toward zero when the loaded horizon is sparse.
    forecast_counts = sorted(
        count
        for record in forecast.values()
        for count in (max(0, int(record[0])),)
        if count > 0
    )
    if forecast_counts:
        rank = max(0, min(len(forecast_counts) - 1, math.ceil(len(forecast_counts) * .90) - 1))
        due_load_reference = float(max(1, forecast_counts[rank]))
    else:
        due_load_reference = 0.0

    try:
        event_items = tuple(_events(config, civil_today))
        events: ValueState[Tuple[EventItem, ...]] = ValueState.available(event_items)
    except Exception:
        events = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)

    provisional = DashboardFacts(
        scheduling_date=scheduling_date.isoformat(),
        calendar_date=civil_today.isoformat(),
        revision=_revision(col, scope, cutoff),
        next_rollover=datetime.fromtimestamp(cutoff).astimezone().isoformat(timespec="minutes"),
        filter_scope=scope,
        events=events,
        last_seven_days=last_seven_days,
        long_term=long_term,
        history_coverage=history_coverage,
        forecast_coverage=forecast_coverage,
        due_load_reference=due_load_reference,
    )

    keys = set(visible_history).union(forecast)
    if history_coverage.is_available:
        try:
            keys.update(_inclusive_iso_dates(
                date.fromisoformat(history_coverage.value.start),
                date.fromisoformat(history_coverage.value.end),
            ))
        except ValueError:
            pass
    if forecast_coverage.is_available:
        try:
            keys.update(_inclusive_iso_dates(
                date.fromisoformat(forecast_coverage.value.start),
                date.fromisoformat(forecast_coverage.value.end),
            ))
        except ValueError:
            pass
    events_by_date: Dict[str, List[EventItem]] = {}
    if events.is_available:
        for item in events.value:
            events_by_date.setdefault(item.date, []).append(item)
        keys.update(events_by_date)
    keys.add(scheduling_date.isoformat())
    days = {
        iso_date: _materialize_day_facts(
            date.fromisoformat(iso_date),
            scheduling_date,
            scope,
            history_coverage,
            forecast_coverage,
            visible_history.get(iso_date),
            forecast.get(iso_date),
            ValueState.available(tuple(events_by_date.get(iso_date, ()))) if events.is_available else events,
        )
        for iso_date in sorted(keys)
    }
    if history_coverage.is_available:
        today_stats, estimate_pace, new_pace = _today(config, history_rows, scheduling_date)
        today = ValueState.available(today_stats)
    else:
        today = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)
        estimate_pace = new_pace = None

    try:
        queue: ValueState[QueueStats] = ValueState.available(
            _queue(
                col,
                estimate_pace,
                new_pace,
                scope,
            )
        )
    except Exception:
        queue = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)

    try:
        buried: ValueState[BuriedStats] = ValueState.available(_buried(col, scope))
    except Exception:
        buried = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)

    return replace(provisional, today=today, queue=queue, buried=buried, days=days)


def collect_day_facts(
    col: Any,
    config: Mapping[str, Any],
    selected_date: date,
    scheduling_date: date,
    calendar_today: date,
) -> DayFacts:
    """Collect one date through the same filters and meanings as the dashboard."""
    scope = resolve_filter_scope(col, config)
    visible_start = history_start_date(config, scheduling_date, True)
    history_coverage: ValueState[DateCoverage] = ValueState.available(DateCoverage(
        visible_start.isoformat() if visible_start else "",
        scheduling_date.isoformat(),
    ))
    history_record: Optional[Tuple[int, int, int, Tuple[int, ...]]] = None
    if selected_date <= scheduling_date and history_coverage.value.contains(selected_date.isoformat()):
        try:
            history_record = _history_day_counts(col, scope, selected_date)
        except Exception:
            history_coverage = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)

    heatmap = config["heatmap"]
    forecast_days = max(0, int(heatmap.get("forecast_days", 0)))
    forecast_enabled = forecast_days > 0
    forecast_record: Optional[Tuple[int, Tuple[int, ...]]] = None
    if forecast_enabled:
        forecast_coverage: ValueState[DateCoverage] = ValueState.available(DateCoverage(
            scheduling_date.isoformat(),
            (scheduling_date + timedelta(days=forecast_days - 1)).isoformat(),
        ))
    else:
        forecast_coverage = ValueState.unavailable(AvailabilityReason.FORECAST_DISABLED)
    offset = (selected_date - scheduling_date).days
    if offset == 0 or (offset > 0 and forecast_enabled and offset < forecast_days):
        try:
            forecast_record = _scheduled_due_details_for_day(col, scope, offset)
        except Exception:
            forecast_coverage = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)

    try:
        events: ValueState[Tuple[EventItem, ...]] = ValueState.available(tuple(
            item for item in _events(config, calendar_today) if item.date == selected_date.isoformat()
        ))
    except Exception:
        events = ValueState.unavailable(AvailabilityReason.QUERY_FAILED)
    return _materialize_day_facts(
        selected_date,
        scheduling_date,
        scope,
        history_coverage,
        forecast_coverage,
        history_record,
        forecast_record,
        events,
    )


def collect_day_browse_target(
    col: Any,
    config: Mapping[str, Any],
    selected_date: date,
    scheduling_date: Optional[date] = None,
) -> BrowseTarget:
    """Resolve one exact native Browser target outside the dashboard refresh.

    Counts remain eager because they are visible calendar facts.  Card IDs are
    native-only and are collected lazily for the single day the user opens.
    """

    current = scheduling_date or scheduling_today(int(col.sched.day_cutoff))
    scope = resolve_filter_scope(col, config)
    if selected_date <= current:
        start = history_start_date(config, current, True)
        if start and selected_date < start:
            return BrowseTarget()
        completed, _new_cards, _again, reviewed_ids = _history_day_counts(
            col,
            scope,
            selected_date,
        )
        if completed > 0 and reviewed_ids:
            return _browse_target_for_ids(BrowseTargetKind.REVIEWED, reviewed_ids)
        if selected_date < current:
            return BrowseTarget()
    offset = (selected_date - current).days
    if offset < 0:
        return BrowseTarget()
    heatmap = config["heatmap"]
    forecast_days = max(0, int(heatmap.get("forecast_days", 0)))
    forecast_enabled = forecast_days > 0
    if offset > 0 and (not forecast_enabled or offset >= forecast_days):
        return BrowseTarget()
    _count, due_ids = _scheduled_due_details_for_day(col, scope, offset)
    return (
        _browse_target_for_ids(BrowseTargetKind.DUE, due_ids)
        if due_ids
        else BrowseTarget()
    )


def unavailable_snapshot(
    verse: Optional[VerseContent] = None,
    scheduling_date: str = "",
    day_cutoff_iso: str = "",
    revision: str = "",
) -> DashboardSnapshot:
    """Build a typed full-query failure without zero/error projections."""
    facts = DashboardFacts.unavailable(
        scheduling_date=scheduling_date,
        calendar_date=date.today().isoformat(),
        revision=revision,
        next_rollover=day_cutoff_iso,
    )
    return DashboardSnapshot(
        facts=facts,
        verse=verse or VerseContent(),
    )


def representative_preview_snapshot(reference_date: str = "") -> DashboardSnapshot:
    """Return deterministic, clearly labelled sample facts for Settings only."""

    try:
        scheduling_day = date.fromisoformat(reference_date) if reference_date else date.today()
    except (TypeError, ValueError):
        scheduling_day = date.today()
    event_day = scheduling_day + timedelta(days=11)
    event = EventItem(
        "settings-preview-event",
        "Pediatrics review",
        event_day.isoformat(),
        11,
    )
    days: Dict[str, DayFacts] = {}
    for offset in range(-28, 91):
        current = scheduling_day + timedelta(days=offset)
        relation = (
            DayRelation.PAST
            if offset < 0
            else DayRelation.FUTURE
            if offset > 0
            else DayRelation.CURRENT
        )
        completed = max(0, 186 - abs(offset) * 7) if offset <= 0 else 0
        due = 0 if offset < 0 else 26 + (offset * 19) % 118
        history_unavailable = ValueState.unavailable(
            AvailabilityReason.HISTORY_OUT_OF_RANGE
        )
        forecast_unavailable = ValueState.unavailable(
            AvailabilityReason.FORECAST_OUT_OF_RANGE
        )
        days[current.isoformat()] = DayFacts(
            date=current.isoformat(),
            scheduling_date=scheduling_day.isoformat(),
            relation=relation,
            reviews_completed=(
                ValueState.available(completed)
                if offset <= 0
                else history_unavailable
            ),
            new_cards_studied=(
                ValueState.available(max(0, 14 - abs(offset) // 3))
                if offset <= 0
                else history_unavailable
            ),
            reviews_due=(
                ValueState.available(due)
                if offset >= 0
                else forecast_unavailable
            ),
            again_count=(
                ValueState.available(max(0, 9 - abs(offset) // 2))
                if offset <= 0
                else history_unavailable
            ),
            events=ValueState.available((event,) if current == event_day else ()),
            domain_state=(
                DayDomainState.TROUBLE
                if offset <= 0 and completed
                else DayDomainState.FUTURE_DUE
                if due
                else DayDomainState.NO_DUE
            ),
        )
    facts = DashboardFacts(
        scheduling_date=scheduling_day.isoformat(),
        calendar_date=scheduling_day.isoformat(),
        revision="settings-preview-sample-v1",
        next_rollover="{}T04:00:00".format(
            (scheduling_day + timedelta(days=1)).isoformat()
        ),
        today=ValueState.available(TodayStats(186, 14, 4_920, 26.5)),
        queue=ValueState.available(QueueStats(32, 14, 78, 124, 3_480)),
        buried=ValueState.available(BuriedStats(2, 1, 4)),
        events=ValueState.available((event,)),
        last_seven_days=ValueState.available(
            LastSevenDaysStats(
                cards_studied=1_214,
                new_cards_studied=148,
                seconds=28_800,
                retention=RateMetric.from_counts(1_008, 1_214),
                again_rate=RateMetric.from_counts(206, 1_214),
            )
        ),
        long_term=ValueState.available(
            LongTermStats(
                average_reviews_per_active_day=214,
                active_days_percent=86,
                longest_streak=73,
                current_streak=19,
                lifetime_retention=RateMetric.from_counts(68_420, 82_640),
                lifetime_cards_studied=82_640,
            )
        ),
        history_coverage=ValueState.available(
            DateCoverage("", scheduling_day.isoformat())
        ),
        forecast_coverage=ValueState.available(
            DateCoverage(
                scheduling_day.isoformat(),
                (scheduling_day + timedelta(days=90)).isoformat(),
            )
        ),
        due_load_reference=132.0,
        days=days,
    )
    return DashboardSnapshot(
        facts=facts,
        verse=VerseContent(
            "For God has not given us a spirit of fear and timidity, but of power, love, and self-discipline.",
            "2 Timothy 1:7 (NLT)",
        ),
    )


def collect_snapshot(col: Any, config: Mapping[str, Any], verse: VerseContent) -> DashboardSnapshot:
    """Collect the canonical facts and presentation-only verse content."""
    facts = collect_dashboard_facts(col, config)
    return DashboardSnapshot(
        facts=facts,
        verse=verse,
    )
