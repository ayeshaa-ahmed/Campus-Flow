from django import forms
from django.core.exceptions import ValidationError

from courses.models import Course, Enrollment
from students.models import StudentProfile
from teachers.models import TeacherProfile


class CourseForm(forms.ModelForm):
    # ModelForm checks field syntax and the Course model's unique course-code constraint.
    class Meta:
        model = Course
        fields = ('code', 'title', 'description', 'credit_hours', 'teacher', 'is_active')
        widgets = {'description': forms.Textarea(attrs={'rows': 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['teacher'].queryset = TeacherProfile.objects.filter(user__is_active=True, user__account_status='approved')


class EnrollmentForm(forms.Form):
    student = forms.ModelChoiceField(queryset=StudentProfile.objects.none())

    def __init__(self, *args, course, **kwargs):
        super().__init__(*args, **kwargs)
        self.course = course
        self.fields['student'].queryset = StudentProfile.objects.filter(user__is_active=True, user__account_status='approved')

    def clean_student(self):
        student = self.cleaned_data['student']
        # Give a helpful form error before the database's conditional unique constraint
        # is reached; the constraint remains the final protection.
        if Enrollment.objects.filter(student=student, course=self.course, status=Enrollment.Status.ACTIVE).exists():
            raise ValidationError('This student already has an active enrollment in the course.')
        return student
