from django.db.models.signals import post_save
from django.dispatch import receiver
from django.contrib.auth.models import User

from .models import Profile, Client, Runner

@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)

@receiver(post_save, sender=Profile)
def create_client_or_runner(sender, instance, created, **kwargs):
    
        if instance.is_client:
            Client.objects.get_or_create(profile=instance)
        if instance.is_runner:
            Runner.objects.get_or_create(profile=instance)