from .insights import summary
from collections import Counter
import csv, re, cv2
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4
from django.contrib.auth.decorators import login_required
from django.core.files import File
from django.http import FileResponse, HttpResponse, JsonResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST
from django.db.models import Q
from .models import Recording, Event
from .engine import analyze

queue = ThreadPoolExecutor(max_workers=1)


def search(q, events):
    terms = re.findall(r"[a-z0-9]+", q.lower())
    synonyms = {
        "crowds": "crowd",
        "crowding": "crowd",
        "loiter": "loitering",
        "waiting": "loitering",
        "intrusion": "restricted",
        "zone": "restricted",
        "entered": "restricted",
        "people": "person",
        "persons": "person",
        "bags": "bag",
        "unattended": "abandoned",
        "cars": "car",
        "vehicles": "vehicle",
    }
    for term in terms:
        if (
            term
            in "show me find all the events incidents where a an was were in at from of for and is any did there who with alerts after before seconds second s severity video on has been".split()
            or term.isdigit()
        ):
            continue
        word = synonyms.get(term, term)
        if word in ("vehicle", "bag"):
            events = events.filter(
                detail__iregex=(
                    r"^(car|truck|bus|motorcycle|bicycle)"
                    if word == "vehicle"
                    else r"^(handbag|suitcase|backpack)"
                )
            )
        else:
            events = events.filter(
                Q(title__icontains=word)
                | Q(detail__icontains=word)
                | Q(level__iexact=word)
                | Q(recording__name__icontains=word)
                | Q(recording__source__iexact=word)
            )
    for op, num in re.findall(r"(after|before)\s+(\d+)", q.lower()):
        events = events.filter(**{("at__gt" if op == "after" else "at__lt"): int(num)})
    return events


@login_required
def home(request):
    latest = Event.objects.order_by("-pk").values_list("pk", flat=True).first() or 0
    clips = Recording.objects.defer("tracks").order_by("-pk")
    active = (
        clips.exclude(status="Complete").exclude(status__startswith="Failed").exists()
    )
    q = request.GET.get("q", "")[:120]
    selected = request.GET.get("clip", "")
    events = (
        Event.objects.select_related("recording")
        .defer("recording__tracks")
        .order_by("-recording_id", "at", "pk")
    )
    if selected.isdigit():
        events = events.filter(recording_id=selected)
    events = search(q, events)
    if "csv" in request.GET:
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="incident-report.csv"'
        w = csv.writer(response)
        w.writerow(
            [
                "Recording",
                "Source",
                "Offset seconds",
                "Event",
                "Severity",
                "Summary",
                "Reviewed",
                "Evidence",
            ]
        )
        for e in events:
            w.writerow(
                [
                    "'" + e.recording.name,
                    e.recording.source,
                    e.at,
                    e.title,
                    e.level,
                    e.detail,
                    e.reviewed,
                    request.build_absolute_uri(f"/photo/{e.pk}/"),
                ]
            )
        return response
    return render(
        request,
        "home.html",
        dict(
            clips=clips,
            latest=latest,
            overview=summary(events),
            breakdown=Counter(events.values_list("title", flat=True)).most_common(),
            levels=Counter(events.values_list("level", flat=True)).most_common(),
            active=active,
            q=q,
            selected=selected,
            events=events,
            high=events.filter(level="High", reviewed=False).count(),
            alerts=events.exclude(level="Info").count(),
        ),
    )


@login_required
@require_POST
def upload(request):
    if not request.user.has_perm("desk.add_recording"):
        return HttpResponse(status=403)
    demo = "demo" in request.POST
    f = File(open("sample_videos/demo.mp4", "rb")) if demo else request.FILES.get("video")
    if (
        not f
        or f.size > 150 * 1024**2
        or Path(f.name).suffix.lower() not in [".mp4", ".avi", ".mov", ".mkv", ".webm"]
    ):
        return HttpResponseBadRequest("Select a supported video under 150 MB.")
    try:
        zone = [int(request.POST[k]) / 100 for k in "abcd"]
        crowd, dwell = int(request.POST["crowd"]), int(request.POST["dwell"])
        if not (
            0 <= zone[0] < zone[2] <= 1
            and 0 <= zone[1] < zone[3] <= 1
            and 2 <= crowd <= 100
            and 1 <= dwell <= 3600
        ):
            raise ValueError
    except (KeyError, ValueError):
        return HttpResponseBadRequest("Invalid zone or thresholds.")
    r = Recording(
        name=(
            "Bus stop · simulated pan"
            if demo
            else (request.POST.get("name") or f.name)[:90]
        ),
        source=(
            "Demo"
            if demo
            else ("Drone" if request.POST.get("source") == "Drone" else "CCTV")
        ),
        rules=dict(zone=zone, crowd=crowd, dwell=dwell),
    )
    r.video.save(uuid4().hex + Path(f.name).suffix, f, save=False)
    cap = cv2.VideoCapture(r.video.path)
    valid = cap.read()[0]
    cap.release()
    if not valid:
        r.video.delete(save=False)
        return HttpResponseBadRequest("Cannot decode this file. Try H.264 MP4.")
    r.save()
    queue.submit(analyze, r.pk)
    return redirect("/?clip=" + str(r.pk))


@login_required
def media(request, kind, pk):
    if kind == "photo":
        return FileResponse(
            get_object_or_404(Event, pk=pk).photo.open(), content_type="image/jpeg"
        )
    r = get_object_or_404(Recording, pk=pk)
    if kind == "play":
        return render(
            request,
            "play.html",
            {
                "clip": r,
                "overview": summary(r.event_set.all()),
                "events": r.event_set.order_by("at", "pk"),
            },
        )
    if kind == "tracks":
        return JsonResponse(dict(rules=r.rules, seconds=r.seconds, tracks=r.tracks))
    return FileResponse(r.video.open(), as_attachment=True)


@login_required
@require_POST
def review(request, pk):
    if not request.user.has_perm("desk.change_event"):
        return HttpResponse(status=403)
    Event.objects.filter(pk=pk).update(reviewed=True)
    return redirect("/")
