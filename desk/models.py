from django.db import models


class Recording(models.Model):
    name = models.CharField(max_length=90)
    source = models.CharField(max_length=10)
    video = models.FileField(upload_to="clips")
    created = models.DateTimeField(auto_now_add=True)
    rules = models.JSONField()
    status = models.CharField(max_length=240, default="Queued")
    seconds = models.FloatField(default=0)
    tracks = models.JSONField(default=dict)


class Event(models.Model):
    recording = models.ForeignKey(Recording, on_delete=models.CASCADE)
    at = models.FloatField()
    title = models.CharField(max_length=100)
    level = models.CharField(max_length=12)
    detail = models.TextField()
    photo = models.FileField(upload_to="frames")
    reviewed = models.BooleanField(default=False)
