from django.test import TestCase
from django.contrib.auth.models import User
from .engine import Rules
from .models import Recording, Event

config = dict(zone=[0.2, 0.2, 0.8, 0.8], crowd=2, dwell=4)


class Workflow(TestCase):
    def test_roles(self):
        self.assertEqual(self.client.get("/photo/1/").status_code, 302)
        self.client.force_login(User.objects.create_user("reader"))
        self.assertEqual(self.client.post("/upload/").status_code, 403)
        self.assertEqual(self.client.post("/review/1/").status_code, 403)
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_search(self):
        self.client.force_login(User.objects.create_superuser("tester"))
        r = Recording.objects.create(name="Gate", rules=config, source="CCTV")
        e = Event.objects.create(
            recording=r,
            at=5,
            title="Restricted entry",
            level="High",
            detail="Person #1 observed.",
        )
        self.assertContains(
            self.client.get("/", {"q": "show intrusion after 2 seconds", "csv": 1}),
            "Restricted entry",
        )
        self.assertNotContains(
            self.client.get("/", {"q": "before 3 seconds", "csv": 1}),
            "Restricted entry",
        )
        self.client.post(f"/review/{e.pk}/")
        e.refresh_from_db()
        self.assertTrue(e.reviewed)

    def test_rules(self):
        engine = Rules(config)
        items = [
            (1, "person", 0.3, 0.3),
            (2, "person", 0.1, 0.1),
            (3, "backpack", 0.9, 0.9),
        ]
        titles = [title for t in range(6) for title, _, _ in engine.step(t, items)]
        for name in [
            "Restricted entry",
            "Crowd formation",
            "Possible abandoned object",
        ]:
            self.assertEqual(titles.count(name), 1)
        self.assertEqual(titles.count("Possible loitering"), 2)

    def test_attended(self):
        engine = Rules(config)
        for t in range(10):
            events = list(
                engine.step(t, [(1, "person", 0.5, 0.5), (2, "handbag", 0.5, 0.53)])
            )
            self.assertFalse(any("abandoned" in x[0] for x in events))


class PhaseTwo(TestCase):
    def setUp(self):
        self.r = Recording.objects.create(
            name="Gate", source="CCTV", rules=config, status="Complete"
        )
        self.e = Event.objects.create(
            recording=self.r,
            at=1.5,
            title="Restricted entry",
            level="High",
            detail="Person #1",
        )
        self.client.force_login(User.objects.create_superuser("owner"))

    def test_short_gap(self):
        from .engine import Continuity

        c = Continuity()

        def row(i, x):
            return (i, "person", x, 0.3, 0.2, 0.4)

        self.assertEqual(
            c.resolve(0, [row(8, 0.3)])[8], c.resolve(0.4, [row(16, 0.32)])[16]
        )
        self.assertNotEqual(c.resolve(2, [row(24, 0.32)])[24], 1)
        self.assertEqual(
            len(set(c.resolve(2.1, [row(25, 0.32), row(26, 0.33)]).values())), 2
        )

    def test_reentry(self):
        r = Rules(config)
        titles = [
            title
            for t, x in [(0, 0.4), (0.1, 0.1), (0.2, 0.4), (0.8, 0.1), (1, 0.4)]
            for title, _, _ in r.step(t, [(1, "person", x, 0.4)])
        ]
        self.assertEqual(titles.count("Restricted entry"), 2)

    def test_management(self):
        url = f"/manage/{self.r.pk}/"
        self.client.post(url, {"action": "rename", "name": "North"})
        self.r.refresh_from_db()
        self.assertEqual(self.r.name, "North")
        self.assertEqual(self.client.post(url, {"action": "delete"}).status_code, 400)
        self.assertEqual(
            self.client.post(
                url, {"action": "delete", "confirm": "DELETE"}
            ).status_code,
            302,
        )
        self.assertFalse(Event.objects.exists())

    def test_access(self):
        self.client.force_login(User.objects.create_user("viewer"))
        self.assertEqual(self.client.get("/camera/").status_code, 403)
        self.assertEqual(
            self.client.post(
                f"/manage/{self.r.pk}/", {"action": "delete", "confirm": "DELETE"}
            ).status_code,
            403,
        )

    def test_notifications_and_chat(self):
        self.assertEqual(
            self.client.get("/pulse/").json()["alerts"][0]["level"], "High"
        )
        self.assertFalse(
            self.client.get("/pulse/", {"since": self.e.pk}).json()["alerts"]
        )
        for q, count in [
            ("How many people entered the zone?", 1),
            ("High alerts after 2 seconds", 0),
            ("crowd", 0),
        ]:
            self.assertEqual(
                len(
                    self.client.post("/ask/", {"clip": self.r.pk, "q": q}).json()[
                        "hits"
                    ]
                ),
                count,
            )
