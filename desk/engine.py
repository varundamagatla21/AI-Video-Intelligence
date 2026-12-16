import cv2, math, traceback
from collections import defaultdict
from uuid import uuid4
from django.core.files.base import ContentFile
from django.db import connections
from .models import Recording, Event


class Continuity:
    """Reconnect a short tracker gap only for an unambiguous overlapping box."""

    def __init__(self):
        self.last = {}
        self.alias = {}
        self.number = 0

    def resolve(self, t, rows):
        self.last = {i: r for i, r in self.last.items() if t - r[0] <= 0.65}
        self.alias = {raw: i for raw, i in self.alias.items() if i in self.last}
        assigned = {}
        used = set()
        for raw, label, x, y, w, h in rows:
            i = self.alias.get(raw)
            if i and self.last[i][1] == label and i not in used:
                assigned[raw] = i
                used.add(i)
        candidates = {}
        for raw, label, x, y, w, h in rows:
            if raw in assigned:
                continue
            matches = []
            for i, (_, kind, a, b, c, d) in self.last.items():
                if i in used or kind != label:
                    continue
                if (
                    0.7 * c < w < 1.4 * c
                    and 0.7 * d < h < 1.4 * d
                    and abs(x - a) < 0.35 * c
                    and abs(y - b) < 0.3 * d
                ):
                    matches.append(i)
            candidates[raw] = matches
        for raw, label, x, y, w, h in rows:
            if raw not in assigned:
                options = candidates[raw]
                if (
                    len(options) == 1
                    and sum(options[0] in ids for ids in candidates.values()) == 1
                ):
                    assigned[raw] = options[0]
                else:
                    self.number += 1
                    assigned[raw] = self.number
            self.last[assigned[raw]] = (t, label, x, y, w, h)
        self.alias = {
            raw: i for raw, i in self.alias.items() if i not in assigned.values()
        }
        self.alias.update(assigned)
        return assigned


class Rules:
    def __init__(self, config):
        self.c = config
        self.state = {}
        self.crowded = False

    def step(self, t, objects):
        people = [p for p in objects if p[1] == "person"]
        crowded = len(people) >= self.c["crowd"]
        if crowded and not self.crowded:
            yield "Crowd formation", "Medium", f"{len(people)} people visible together."
        if crowded:
            self.last_crowd = t
            self.crowded = True
        elif t - getattr(self, "last_crowd", -2) > 0.8:
            self.crowded = False
        for i, label, x, y in objects:
            a, b, c, d = self.c["zone"]
            inside = a <= x <= c and b <= y <= d
            if i not in self.state:
                yield "Object detected", "Info", f"{label.capitalize()} #{i} first observed."
            old = self.state.get(i)
            if not old or t - old["last"] > 1:
                old = self.state[i] = dict(
                    last=t, inside=False, start=t, anchor=(x, y), sent=False
                )
            old["last"] = t
            if label == "person" and inside and not old["inside"]:
                yield "Restricted entry", "High", f"Person #{i} observed inside the marked zone."
            if inside:
                old["inside"] = True
                old["last_inside"] = t
            elif t - old.get("last_inside", -1) >= 0.45:
                old["inside"] = False
            bag = label in ("backpack", "suitcase", "handbag")
            if not bag and label != "person":
                continue
            nearby = bag and any(math.dist((x, y), p[2:]) < 0.18 for p in people)
            if nearby or math.dist(old["anchor"], (x, y)) > 0.08:
                old.update(start=t, anchor=(x, y), sent=False)
            elapsed = t - old["start"]
            if not old["sent"] and elapsed >= self.c["dwell"]:
                old["sent"] = True
                yield ("Possible abandoned object" if bag else "Possible loitering"), (
                    "High" if bag else "Medium"
                ), f"{label.capitalize()} #{i} stayed near one location for {elapsed:.1f}s." + (
                    " No person detected nearby." if bag else ""
                )


def analyze(pk):
    cap = None
    try:
        r = Recording.objects.get(pk=pk)
        update = Recording.objects.filter(pk=pk).update
        update(status="Loading YOLO11")
        from ultralytics import YOLO

        model = YOLO("yolo11n.pt")
        cap = cv2.VideoCapture(r.video.path)
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if not 0 < fps <= 500:
            raise ValueError("Invalid frame rate")
        rules = Rules(r.rules)
        continuity = Continuity()
        tracks = defaultdict(list)
        n = 0
        while cap.grab():
            n += 1
            if (n - 1) % max(1, round(fps / 8)):
                continue
            ok, frame = cap.retrieve()
            if not ok:
                raise ValueError("Unreadable frame")
            t = round((n - 1) / fps, 3)
            result = model.track(
                frame, tracker="bytetrack.yaml", persist=True, verbose=False, conf=0.10
            )[0]
            objects = []
            if result.boxes.id is not None:
                boxes = []
                for box in result.boxes:
                    prior = continuity.last.get(
                        continuity.alias.get(int(box.id.item()))
                    )
                    same = (
                        prior
                        and t - prior[0] <= 0.65
                        and prior[1] == model.names[int(box.cls.item())]
                    )
                    if same or box.conf.item() >= 0.35:
                        boxes.append(box)
                ids = continuity.resolve(
                    t,
                    [
                        (
                            int(box.id.item()),
                            model.names[int(box.cls.item())],
                            *map(float, box.xywhn[0]),
                        )
                        for box in boxes
                    ],
                )
                for box in boxes:
                    i = ids[int(box.id.item())]
                    label = model.names[int(box.cls.item())]
                    x, y = map(float, box.xywhn[0, :2])
                    objects.append((i, label, x, y))
                    tracks[str(i)].append(
                        [
                            t,
                            round(x, 4),
                            round(y, 4),
                            label,
                            round(box.conf.item(), 3),
                            *[round(float(v), 5) for v in box.xywhn[0, 2:]],
                        ]
                    )
            events = list(rules.step(t, objects))
            if events:
                img = frame.copy()
                for ident, label, x, y in objects:
                    _, _, _, _, confidence, bw, bh = tracks[str(ident)][-1]
                    H, W = img.shape[:2]
                    left, top = int((x - bw / 2) * W), int((y - bh / 2) * H)
                    cv2.rectangle(
                        img,
                        (left, top),
                        (int((x + bw / 2) * W), int((y + bh / 2) * H)),
                        (90, 235, 140),
                        2,
                    )
                    cv2.putText(
                        img,
                        f"{label} #{ident} {confidence:.0%}",
                        (left, max(18, top - 4)),
                        0,
                        0.55,
                        (90, 235, 140),
                        2,
                    )
                h, w = img.shape[:2]
                a, b, c, d = [int(k * v) for k, v in zip(r.rules["zone"], [w, h, w, h])]
                cv2.rectangle(img, (a, b), (c, d), (40, 90, 255), 3)
                data = cv2.imencode(".jpg", img)[1].tobytes()
                for title, level, detail in events:
                    Event.objects.create(
                        recording=r,
                        at=t,
                        title=title,
                        level=level,
                        detail=detail,
                        photo=ContentFile(data, name=uuid4().hex + ".jpg"),
                    )
            if n == 1 or n % max(1, round(fps / 8) * 10) == 1:
                update(status=f"Analyzing · {t:g}s of {count/fps:.1f}s")
        if not n:
            raise ValueError("Empty video")
        update(status="Complete", seconds=n / fps, tracks=dict(tracks))
    except Exception as exc:
        traceback.print_exc()
        Recording.objects.filter(pk=pk).update(status=("Failed · " + str(exc))[:230])
    finally:
        if cap is not None:
            cap.release()
        connections.close_all()
