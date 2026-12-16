from django.urls import path
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from desk import views, phase

urlpatterns = [
    path("camera/", phase.camera),
    path("ask/", phase.ask),
    path("pulse/", phase.pulse),
    path("manage/<int:pk>/", phase.manage),
    path("", views.home),
    path("admin/", admin.site.urls),
    path("login/", LoginView.as_view(template_name="login.html")),
    path("logout/", LogoutView.as_view()),
    path("upload/", views.upload),
    path("review/<int:pk>/", views.review),
    path("<str:kind>/<int:pk>/", views.media),
]
