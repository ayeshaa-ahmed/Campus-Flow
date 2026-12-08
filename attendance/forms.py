from django import forms

from attendance.models import Attendance


class AttendanceDateForm(forms.Form):
    date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}))


class AttendanceEditForm(forms.ModelForm):
    class Meta:
        model = Attendance
        fields = ('date', 'status')
        widgets = {'date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'})}
