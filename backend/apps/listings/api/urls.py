from django.urls import path

from . import views

urlpatterns = [
    path("upload-url/", views.UploadUrlView.as_view(), name="media-upload-url"),
    path("<uuid:media_id>/", views.MediaDetailView.as_view(), name="media-detail"),
    path("<uuid:media_id>/complete/", views.MediaCompleteView.as_view(), name="media-complete"),
]
