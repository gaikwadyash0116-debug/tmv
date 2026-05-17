def notifications(request):
    if request.user.is_authenticated:
        all_notifications = request.user.notifications.all()

        return {
            "nav_notifications": all_notifications[:10],
            "nav_unread_count": all_notifications.filter(is_read=False).count(),
        }

    return {
        "nav_notifications": [],
        "nav_unread_count": 0,
    }