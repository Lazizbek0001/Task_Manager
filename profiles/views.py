# profiles/views.py
from django.shortcuts import render, redirect
from django.http import JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.views.decorators.csrf import csrf_exempt
import json


# ====================== LOGIN PAGE ======================
def login_page(request):
    """Render Login HTML Page"""
    if request.user.is_authenticated:
        return redirect('home')        # Redirect to homepage if already logged in
    
    return render(request, 'profiles/login.html')


# ====================== LOGIN API ======================
@csrf_exempt
def login_api(request):
    """Handle login via AJAX"""
    if request.method == 'POST':
        try:
            if request.content_type == 'application/json':
                data = json.loads(request.body)
            else:
                data = request.POST

            username = data.get('username')
            password = data.get('password')

            if not username or not password:
                return JsonResponse({
                    'status': 'error',
                    'message': 'Username and password are required'
                }, status=400)

            user = authenticate(request, username=username, password=password)

            if user is not None:
                login(request, user)
                
                return JsonResponse({
                    'status': 'success',
                    'message': 'Login successful',
                    'redirect': '/'          # ← Homepage
                })
            else:
                return JsonResponse({
                    'status': 'error',
                    'message': 'Invalid username or password'
                }, status=401)

        except Exception as e:
            return JsonResponse({
                'status': 'error',
                'message': 'Something went wrong'
            }, status=400)

    return JsonResponse({'status': 'error', 'message': 'Invalid request method'}, status=405)


# ====================== LOGOUT ======================
@login_required
def logout_view(request):
    logout(request)
    return redirect('login_page')