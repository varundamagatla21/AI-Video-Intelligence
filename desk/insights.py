"""Local intent retrieval and event-grounded answers."""

import re, math
from collections import Counter
from django.db.models import Count
from .models import Event

EXAMPLES = {
    "Restricted entry": "restricted entry|zone intrusion|entered restricted area|crossed boundary|entries|trespassing|intrusions|someone inside",
    "Crowd formation": "crowd|crowds|crowding|groups|gathering|crowd formation",
    "Possible loitering": "loiter|loitering|waiting|lingering|standing still|stayed",
    "Possible abandoned object": "abandoned objects|unattended bags|abandoned bag|left luggage|suitcase unattended",
    "people": "people|person|persons|pedestrians|workers|humans",
    "vehicles": "vehicles|vehicle|traffic|cars|car|bus|trucks|bicycles|bicycle|truck|motorcycle",
    "alerts": "alerts|alert|incidents|alarms|warnings|high severity|unreviewed|open|medium",
    "overview": "summary|summarize|overview|what happened|events|report|everything|detections",
}


def tokens(s):
    return set(re.findall("[a-z]+", s.lower()))


samples = [
    (key, tokens(s)) for key, lines in EXAMPLES.items() for s in lines.split("|")
]
df = Counter(word for _, words in samples for word in words)


def intent(question):
    if tokens(question) & {
        "entered",
        "enter",
        "entering",
        "entry",
        "zone",
        "restricted",
        "intrusion",
        "entries",
    }:
        return "Restricted entry"
    words = tokens(question) & df.keys()

    def weight(ws):
        return sum(math.log(1 + len(samples) / df[w]) ** 2 for w in ws)

    def score(sample):
        _, example = sample
        return weight(words & example) / math.sqrt(max(1, weight(example)))

    return max(samples, key=score)[0] if words else None


def summary(events):
    counts = Counter(events.values_list("level", flat=True))
    alerts = events.exclude(level="Info")
    n = counts["High"] + counts["Medium"]
    first = alerts.order_by("recording_id", "at").first()
    line = f"{sum(counts.values())} events include {n} alerts ({counts['High']} high, {counts['Medium']} medium)."
    if first:
        types = (
            alerts.order_by()
            .values("title")
            .annotate(total=Count("pk"))
            .order_by("-total", "title")
        )
        line += (
            " Most frequent alert: " + types[0]["title"] + f" ({types[0]['total']})."
        )
        if not events.exclude(recording_id=first.recording_id).exists():
            line += f" First alert at +{first.at:.2f}s."
    return line


def answer(question, clip):
    events = Event.objects.all()
    if clip:
        events = events.filter(recording_id=clip)
    q = question.lower()
    words = tokens(q)
    key = intent(q)
    if not key:
        return {
            "text": "Try “What happened?”, “When was the crowd detected?” or “How many vehicles?”",
            "hits": [],
        }
    for op, n in re.findall(r"(after|before)\s+(\d+(?:\.\d+)?)", q):
        events = events.filter(**{("at__gt" if op == "after" else "at__lt"): float(n)})
    if "high" in words:
        events = events.filter(level="High")
    if "medium" in words:
        events = events.filter(level="Medium")
    if words & {"open", "unreviewed"}:
        events = events.filter(reviewed=False)
    if key == "overview":
        line = summary(events)
    else:
        if key in ("people", "vehicles"):
            names = (
                ["person"]
                if key == "people"
                else ["car", "bus", "truck", "motorcycle", "bicycle"]
            )
            chosen = [x for x in names if words & {x, x + "s", x + "es"}] or names
            events = events.filter(
                title="Object detected", detail__iregex="^(" + "|".join(chosen) + ") "
            )
            line = f"{events.count()} {', '.join(chosen)} track IDs first observed. IDs can change or repeat across recordings."
        else:
            if key == "alerts":
                events = events.exclude(level="Info")
            else:
                events = events.filter(title=key)
            line = f"{events.count()} matching events for “{key}”."
    hits = []
    for e in (
        events.select_related("recording")
        .defer("recording__tracks")
        .order_by("-recording_id", "at")[:5]
    ):
        hits.append(
            dict(
                label=f"{e.recording.name} · +{e.at:.2f}s · {e.title}",
                url=(
                    f"/play/{e.recording_id}/?t={e.at}"
                    if e.recording.status == "Complete"
                    else f"/photo/{e.pk}/"
                ),
            )
        )
    return dict(text=line, hits=hits)
