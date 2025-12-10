from django.contrib import admin
from django.urls import path, include
from rest_framework import routers
from tracker.api import ExpenseViewSet

router = routers.DefaultRouter()
router.register(r'api/expenses', ExpenseViewSet, basename='expense-api')

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('tracker.urls')),   # all app routes live in tracker/urls.py
] + router.urls

