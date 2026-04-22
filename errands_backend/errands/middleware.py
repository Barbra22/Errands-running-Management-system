from django.utils.deprecation import MiddlewareMixin

class CustomCSRFMiddleware(MiddlewareMixin):
    """
    Custom middleware that exempts /api/ endpoints from CSRF checks.
    """
    def process_request(self, request):
        # Exempt API endpoints from CSRF
        if request.path.startswith('/api/'):
            request.META['CSRF_COOKIE_NEEDS_UPDATE'] = True
            request.META['CSRF_EXEMPT'] = True
        return None
