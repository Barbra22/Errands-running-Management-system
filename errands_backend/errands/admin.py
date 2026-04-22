from django.contrib import admin
from.models import Profile, Client, Runner, Errand, Payment, Rating

# Register your models here.
admin.site.register(Profile)
admin.site.register(Errand)
admin.site.register(Client)
admin.site.register(Runner)
admin.site.register(Payment)
admin.site.register(Rating)