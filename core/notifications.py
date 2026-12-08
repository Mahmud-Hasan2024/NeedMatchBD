from .models import Notification


def notify(user, title, message, url=""):
    if user and getattr(user, "is_active", True):
        return Notification.objects.create(user=user, title=title, message=message, url=url)
    return None
