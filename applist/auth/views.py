from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.sessions.models import Session
from django.db import transaction
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from .forms import UserRegisterForm, WithdrawConsentForm


def _data_operator_context():
    return {
        'operator_name': settings.ULTRACK_DATA_OPERATOR,
        'operator_contact': settings.ULTRACK_DATA_CONTACT,
    }


def register_view(request):
    if request.method == 'POST':
        form = UserRegisterForm(request.POST)
        if form.is_valid():
            form.save()
            return redirect('login')
    else:
        form = UserRegisterForm()
    return render(request, 'register.html', {'form': form, **_data_operator_context()})


def login_view(request):
    next_url = request.POST.get('next') if request.method == 'POST' else request.GET.get('next')
    if not url_has_allowed_host_and_scheme(next_url, {request.get_host()}, require_https=request.is_secure()):
        next_url = ''
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            login(request, form.get_user())
            return HttpResponseRedirect(next_url) if next_url else redirect('map')
    else:
        form = AuthenticationForm(request)

    return render(request, 'login.html', {'form': form, 'next': next_url})


def logout_view(request):
    logout(request)
    return redirect('login')


@require_GET
@never_cache
def agreement_view(request):
    return render(request, 'agreement.html', _data_operator_context())


@login_required(login_url='login')
@require_http_methods(['GET', 'POST'])
@never_cache
def withdraw_consent_view(request):
    form = WithdrawConsentForm(request.user, request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        profile = getattr(request.user, 'profile', None)
        with transaction.atomic():
            if profile and profile.session_key:
                Session.objects.filter(session_key=profile.session_key).delete()
            request.user.delete()  # Profile and VehiclePosition are deleted by cascade.
            logout(request)
        messages.success(request, 'Согласие отозвано. Учётная запись и связанные данные удалены из базы сайта.')
        return redirect('agreement')

    return render(request, 'withdraw_consent.html', {'form': form})
