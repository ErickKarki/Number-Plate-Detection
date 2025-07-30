from django.shortcuts import render,redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from .models import Record,Station,Vehicle,Alert
from .forms import StationSignUpForm ,StationLoginForm
from django.http import HttpResponse,StreamingHttpResponse
from django.contrib import messages
from django.db import models
from django.views.decorators.csrf import ensure_csrf_cookie
from speed_estimation.main import process_video_stream
from django.http import JsonResponse
from rest_framework.decorators import api_view
from .serialization import RecordSerializer
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from rest_framework import status
from django.core.cache import cache
from django.conf import settings
from datetime import timedelta
import csv,uuid
from speed_estimation.db.db import get_speed_limit
from datetime import datetime



def station_register(request):
    if request.method == 'POST':
        form = StationSignUpForm(request.POST)
        if form.is_valid():
            # Create the user first
            username = form.cleaned_data['username']
            password = form.cleaned_data['password1']
            user = User.objects.create_user(username=username, password=password)
            
            # Create the station and link it to the user
            station = form.save(commit=False)
            station.user = user
            station.save()
            
            messages.success(request, f"Station '{station.location}' registered successfully! You can now login.")
            return redirect('welcome_dashboard')
    else:
        form = StationSignUpForm()
    return render(request, 'stationRegister.html', {'form': form})

def welcome_dashboard(request):
    if request.user.is_authenticated:
        return redirect('home')
        
    error_message = None

    if request.method == 'POST':
        form = StationLoginForm(request.POST)
        if form.is_valid():
            username = form.cleaned_data['username']
            password = form.cleaned_data['password']
            
            user = authenticate(request, username=username, password=password)
            if user is not None:
                try:
                    station = user.station
                    login(request, user)
                    messages.success(request, f"Station '{station.location}' logged in successfully")
                    return redirect('home')
                except Station.DoesNotExist:
                    error_message = "No station associated with this account."
            else:
                error_message = "Invalid username or password."
    else:
        form = StationLoginForm()
    return render(request, 'welcome_dashboard.html', {'form': form, 'error_message': error_message})

def station_logout(request):
    logout(request)
    messages.success(request, "You have been logged out successfully.")
    return redirect('welcome_dashboard')

@ensure_csrf_cookie
@login_required(login_url='welcome_dashboard')
def home(request):
    try:
        station = request.user.station
    except Station.DoesNotExist:
        messages.error(request, "No station associated with your account.")
        return redirect('welcome_dashboard')
    record_list = Record.objects.all()
    return render(request, 'base.html', {'record_list': record_list,'station':station,})

@login_required(login_url='welcome_dashboard')
def Records(request):
    try:
        station = request.user.station
    except Station.DoesNotExist:
        messages.error(request, "No station associated with your account.")
        return redirect('welcome_dashboard')
    Record_list = Record.objects.all()
    context = {
        'Record_list': Record_list,
        'speed_limit':station.speed_limit,
        'station':station
    }
    return render(request, 'Records.html', context)

def video_feed(request):
    try:
        # Check if user is authenticated and has a station
        if not request.user.is_authenticated:
            return HttpResponse("Authentication required", status=401)
            
        try:
            station = request.user.station
        except Station.DoesNotExist:
            return HttpResponse("No station associated with account", status=403)
            
        return StreamingHttpResponse(
            process_video_stream(request), 
            content_type='multipart/x-mixed-replace; boundary=frame'
        )
    except Exception as e:
        print(f"Error in video_feed: {e}")
        # Return a simple error frame instead of breaking the stream
        error_frame = create_error_frame(f"Video stream error: {str(e)}")
        return HttpResponse(error_frame, content_type='image/jpeg')

def create_error_frame(message):
    """Create a simple error frame for video display"""
    import cv2
    import numpy as np
    
    # Create a black frame with error message
    frame = np.zeros((480, 640, 3), dtype=np.uint8)
    
    # Add text to frame
    font = cv2.FONT_HERSHEY_SIMPLEX
    text_lines = message.split('\n')
    y_start = 200
    
    for i, line in enumerate(text_lines):
        y_pos = y_start + (i * 30)
        cv2.putText(frame, line, (50, y_pos), font, 0.7, (255, 255, 255), 2)
    
    # Encode frame as JPEG
    ret, buffer = cv2.imencode('.jpg', frame)
    if ret:
        return buffer.tobytes()
    else:
        return b''
    
@login_required(login_url='welcome_dashboard')
def get_notifications(request):
    try:
        station = request.user.station
        # Get alerts from database for this station
        alerts = Alert.objects.filter(
            station_id=station.id,
            is_read=False
        ).order_by('-timestamp')[:50]  # Get last 50 unread alerts
        
        # Convert to JSON-serializable format
        alerts_data = []
        for alert in alerts:
            alerts_data.append({
                'id': alert.id,
                'type': alert.alert_type,
                'message': alert.message,
                'timestamp': alert.timestamp.isoformat(),
                'vehicle_id': alert.vehicle_id,
                'speed': alert.speed,
                'violation_count': alert.violation_count
            })
    except Station.DoesNotExist:
        alerts_data = []
    
    # Get total violation count from database
    total_violations = Vehicle.objects.aggregate(
        total_violations=models.Sum('violation_count')
    )['total_violations'] or 0
    
    return JsonResponse({
        'alerts': alerts_data,
        'total_violations': total_violations,
        'alert_count': len(alerts_data)
    })

@login_required(login_url='welcome_dashboard')
def clear_notifications(request):
    if request.method == 'POST':
        try:
            station = request.user.station
            # Mark all alerts for this station as read
            Alert.objects.filter(
                station_id=station.id,
                is_read=False
            ).update(is_read=True)
            
            return JsonResponse({'status': 'success'})
        except Station.DoesNotExist:
            return JsonResponse({'status': 'error', 'message': 'No station found'}, status=400)
    return JsonResponse({'status': 'error'}, status=400)

def get_notification_stats(request):
    alerts = request.session.get('alerts', [])
    
    # Get recent violations (last 24 hours)
    from datetime import datetime, timedelta
    yesterday = datetime.now() - timedelta(days=1)
    recent_violations = Record.objects.filter(
        date__gte=yesterday,
        speed__gt=get_speed_limit(request)
    ).count()
    
    return JsonResponse({
        'alert_count': len(alerts),
        'recent_violations': recent_violations,
        'has_new_alerts': len(alerts) > 0
    })

# Add a new endpoint for getting violation statistics
def get_violation_stats(request):
    try:
        # Get total violations
        total_violations = Vehicle.objects.aggregate(
            total_violations=models.Sum('violation_count')
        )['total_violations'] or 0
        
        # Get recent violations (last 24 hours)
        from datetime import datetime, timedelta
        yesterday = datetime.now() - timedelta(days=1)
        recent_violations = Record.objects.filter(
            date__gte=yesterday,
            speed__gt=get_speed_limit(request)
        ).count()
        
        # Get alerts from session
        alerts = request.session.get('alerts', [])
        
        return JsonResponse({
            'total_violations': total_violations,
            'recent_violations': recent_violations,
            'alert_count': len(alerts),
            'alerts': alerts
        })
    except Exception as e:
        return JsonResponse({
            'error': str(e),
            'total_violations': 0,
            'recent_violations': 0,
            'alert_count': 0
        }, status=500)

class RecordPagination(PageNumberPagination):
    page_size = 7
    page_size_query_param = 'page_size'
    max_page_size = 100

@api_view(['GET'])
@login_required(login_url='welcome_dashboard')
def get_records(request):
    try:
        station = request.user.station
        # Optimize query with ordering and select_related for better performance
        records = Record.objects.select_related('stationID').order_by('-date', '-id')
        serializer = RecordSerializer(records, many=True, context={'request': request})
        return Response(serializer.data)
    except Station.DoesNotExist:
        return Response({'error': 'No station associated with account'}, status=400)
def download_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = f'attachment; filename="traffic_records_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv"'
    
    writer = csv.writer(response)
    writer.writerow(['ID', 'License Plate', 'Speed', 'Date', 'Status'])
    
    records = Record.objects.all().order_by('-date')
    for record in records:
        writer.writerow([
            record.id,
            record.licenseplate_no or 'N/A',
            record.speed,
            record.date.strftime('%Y-%m-%d'),
            'Exceeding' if record.speed > record.stationID.speed_limit else 'Normal'
        ])
    
    return response

@login_required(login_url='welcome_dashboard')
def clear_records(request):
    if request.method == 'POST':
        try:
            import os
            from django.conf import settings
            
            # Get count before deletion
            deleted_count = Record.objects.all().count()
            
            # Delete image files if they exist
            records_with_images = Record.objects.exclude(vehicle_image='').exclude(license_plate_image='')
            files_deleted = 0
            
            for record in records_with_images:
                # Delete vehicle image file
                if record.vehicle_image:
                    try:
                        if os.path.exists(record.vehicle_image.path):
                            os.remove(record.vehicle_image.path)
                            files_deleted += 1
                    except:
                        pass
                        
                # Delete license plate image file
                if record.license_plate_image:
                    try:
                        if os.path.exists(record.license_plate_image.path):
                            os.remove(record.license_plate_image.path)
                            files_deleted += 1
                    except:
                        pass
            
            # Delete all records from database
            Record.objects.all().delete()
            
            return JsonResponse({
                'status': 'success',
                'message': f'Successfully deleted {deleted_count} records and {files_deleted} image files',
                'deleted_count': deleted_count,
                'files_deleted': files_deleted
            })
        except Exception as e:
            return JsonResponse({
                'status': 'error',
                'message': f'Error clearing records: {str(e)}'
            }, status=500)
    else:
        return JsonResponse({'status': 'error', 'message': 'Only POST method allowed'}, status=405)

def get_mac_address():
    mac = uuid.getnode()
    return ':'.join(['{:02x}'.format((mac >> ele) & 0xff)
                    for ele in range(0, 8 * 6, 8)][::-1])
