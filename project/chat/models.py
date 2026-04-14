from django.db import models
from django.conf import settings

class ChatRoom(models.Model):
    users = models.ManyToManyField(settings.AUTH_USER_MODEL)

class Message(models.Model):
    room = models.ForeignKey(ChatRoom, on_delete=models.CASCADE)