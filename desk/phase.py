from threading import Lock
import cv2, numpy as np
from django.http import JsonResponse, HttpResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.http import require_POST
from django.db import transaction
from .models import Recording, Event
from .insights import answer


@login_required
@require_POST
def manage(request, pk):
    action = request.POST.get("action")
    perm = {"rename": "change_recording", "delete": "delete_recording"}.get(action)
    if not perm or not request.user.has_perm("desk." + perm):
        return HttpResponse(status=403)
    with transaction.atomic():
        r = get_object_or_404(
            Recording.objects.select_for_update().defer("tracks"), pk=pk
        )
        if action == "rename":
            name = request.POST.get("name", "").strip()
            if not 1 <= len(name) <= 90:
                return HttpResponseBadRequest("Enter a name (1–90 characters).")
            r.name = name
            r.save(update_fields=["name"])
        else:
            if request.POST.get("confirm") != "DELETE" or not (
                r.status == "Complete" or r.status.startswith("Failed")
            ):
                return HttpResponseBadRequest(
                    "Wait for completion and type DELETE to confirm."
                )
            files = [r.video] + [e.photo for e in r.event_set.all()]
            r.delete()

            def cleanup():
                for f in files:
                    if f and not (
                        Recording.objects.filter(video=f.name).exists()
                        or Event.objects.filter(photo=f.name).exists()
                    ):
                        f.storage.delete(f.name)

            transaction.on_commit(cleanup, robust=True)
    return redirect("/")


@login_required
@require_POST
def ask(request):
    clip = request.POST.get("clip", "")
    if clip and (not clip.isdecimal() or len(clip) > 12):
        return HttpResponseBadRequest()
    return JsonResponse(answer(request.POST.get("q", "")[:180], clip))


@login_required
def pulse(request):
    since = request.GET.get("since", "0")
    if not since.isdecimal() or len(since) > 16:
        return HttpResponseBadRequest()
    rows = (
        Event.objects.filter(pk__gt=since)
        .exclude(level="Info")
        .order_by("pk")
        .values("pk", "recording__name", "at", "level", "title")[:30]
    )
    jobs = Recording.objects.exclude(status="Complete").exclude(
        status__startswith="Failed"
    )
    return JsonResponse(dict(alerts=list(rows), jobs=list(jobs.values("id", "status"))))


lock = Lock()
detector = None


@login_required
@permission_required("desk.add_recording", raise_exception=True)
def camera(request):
    global detector
    if request.method == "GET":
        return render(request, "camera.html")
    if (
        request.method != "POST"
        or request.content_type != "image/jpeg"
        or not 0 < len(request.body) <= 600000
    ):
        return HttpResponseBadRequest()
    frame = cv2.imdecode(np.frombuffer(request.body, np.uint8), cv2.IMREAD_COLOR)
    if frame is None or max(frame.shape[:2]) > 1280:
        return HttpResponseBadRequest()
    with lock:
        if detector is None:
            from ultralytics import YOLO

            detector = YOLO("yolo11n.pt")
        result = detector.predict(frame, imgsz=480, conf=0.4, verbose=False)[0]
        boxes = [
            [
                *box.xyxyn[0].tolist(),
                detector.names[int(box.cls.item())],
                round(box.conf.item(), 2),
            ]
            for box in result.boxes
        ]
    return JsonResponse({"boxes": boxes})
