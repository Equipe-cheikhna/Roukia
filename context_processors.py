from .translations import get_site_text


def site_text(request):
    return {"site_text": get_site_text(request.LANGUAGE_CODE)}
