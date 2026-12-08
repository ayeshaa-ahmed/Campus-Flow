from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import transaction

from accounts.models import User
from students.models import SEMESTER_CHOICES, StudentProfile, validate_academic_session
from teachers.models import TeacherProfile


def _identifier_matches_role(role, identifier):
    if role == User.Role.STUDENT:
        return len(identifier) == 4 and identifier[0] == 'S' and identifier[1:].isascii() and identifier[1:].isdigit()
    if role == User.Role.TEACHER:
        return len(identifier) == 4 and identifier[0] == 'T' and identifier[1:].isascii() and identifier[1:].isdigit()
    return False


def _phone_is_valid(phone):
    return len(phone) == 11 and phone.startswith('03') and phone.isascii() and phone.isdigit()


def _identifier_exists(identifier, *, exclude_user=None):
    students = StudentProfile.objects.filter(student_id=identifier)
    teachers = TeacherProfile.objects.filter(staff_id=identifier)
    if exclude_user is not None:
        students = students.exclude(user=exclude_user)
        teachers = teachers.exclude(user=exclude_user)
    return students.exists() or teachers.exists()


def _phone_exists(phone, *, exclude_user=None):
    students = StudentProfile.objects.filter(phone=phone)
    teachers = TeacherProfile.objects.filter(phone=phone)
    if exclude_user is not None:
        students = students.exclude(user=exclude_user)
        teachers = teachers.exclude(user=exclude_user)
    return students.exists() or teachers.exists()


def _role_profile(user):
    try:
        return user.student_profile if user.role == User.Role.STUDENT else user.teacher_profile
    except ObjectDoesNotExist:
        return None


class CampusAuthenticationForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={'class': 'form-control', 'autocomplete': 'username'}))
    password = forms.CharField(widget=forms.PasswordInput(attrs={'class': 'form-control', 'autocomplete': 'current-password'}))

    def _status_message(self, user):
        if user.account_status == User.AccountStatus.PENDING:
            if user.role == User.Role.STUDENT:
                return 'Your student account is awaiting administrator approval. You will be able to log in once your account has been approved.'
            if user.role == User.Role.TEACHER:
                return 'Your teacher account is awaiting administrator approval. You will be able to log in once your account has been approved.'
        if user.account_status == User.AccountStatus.REJECTED:
            return 'Your registration has been rejected. Please contact the administrator for assistance.'
        if not user.is_active:
            return 'Your account has been deactivated. Please contact the administrator for assistance.'
        return None

    def confirm_login_allowed(self, user):
        message = self._status_message(user)
        if message:
            raise ValidationError(message, code='inactive')
        return super().confirm_login_allowed(user)

    def clean(self):
        try:
            return super().clean()
        except ValidationError as authentication_error:
            # The configured Django backend rejects inactive accounts before the view
            # can inspect their status. Re-check the password only to choose a safe,
            # status-specific message; this never authenticates the inactive user.
            username = self.cleaned_data.get('username')
            password = self.cleaned_data.get('password')
            if username and password:
                try:
                    user = User._default_manager.get_by_natural_key(username)
                except User.DoesNotExist:
                    user = None
                if user and user.check_password(password):
                    message = self._status_message(user)
                    if message:
                        raise ValidationError(message, code='inactive')
            raise authentication_error


class PublicRegistrationForm(UserCreationForm):
    # UserCreationForm supplies password1/password2, confirmation matching, and Django's
    # configured password validators; this form adds Campus-Flow profile fields.
    department = forms.CharField(max_length=100, required=False)
    student_id = forms.CharField(max_length=30, required=False, label='Student ID')
    staff_id = forms.CharField(max_length=30, required=False, label='Staff ID')
    phone = forms.CharField(max_length=30, required=False)
    semester = forms.TypedChoiceField(choices=[('', 'Select semester'), *SEMESTER_CHOICES], coerce=int,
                                      empty_value=None, required=False)
    academic_session = forms.CharField(max_length=9, required=False, validators=[validate_academic_session])

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'department', 'student_id', 'staff_id', 'phone',
                  'semester', 'academic_session')
        widgets = {
            'username': forms.TextInput(attrs={'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
        }

    def __init__(self, *args, role, **kwargs):
        super().__init__(*args, **kwargs)
        self.role = role
        if role == User.Role.STUDENT:
            self.fields.pop('staff_id', None)
            self.fields['semester'].required = True
            self.fields['academic_session'].required = True
        else:
            self.fields.pop('student_id', None)
            self.fields.pop('semester', None)
            self.fields.pop('academic_session', None)
        for name, field in self.fields.items():
            field.widget.attrs.setdefault('class', 'form-control')

    def clean_email(self):
        # EmailField (inherited from ModelForm) first checks general address syntax;
        # this query adds a clear case-insensitive duplicate-account error.
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError('An email address is required.')
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email address already exists.')
        return email

    def clean_student_id(self):
        identifier = self.cleaned_data.get('student_id', '')
        if identifier and not _identifier_matches_role(User.Role.STUDENT, identifier):
            raise ValidationError('Enter a student ID in the format S001.')
        if identifier and _identifier_exists(identifier):
            raise ValidationError('This ID is already assigned to an account.')
        return identifier

    def clean_staff_id(self):
        identifier = self.cleaned_data.get('staff_id', '')
        if identifier and not _identifier_matches_role(User.Role.TEACHER, identifier):
            raise ValidationError('Enter a staff ID in the format T001.')
        if identifier and _identifier_exists(identifier):
            raise ValidationError('This ID is already assigned to an account.')
        return identifier

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '')
        if phone and not _phone_is_valid(phone):
            raise ValidationError('Enter an 11-digit Pakistani number beginning with 03.')
        if phone and _phone_exists(phone):
            raise ValidationError('This phone number is already assigned to an account.')
        return phone

    def save(self, commit=True):
        # Public applicants choose a password, but their account remains blocked until
        # an administrator approves it.
        user = super().save(commit=False)
        user.role = self.role
        user.account_status = User.AccountStatus.PENDING
        user.is_active = False
        if commit:
            with transaction.atomic():
                user.save()
                profile = _role_profile(user)
                profile.department = self.cleaned_data.get('department', '')
                profile.phone = self.cleaned_data.get('phone', '')
                if self.role == User.Role.STUDENT:
                    profile.student_id = self.cleaned_data.get('student_id') or None
                    profile.semester = self.cleaned_data['semester']
                    profile.academic_session = self.cleaned_data['academic_session']
                else:
                    profile.staff_id = self.cleaned_data.get('staff_id') or None
                profile.save()
        return user


class AdminAccountCreateForm(forms.ModelForm):
    department = forms.CharField(max_length=100, required=False)
    identifier = forms.CharField(max_length=30, required=False, label='Student/Staff ID')
    phone = forms.CharField(max_length=30, required=False)
    role = forms.ChoiceField(choices=[(User.Role.STUDENT, 'Student'), (User.Role.TEACHER, 'Teacher')],
                             initial=User.Role.STUDENT)
    semester = forms.TypedChoiceField(choices=[('', 'Select semester'), *SEMESTER_CHOICES], coerce=int,
                                      empty_value=None, required=False)
    academic_session = forms.CharField(max_length=9, required=False, validators=[validate_academic_session])
    password1 = forms.CharField(label='Initial password', widget=forms.PasswordInput, strip=False)
    password2 = forms.CharField(label='Confirm password', widget=forms.PasswordInput, strip=False)

    class Meta:
        model = User
        fields = ('username', 'first_name', 'last_name', 'email', 'role')
        widgets = {'email': forms.EmailInput()}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['role'].widget.attrs['data-account-role-select'] = 'true'
        role = self.data.get('role') if self.is_bound else self.initial.get('role', User.Role.STUDENT)
        if role == User.Role.TEACHER:
            self.fields.pop('semester', None)
            self.fields.pop('academic_session', None)
        else:
            self.fields['semester'].required = True
            self.fields['academic_session'].required = True

    def clean_email(self):
        # ModelForm's EmailField validates syntax and this query prevents duplicate accounts.
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError('An email address is required.')
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError('An account with this email address already exists.')
        return email

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '')
        if phone and not _phone_is_valid(phone):
            raise ValidationError('Enter an 11-digit Pakistani number beginning with 03.')
        if phone and _phone_exists(phone):
            raise ValidationError('This phone number is already assigned to an account.')
        return phone

    def clean(self):
        cleaned = super().clean()
        ident = cleaned.get('identifier')
        role = cleaned.get('role')
        if ident and role and not _identifier_matches_role(role, ident):
            self.add_error('identifier', 'Enter an ID in the correct role format (S001 or T001).')
        elif ident and _identifier_exists(ident):
            self.add_error('identifier', 'This ID is already assigned to an account.')

        password = cleaned.get('password1')
        confirmation = cleaned.get('password2')
        if password and confirmation:
            if password != confirmation:
                self.add_error('password2', 'The two password fields did not match.')
            else:
                candidate = User(
                    username=cleaned.get('username', ''), first_name=cleaned.get('first_name', ''),
                    last_name=cleaned.get('last_name', ''), email=cleaned.get('email', ''),
                )
                try:
                    password_validation.validate_password(password, candidate)
                except ValidationError as error:
                    self.add_error('password1', error)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = self.cleaned_data['role']
        user.account_status = User.AccountStatus.APPROVED
        user.is_active = True
        user.set_password(self.cleaned_data['password1'])
        if commit:
            with transaction.atomic():
                user.save()
                profile = _role_profile(user)
                profile.department = self.cleaned_data.get('department', '')
                profile.phone = self.cleaned_data.get('phone', '')
                if user.role == User.Role.STUDENT:
                    profile.student_id = self.cleaned_data.get('identifier') or None
                    profile.semester = self.cleaned_data['semester']
                    profile.academic_session = self.cleaned_data['academic_session']
                else:
                    profile.staff_id = self.cleaned_data.get('identifier') or None
                profile.save()
        return user


class AccountEditForm(forms.ModelForm):
    department = forms.CharField(max_length=100, required=False)
    identifier = forms.CharField(max_length=30, required=False, label='Student/Staff ID')
    phone = forms.CharField(max_length=30, required=False)
    semester = forms.TypedChoiceField(choices=[('', 'Select semester'), *SEMESTER_CHOICES], coerce=int,
                                      empty_value=None, required=False)
    academic_session = forms.CharField(max_length=9, required=False, validators=[validate_academic_session])

    class Meta:
        model = User
        fields = ('first_name', 'last_name', 'email', 'is_active')

    def clean_email(self):
        email = self.cleaned_data.get('email', '').strip().lower()
        if not email:
            raise ValidationError('An email address is required.')
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise ValidationError('An account with this email address already exists.')
        return email

    def clean_identifier(self):
        identifier = self.cleaned_data.get('identifier')
        if not identifier:
            return None
        profile = _role_profile(self.instance)
        field = 'student_id' if self.instance.role == User.Role.STUDENT else 'staff_id'
        current = getattr(profile, field, None) if profile else None
        # Preserve an unchanged legacy value until the owner authorizes its cleanup.
        if identifier == current:
            return identifier
        if not _identifier_matches_role(self.instance.role, identifier):
            expected = 'S001' if self.instance.role == User.Role.STUDENT else 'T001'
            raise ValidationError(f'Enter an ID in the format {expected}.')
        if _identifier_exists(identifier, exclude_user=self.instance):
            raise ValidationError('This ID is already assigned to an account.')
        return identifier

    def clean_phone(self):
        phone = self.cleaned_data.get('phone', '')
        profile = _role_profile(self.instance)
        current = getattr(profile, 'phone', '') if profile else ''
        # Preserve an unchanged legacy value until the owner authorizes its cleanup.
        if phone == current or phone == current.strip():
            return current
        if phone and not _phone_is_valid(phone):
            raise ValidationError('Enter an 11-digit Pakistani number beginning with 03.')
        if phone and _phone_exists(phone, exclude_user=self.instance):
            raise ValidationError('This phone number is already assigned to an account.')
        return phone

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        profile = getattr(self.instance, 'student_profile', None) if self.instance.role == User.Role.STUDENT else getattr(self.instance, 'teacher_profile', None)
        if profile:
            self.fields['department'].initial = profile.department
            self.fields['phone'].initial = profile.phone
            self.fields['identifier'].initial = profile.student_id if self.instance.role == User.Role.STUDENT else profile.staff_id
            if self.instance.role == User.Role.STUDENT:
                self.fields['semester'].initial = profile.semester
                self.fields['academic_session'].initial = profile.academic_session
        else:
            self.fields.pop('semester', None)
            self.fields.pop('academic_session', None)
        if self.instance.role != User.Role.STUDENT:
            self.fields.pop('semester', None)
            self.fields.pop('academic_session', None)

    def save(self, commit=True):
        user = super().save(commit=False)
        if commit:
            with transaction.atomic():
                user.save()
                profile = _role_profile(user)
                profile.department = self.cleaned_data.get('department', '')
                profile.phone = self.cleaned_data.get('phone', '')
                if user.role == User.Role.STUDENT:
                    profile.student_id = self.cleaned_data.get('identifier') or None
                    profile.semester = self.cleaned_data.get('semester')
                    profile.academic_session = self.cleaned_data.get('academic_session') or None
                else:
                    profile.staff_id = self.cleaned_data.get('identifier') or None
                profile.save()
        return user
