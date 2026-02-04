from django.urls import path
from .views import upload_segment

urlpatterns = [
    path("upload/segment/", upload_segment),
]
