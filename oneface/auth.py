from django.contrib.auth import authenticate, get_user_model


def authenticate_username(request, username, password):
    """authenticate(), but 'lazizbek' also finds the user 'Lazizbek'."""
    user = authenticate(request, username=username, password=password)
    if user is None and username:
        match = get_user_model().objects.filter(username__iexact=username).first()
        if match and match.username != username:
            user = authenticate(request, username=match.username, password=password)
    return user
