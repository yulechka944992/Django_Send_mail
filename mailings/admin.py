from django.contrib import admin
from .models import Message, Campaign, Attempt

admin.site.register(Message)
admin.site.register(Campaign)
admin.site.register(Attempt)