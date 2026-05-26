# core/views.py

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.shortcuts import render, redirect


def home(request):
    return render(request, "home.html")


def dashboard(request):
    return render(request, "dashboard.html")


def login_page(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    if request.method == "POST":
        username = request.POST.get("username", "").strip()
        password = request.POST.get("password", "")

        user = authenticate(request, username=username, password=password)

        if user is None:
            messages.error(request, "Invalid username or password.")
            return redirect("login_page")

        login(request, user)
        messages.success(request, "You logged in successfully.")
        return redirect("dashboard")

    return render(request, "login.html")


def logout_page(request):
    logout(request)
    messages.success(request, "You logged out successfully.")
    return redirect("login_page")