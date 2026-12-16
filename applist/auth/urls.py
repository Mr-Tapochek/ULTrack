from django.urls import path
from . import views

urlpatterns = [
    path('register/', views.register_view, name='register'),
    path('login/', views.login_view, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('agreement/', views.agreement_view, name='agreement'),
    path('withdraw-consent/', views.withdraw_consent_view, name='withdraw_consent'),
]
