from rest_framework.routers import DefaultRouter

from .views import OnboardingRequestViewSet

router = DefaultRouter()
router.register(r"requests", OnboardingRequestViewSet, basename="request")

urlpatterns = router.urls
