from django import forms
from django.contrib.auth.forms import UserCreationForm
from .models import UserProfile

class RegisterForm(UserCreationForm):
    class Meta:
        model = UserProfile
        fields = ('username', 'email')
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': '用户名 (必填)'}),
            'email': forms.EmailInput(attrs={'class': 'form-control bg-dark text-white border-secondary', 'placeholder': '邮箱 (必填，用于验证)'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            # Apply dark theme style to all fields
            field.widget.attrs['class'] = 'form-control bg-dark text-white border-secondary'
            
            if field_name == 'username':
                field.label = '用户名'
                field.widget.attrs['placeholder'] = '请输入用户名'
            elif field_name == 'email':
                field.required = True
                field.label = '邮箱'
                field.widget.attrs['placeholder'] = '请输入邮箱 (用于接收激活邮件)'
            elif field_name == 'password': # UserCreationForm sometimes uses different names, let's check keys
                pass
            
            # UserCreationForm uses 'password1' and 'password2'
            if field_name == 'password1':
                field.label = '密码'
                field.widget.attrs['placeholder'] = '请输入密码 (至少8位)'
            elif field_name == 'password2':
                field.label = '确认密码'
                field.widget.attrs['placeholder'] = '请再次输入密码'
