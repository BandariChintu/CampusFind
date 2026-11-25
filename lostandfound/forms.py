from django import forms
from django.core.exceptions import ValidationError
from .models import Student, Item, Claim, ItemImage
from PIL import Image
from .models import PendingStudentRegistration
import dns.resolver
import dns.exception


# Common Image Validation
def validate_item_image(image):

    if not image:
        return

    # Check file size (5 MB)
    if image.size > 5 * 1024 * 1024:
        raise ValidationError(
            "Image size must not exceed 5 MB."
        )

    # Check file extension
    allowed_extensions = ['jpg', 'jpeg', 'png']

    extension = image.name.rsplit('.', 1)[-1].lower()

    if extension not in allowed_extensions:
        raise ValidationError(
            "Only JPG and PNG images are allowed."
        )

    # Check whether the uploaded file is a genuine image
    try:
        image.seek(0)
        img = Image.open(image)
        image_format = img.format
        img.verify()
        image.seek(0)

        if image_format not in ['JPEG', 'PNG']:
            raise ValidationError(
                "Only JPG and PNG images are allowed."
            )

    except ValidationError:
        raise

    except Exception:
        raise ValidationError(
            "Please upload a valid image file."
        )


# Student Registration Form

class StudentForm(forms.ModelForm):

    password = forms.CharField(
        widget=forms.PasswordInput,
        label='Password'
    )

    confirm_password = forms.CharField(
        widget=forms.PasswordInput,
        label='Confirm Password'
    )

    class Meta:
        model = Student

        fields = [
            'student_name',
            'email',
            'mobile_number',
            'department',
            'roll_number'
        ]

    def clean_email(self):

        email = self.cleaned_data.get('email')

        email = email.strip().lower()

        # Check existing verified student
        if Student.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                'This email is already registered.'
            )

        # Check pending registration
        if PendingStudentRegistration.objects.filter(
            email__iexact=email
        ).exists():
            raise ValidationError(
                'This email is awaiting verification. '
                'Please verify it or use the resend option.'
            )

        return email
    def clean_email(self):

        email = self.cleaned_data.get('email')

        email = email.strip().lower()

        # Check existing verified student
        if Student.objects.filter(email__iexact=email).exists():
            raise ValidationError(
                'This email is already registered.'
            )

        # Check pending registration
        if PendingStudentRegistration.objects.filter(
            email__iexact=email
        ).exists():
            raise ValidationError(
                'This email is awaiting verification. '
                'Please verify it or use the resend option.'
            )

        # Extract email domain
        domain = email.split('@')[-1]

        try:
            # Check MX records
            dns.resolver.resolve(domain, 'MX')

        except dns.resolver.NXDOMAIN:
            raise ValidationError(
                'This email domain does not exist.'
            )

        except dns.resolver.NoAnswer:
            raise ValidationError(
                'This email domain does not have MX records.'
            )

        except dns.resolver.NoNameservers:
            raise ValidationError(
                'Unable to verify this email domain. Please try again.'
            )

        except dns.exception.Timeout:
            raise ValidationError(
                'Email domain verification timed out. Please try again.'
            )

        return email

    def clean_roll_number(self):

        roll_number = self.cleaned_data.get('roll_number')

        roll_number = roll_number.strip()

        if Student.objects.filter(
            roll_number__iexact=roll_number
        ).exists():
            raise ValidationError(
                'This roll number is already registered.'
            )

        if PendingStudentRegistration.objects.filter(
            roll_number__iexact=roll_number
        ).exists():
            raise ValidationError(
                'This roll number is already awaiting verification.'
            )

        return roll_number

    def clean(self):

        cleaned_data = super().clean()

        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password and password != confirm_password:
            raise forms.ValidationError(
                'Passwords do not match.'
            )

        return cleaned_data



# Lost Item Form
class LostItemForm(forms.ModelForm):

    class Meta:
        model = Item

        fields = [
            'item_name',
            'category',
            'color',
            'description',
            'location',
            'item_date',
            'image'
        ]

        labels = {
            'location': 'Where did you lose it?',
            'item_date': 'Date lost',
            'color': 'Item Color',
            'image': 'Upload Item Photo'
        }

        widgets = {
            'item_date': forms.DateInput(
                attrs={'type': 'date'}
            ),
        }

        error_messages = {
            'item_name': {'required': 'Please enter the item name.'},
            'category': {'required': 'Please select a category.'},
            'description': {'required': 'Please describe the item.'},
            'location': {'required': 'Please enter the location.'},
            'item_date': {'required': 'Please select the date.'},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.required = True

        self.fields['color'].required = False
        self.fields['image'].required = False

    def clean_image(self):
        image = self.cleaned_data.get('image')

        if image:
            validate_item_image(image)

        return image


# Found Item Form
class FoundItemForm(forms.ModelForm):

    class Meta:
        model = Item

        fields = [
            'item_name',
            'category',
            'color',
            'description',
            'location',
            'item_date',
            'image'
        ]

        labels = {
            'location': 'Where did you find it?',
            'item_date': 'Date found',
            'color': 'Item Color',
            'image': 'Upload Item Photo'
        }

        widgets = {
            'item_date': forms.DateInput(
                attrs={'type': 'date'}
            ),
        }

        error_messages = {
            'item_name': {'required': 'Please enter the item name.'},
            'category': {'required': 'Please select a category.'},
            'description': {'required': 'Please describe the item.'},
            'location': {'required': 'Please enter the location.'},
            'item_date': {'required': 'Please select the date.'},
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():
            field.required = True

        self.fields['color'].required = False
        self.fields['image'].required = False

    def clean_image(self):
        image = self.cleaned_data.get('image')

        if image:
            validate_item_image(image)

        return image


# Claim Form
class ClaimForm(forms.ModelForm):

    class Meta:
        model = Claim

        fields = [
            'claim_description',
            'contact_number'
        ]

        labels = {
            'claim_description': 'Why do you think this item belongs to you?',
            'contact_number': 'Your Contact Number'
        }


# Multiple Image Upload
class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    widget = MultipleImageInput

    def clean(self, data, initial=None):

        if not data:
            raise ValidationError("Please upload images.")

        if not isinstance(data, (list, tuple)):
            data = [data]

        if len(data) < 3:
            raise ValidationError(
                "Upload at least 3 images."
            )

        if len(data) > 4:
            raise ValidationError(
                "You can upload a maximum of 4 images."
            )

        cleaned_images = []

        for uploaded_file in data:

            file = super().clean(uploaded_file, initial)

            validate_item_image(file)

            cleaned_images.append(file)

        return cleaned_images


class MultipleImageForm(forms.Form):

    images = MultipleImageField(
        label="Upload 3 to 4 Item Photos"
    )
