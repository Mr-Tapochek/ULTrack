
from django.contrib.auth.signals import user_logged_in
from django.contrib.sessions.models import Session
from django.dispatch import receiver
from .models import Profile

@receiver(user_logged_in)
def kick_previous_session(sender, request, user, **kwargs):
    profile, _ = Profile.objects.get_or_create(user=user)
    if profile.session_key:
        Session.objects.filter(session_key=profile.session_key).delete()
    profile.session_key = request.session.session_key
    profile.save()