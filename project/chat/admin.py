from django.contrib import admin
from .models import Conversation, Message, ConversationParticipant, GroupAnnouncement

# Register your models here.
admin.site.register(Conversation)
admin.site.register(Message)
admin.site.register(ConversationParticipant)
admin.site.register(GroupAnnouncement)