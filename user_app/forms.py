from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User
from .models import Station
import uuid

def get_mac_address():
    mac = uuid.getnode()
    return ':'.join(['{:02x}'.format((mac >> ele) & 0xff)
                    for ele in range(0, 8 * 6, 8)][::-1])

class StationSignUpForm(forms.ModelForm):
    username = forms.CharField(
        max_length=150, 
        help_text="Enter a unique username",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Username'})
    )
    password1 = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Password'}), 
        label="Password"
    )
    password2 = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Confirm Password'}), 
        label="Confirm Password"
    )
    
    class Meta:
        model = Station
        fields = ['location', 'speed_limit']
        widgets = {
            'location': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Station Location'}),
            'speed_limit': forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Speed Limit (km/h)', 'min': '1'})
        }
    
    def save(self, commit=True):
        # Auto-generate area code and MAC address
        station = super().save(commit=False)
        if not station.areacode:
            # Generate a unique area code based on existing stations
            last_station = Station.objects.order_by('-areacode').first()
            station.areacode = (last_station.areacode + 1) if last_station else 1001
        if not station.mac_address:
            station.mac_address = get_mac_address()
        
        if commit:
            station.save()
        return station
    
    def clean_password2(self):
        password1 = self.cleaned_data.get("password1")
        password2 = self.cleaned_data.get("password2")
        if password1 and password2 and password1 != password2:
            raise forms.ValidationError("Passwords don't match")
        return password2
    
    def clean_username(self):
        username = self.cleaned_data.get('username')
        if User.objects.filter(username=username).exists():
            raise forms.ValidationError("A user with this username already exists.")
        return username

class StationLoginForm(forms.Form):
    username = forms.CharField(
        max_length=150, 
        label="Username",
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Enter your username'})
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={'class': 'form-control', 'placeholder': 'Enter your password'}), 
        label="Password"
    )