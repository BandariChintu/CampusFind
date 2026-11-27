import difflib
from django.shortcuts import render, redirect, get_object_or_404
from .forms import StudentForm,LostItemForm,FoundItemForm,ClaimForm,MultipleImageForm
from .models import Item,Student,Claim,ItemImage,PendingStudentRegistration,MatchNotification
from django.contrib.auth.decorators import login_required
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.contrib.auth.models import User
from django.db import transaction
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.utils import timezone
import re 
from difflib import SequenceMatcher
import imagehash
from PIL import Image
import hashlib
import secrets
from datetime import timedelta
from django.conf import settings
from django.core.mail import send_mail
import logging
from django.contrib.auth.hashers import make_password
from io import BytesIO
import requests
# Home page
def home(request):
    return render(request, 'home.html')
# Student Registration
def register(request):
    if request.method == 'POST':
        form = StudentForm(request.POST)
        if form.is_valid():
            # Generate a secure verification token
            raw_token = secrets.token_urlsafe(32)
            # Store only the SHA-256 hash in the database
            token_hash = hashlib.sha256(
                raw_token.encode()
            ).hexdigest()

            # Token expires after 15 minutes
            expires_at = timezone.now() + timedelta(minutes=15)

            # Remove any old pending registration for this email
            PendingStudentRegistration.objects.filter(
                email=form.cleaned_data['email']
            ).delete()

            # Create pending registration
            pending = PendingStudentRegistration(
                student_name=form.cleaned_data['student_name'],
                email=form.cleaned_data['email'],
                mobile_number=form.cleaned_data['mobile_number'],
                department=form.cleaned_data['department'],
                roll_number=form.cleaned_data['roll_number'],
                password_hash=make_password(form.cleaned_data['password']),
                token_hash=token_hash,
                expires_at=expires_at,
                resend_count=0,
                last_sent_at=timezone.now()
            )

            pending.save()

            # Verification link
            verification_link = (
                request.build_absolute_uri(
                    f'/verify-email/{raw_token}/'
                )
            )

            # Send verification email
            send_mail(
                'Verify your CampusFind account',
                f'''Hello {pending.student_name},

Thank you for registering with CampusFind.

Please verify your email address by clicking the link below:

{verification_link}

This verification link will expire in 15 minutes.

If you did not register for CampusFind, you can ignore this email.

Regards,
CampusFind Team
''',
                settings.DEFAULT_FROM_EMAIL,
                [pending.email],
                fail_silently=False
            )

            messages.success(
                request,
                'Registration started. Please check your email '
                'and verify your account within 15 minutes.'
            )

            return redirect('login')

    else:
        form = StudentForm()

    return render(
        request,
        'register.html',
        {'form': form}
    )

def verify_email(request, token):

    token_hash = hashlib.sha256(
        token.encode()
    ).hexdigest()

    pending = PendingStudentRegistration.objects.filter(
        token_hash=token_hash
    ).first()

    if not pending:
        messages.error(
            request,
            'Invalid or already used verification link.'
        )
        return redirect('register')

    # Check expiration
    if timezone.now() > pending.expires_at:

        pending.delete()

        messages.error(
            request,
            'This verification link has expired. '
            'Please register again.'
        )

        return redirect('register')

    # Prevent duplicate account creation
    if Student.objects.filter(
        email__iexact=pending.email
    ).exists():

        pending.delete()

        messages.error(
            request,
            'This email address is already registered.'
        )

        return redirect('login')

    if Student.objects.filter(
        roll_number__iexact=pending.roll_number
    ).exists():

        pending.delete()

        messages.error(
            request,
            'This roll number is already registered.'
        )

        return redirect('register')

    # Create Student and Django User together
    with transaction.atomic():

        student = Student.objects.create(
            student_name=pending.student_name,
            email=pending.email,
            mobile_number=pending.mobile_number,
            department=pending.department,
            roll_number=pending.roll_number
        )

        User.objects.create(
            username=student.roll_number,
            email=student.email,
            password=pending.password_hash,
            first_name=student.student_name
        )

        # Delete token so it cannot be reused
        pending.delete()

    messages.success(
        request,
        'Email verified successfully! '
        'You can now log in using your roll number.'
    )

    return redirect('login')

def resend_verification(request):

    if request.method != 'POST':
        return redirect('register')

    email = request.POST.get('email', '').strip().lower()

    if not email:
        messages.error(
            request,
            'Please enter your email address.'
        )
        return redirect('register')

    pending = PendingStudentRegistration.objects.filter(
        email__iexact=email
    ).first()

    if not pending:
        messages.error(
            request,
            'No pending verification was found for this email.'
        )
        return redirect('register')

    # Maximum 3 verification emails
    if pending.resend_count >= 3:
        messages.error(
            request,
            'You have reached the maximum verification email limit.'
        )
        return redirect('register')

    # Prevent frequent resend requests
    if pending.last_sent_at:

        seconds_since_last_email = (
            timezone.now() - pending.last_sent_at
        ).total_seconds()

        if seconds_since_last_email < 60:

            messages.warning(
                request,
                'Please wait 60 seconds before requesting '
                'another verification email.'
            )

            return redirect('register')

    # Generate a new secure token
    raw_token = secrets.token_urlsafe(32)

    token_hash = hashlib.sha256(
        raw_token.encode()
    ).hexdigest()

    pending.token_hash = token_hash
    pending.expires_at = (
        timezone.now() + timedelta(minutes=15)
    )
    pending.resend_count += 1
    pending.last_sent_at = timezone.now()

    pending.save()

    verification_link = (
        request.build_absolute_uri(
            f'/verify-email/{raw_token}/'
        )
    )

    send_mail(
        'Verify your CampusFind account',
        f'''Hello {pending.student_name},

Here is your new CampusFind email verification link:

{verification_link}

This link will expire in 15 minutes.

Regards,
CampusFind Team
''',
        settings.DEFAULT_FROM_EMAIL,
        [pending.email],
        fail_silently=False
    )

    messages.success(
        request,
        'A new verification email has been sent.'
    )

    return redirect('login')

# Search Items

def search_items(request):

    # Display only Active and Verified items
    items = Item.objects.filter(
        status='Active',
        verification_status='Verified'
    ).order_by('-created_at')

    search_query = request.GET.get('search', '').strip()
    category_query = request.GET.get('category', '').strip()

    print("Search:", search_query)
    print("Category:", category_query)

    # Search by item name
    if search_query:
        items = items.filter(
            item_name__icontains=search_query
        )

    # Filter by category
    if category_query:
        items = items.filter(
            category__iexact=category_query
        )

    print("Matching items:", items.count())

    return render(request, 'search_items.html', {
        'items': items,
        'search_query': search_query,
        'category_query': category_query
    })



# Student Login

def login(request):

    print("\n========== CAMPUSFIND LOGIN DEBUG ==========")
    print("LOGIN VIEW REACHED")
    print("REQUEST METHOD:", request.method)

    if request.method == 'POST':

        roll_number = request.POST.get('roll_number', '').strip()
        password = request.POST.get('password', '')

        print("LOGIN ATTEMPT - ROLL NUMBER:", roll_number)
        existing_user = User.objects.filter(
            username=roll_number
        ).first()

        print("USER EXISTS:", existing_user is not None)

        if existing_user:
            print("DATABASE USERNAME:", existing_user.username)
            print("DATABASE EMAIL:", existing_user.email)
            print("PASSWORD HASH PREFIX:", existing_user.password[:20])
            print(
                "PASSWORD HASH VALID:",
                existing_user.has_usable_password()
            )
                

        # Authenticate Django user
        user = authenticate(
            request,
            username=roll_number,
            password=password
        )

        print("AUTHENTICATION RESULT:", user is not None)

        if user is not None:

            print("AUTHENTICATED USERNAME:", user.username)
            print("AUTHENTICATED EMAIL:", user.email)

            # Check whether Student record exists
            student_exists = Student.objects.filter(
                roll_number=user.username,
                email__iexact=user.email
            ).exists()

            print("STUDENT RECORD EXISTS:", student_exists)

            if not student_exists:

                messages.error(
                    request,
                    'Please verify your email before logging in.'
                )

                return render(request, 'login.html')

            # Login successful
            auth_login(request, user)

            print("LOGIN SUCCESSFUL")

            return redirect('dashboard')

        else:

            print("LOGIN FAILED - INVALID CREDENTIALS")

            return render(request, 'login.html', {
                'error': 'Invalid Roll Number or Password'
            })

    return render(request, 'login.html')



# Report Lost Item


@login_required(login_url='login')
def report_lost_item(request):

    student = Student.objects.get(
        roll_number=request.user.username
    )

    if request.method == 'POST':

        form = LostItemForm(
            request.POST,
            request.FILES
        )

        image_form = MultipleImageForm(
            request.POST,
            request.FILES
        )

        item_valid = form.is_valid()
        images_valid = image_form.is_valid()

        if item_valid and images_valid:

            item = form.save(commit=False)
            item.student = student
            item.item_type = 'Lost'
            item.save()

            # Save all uploaded images
            for uploaded_image in image_form.cleaned_data['images']:

                ItemImage.objects.create(
                    item=item,
                    image=uploaded_image
                )

            return redirect('dashboard')

    else:
        form = LostItemForm()
        image_form = MultipleImageForm()

    return render(
        request,
        'report_lost_item.html',
        {
            'form': form,
            'image_form': image_form
        }
    )



# Report Found Item

@login_required(login_url='login')
def report_found_item(request):

    student = Student.objects.get(
        roll_number=request.user.username
    )

    if request.method == 'POST':

        form = FoundItemForm(
            request.POST,
            request.FILES
        )

        image_form = MultipleImageForm(
            request.POST,
            request.FILES
        )

        item_valid = form.is_valid()
        images_valid = image_form.is_valid()

        if item_valid and images_valid:

            item = form.save(commit=False)
            item.student = student
            item.item_type = 'Found'
            item.save()

            # Save all uploaded images
            for uploaded_image in image_form.cleaned_data['images']:

                ItemImage.objects.create(
                    item=item,
                    image=uploaded_image
                )

            return redirect('dashboard')

    else:
        form = FoundItemForm()
        image_form = MultipleImageForm()

    return render(
        request,
        'report_found_item.html',
        {
            'form': form,
            'image_form': image_form
        }
    )


# Logger configuration
logger = logging.getLogger(__name__)


# Email notification function
def send_match_notification(lost_item, found_item, score):

    notification, created = MatchNotification.objects.get_or_create(
        lost_item=lost_item,
        found_item=found_item,
        defaults={
            'match_score': score
        }
    )

    if not created:
        notification.match_score = score
        notification.save(update_fields=['match_score'])

    lost_owner = lost_item.student
    found_owner = found_item.student

    # Email to Lost Item Owner
    if not notification.lost_owner_notified:

        subject = 'CampusFind: Possible Match for Your Lost Item'

        message = f"""
Hello {lost_owner.student_name},

CampusFind has found a possible match for your lost item!

LOST ITEM DETAILS
Item: {lost_item.item_name}
Category: {lost_item.category}
Color: {lost_item.color}
Location: {lost_item.location}
Description: {lost_item.description}

POSSIBLE FOUND ITEM
Item: {found_item.item_name}
Category: {found_item.category}
Color: {found_item.color}
Location: {found_item.location}

Match Score: {score}%

FOUND ITEM OWNER CONTACT DETAILS
Name: {found_owner.student_name}
Email: {found_owner.email}
Mobile: {found_owner.mobile_number}

Please contact the other student to verify ownership.

Note: This is a possible match, not a confirmed ownership result.

Regards,
CampusFind Team
"""

        try:
            sent = send_mail(
                subject,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [lost_owner.email],
                fail_silently=False
            )

            if sent == 1:
                notification.lost_owner_notified = True
                notification.save(
                    update_fields=['lost_owner_notified']
                )

        except Exception:
            logger.exception(
                "Failed to notify lost item owner for match %s",
                notification.pk
            )

    # Email to Found Item Owner
    if not notification.found_owner_notified:

        subject = 'CampusFind: Possible Match for Your Found Item'

        message = f"""
Hello {found_owner.student_name},

CampusFind has found a possible match for your found item!

FOUND ITEM DETAILS
Item: {found_item.item_name}
Category: {found_item.category}
Color: {found_item.color}
Location: {found_item.location}
Description: {found_item.description}

POSSIBLE LOST ITEM
Item: {lost_item.item_name}
Category: {lost_item.category}
Color: {lost_item.color}
Location: {lost_item.location}

Match Score: {score}%

LOST ITEM OWNER CONTACT DETAILS
Name: {lost_owner.student_name}
Email: {lost_owner.email}
Mobile: {lost_owner.mobile_number}

Please contact the other student to verify ownership.

Note: This is a possible match, not a confirmed ownership result.

Regards,
CampusFind Team
"""

        try:
            sent = send_mail(
                subject,
                message,
                settings.DEFAULT_FROM_EMAIL,
                [found_owner.email],
                fail_silently=False
            )

            if sent == 1:
                notification.found_owner_notified = True
                notification.save(
                    update_fields=['found_owner_notified']
                )

        except Exception:
            logger.exception(
                "Failed to notify found item owner for match %s",
                notification.pk
            )


# Dashboard View
@login_required(login_url='login')
def dashboard(request):

    student = Student.objects.get(
        roll_number=request.user.username
    )

    # Get only Active and Verified Lost Items
    lost_items = Item.objects.filter(
        item_type='Lost',
        status='Active',
        verification_status='Verified'
    ).order_by('-created_at')

    # Get only Active and Verified Found Items
    found_items = Item.objects.filter(
        item_type='Found',
        status='Active',
        verification_status='Verified'
    ).order_by('-created_at')

    # Find possible matches
    possible_matches = []

    matched_pairs = set()

    my_lost_items = lost_items.filter(
        student=student
    )

    my_found_items = found_items.filter(
        student=student
    )

    # Compare my Lost Items with other students' Found Items
    for lost_item in my_lost_items:

        for found_item in found_items:

            if (
                lost_item.student != found_item.student
                and is_possible_match(lost_item, found_item)
            ):

                pair = (lost_item.id, found_item.id)

                if pair not in matched_pairs:

                    score = calculate_match_score(
                        lost_item,
                        found_item
                    )

                    if score >= 60:

                        possible_matches.append({
                            'lost_item': lost_item,
                            'found_item': found_item,
                            'score': score,
                            'explanations': get_match_explanations(
                                lost_item,
                                found_item
                            )
                        })

                    matched_pairs.add(pair)

    # Compare my Found Items with other students' Lost Items
    for found_item in my_found_items:

        for lost_item in lost_items:

            if (
                found_item.student != lost_item.student
                and is_possible_match(lost_item, found_item)
            ):

                pair = (lost_item.id, found_item.id)

                if pair not in matched_pairs:

                    score = calculate_match_score(
                        lost_item,
                        found_item
                    )

                    if score >= 50:

                        possible_matches.append({
                            'lost_item': lost_item,
                            'found_item': found_item,
                            'score': score,
                            'explanations': get_match_explanations(
                                lost_item,
                                found_item
                            )
                        })

                    matched_pairs.add(pair)

    # Sort matches by score
    possible_matches.sort(
        key=lambda match: match['score'],
        reverse=True
    )

    # My reported items
    my_items = Item.objects.filter(
        student=student
    ).order_by('-created_at')

    # My claims
    my_claims = Claim.objects.filter(
        student=student
    ).order_by('-created_at')

    # Dashboard statistics
    total_items = my_items.count()

    total_claims = my_claims.count()

    pending_claims = my_claims.filter(
        claim_status='Pending'
    ).count()

    approved_claims = my_claims.filter(
        claim_status='Approved'
    ).count()

    return render(request, 'dashboard.html', {
        'student': student,
        'lost_items': lost_items,
        'found_items': found_items,
        'my_items': my_items,
        'my_claims': my_claims,
        'possible_matches': possible_matches,
        'total_items': total_items,
        'total_claims': total_claims,
        'pending_claims': pending_claims,
        'approved_claims': approved_claims
    })




def calculate_image_similarity(lost_item, found_item):

    lost_hashes = get_item_image_hashes(lost_item)
    found_hashes = get_item_image_hashes(found_item)

    if not lost_hashes or not found_hashes:
        return None

    try:
        similarities = []

        # Compare every Lost image with every Found image
        for lost_hash in lost_hashes:

            for found_hash in found_hashes:

                difference = lost_hash - found_hash

                similarity = (1 - difference / 64) * 100

                similarity = max(0, min(100, similarity))

                similarities.append(similarity)

        # Best match for each Lost image
        lost_best_matches = []

        for lost_hash in lost_hashes:

            best_match = max(
                (1 - (lost_hash - found_hash) / 64) * 100
                for found_hash in found_hashes
            )

            lost_best_matches.append(best_match)

        # Best match for each Found image
        found_best_matches = []

        for found_hash in found_hashes:

            best_match = max(
                (1 - (lost_hash - found_hash) / 64) * 100
                for lost_hash in lost_hashes
            )

            found_best_matches.append(best_match)

        # Average both directions
        all_best_matches = (
            lost_best_matches + found_best_matches
        )

        final_similarity = (
            sum(all_best_matches) / len(all_best_matches)
        )

        return round(final_similarity, 2)

    except Exception as e:

        print("Image comparison error:", e)

        return None



def is_possible_match(lost_item, found_item):

    # 1. Category must match
    if lost_item.category.strip().lower() != found_item.category.strip().lower():
        return False

    # 2. Item names must have reasonable similarity
    name_similarity = SequenceMatcher(
        None,
        lost_item.item_name.lower(),
        found_item.item_name.lower()
    ).ratio()

    if name_similarity < 0.40:
        return False

    # 3. At least one additional detail must match
    color_match = (
        bool(lost_item.color and found_item.color)
        and lost_item.color.strip().lower() == found_item.color.strip().lower()
    )

    location_similarity = SequenceMatcher(
        None,
        lost_item.location.lower(),
        found_item.location.lower()
    ).ratio()

    lost_words = set(re.findall(r'\w+', lost_item.description.lower()))
    found_words = set(re.findall(r'\w+', found_item.description.lower()))

    description_similarity = 0

    if lost_words and found_words:
        description_similarity = (
            len(lost_words.intersection(found_words)) /
            len(lost_words.union(found_words))
        )

    if (
        color_match
        or location_similarity >= 0.25
        or description_similarity >= 0.10
    ):
        return True

    return False



def calculate_match_score(lost_item, found_item):

    score = 0

    # 1. Item name similarity (25 points)
    name_similarity = SequenceMatcher(
        None,
        lost_item.item_name.lower(),
        found_item.item_name.lower()
    ).ratio()

    score += name_similarity * 25

    # 2. Category similarity (20 points)
    if lost_item.category.lower() == found_item.category.lower():
        score += 20

    # 3. Color similarity (10 points)
    # 3. Color similarity (10 points)
    if lost_item.color and found_item.color:

        lost_color = lost_item.color.strip().lower()
        found_color = found_item.color.strip().lower()

        if lost_color == found_color:
            score += 10

        elif (
            lost_color in found_color
            or found_color in lost_color
        ):
            score += 5

    
    
# 4. Location similarity (10 points)

    lost_location = lost_item.location.strip().lower()
    found_location = found_item.location.strip().lower()

    if lost_location == found_location:
        score += 10

    elif (
        lost_location in found_location
        or found_location in lost_location
    ):
        score += 7

    else:
        location_similarity = SequenceMatcher(
            None,
            lost_location,
            found_location
        ).ratio()

        score += location_similarity * 10


    
# 5. Description similarity (15 points)

    stop_words = {
        'the', 'is', 'a', 'an', 'and', 'or',
        'i', 'my', 'have', 'has', 'with',
        'this', 'that', 'it', 'was', 'were',
        'of', 'to', 'in', 'on', 'for'
    }

    lost_words = set(re.findall(
        r'\w+',
        lost_item.description.lower()
    )) - stop_words

    found_words = set(re.findall(
        r'\w+',
        found_item.description.lower()
    )) - stop_words

    if lost_words and found_words:

        common_words = lost_words.intersection(found_words)

        description_similarity = (
            len(common_words) /
            len(lost_words.union(found_words))
        )

        score += description_similarity * 15


    # 6. Image similarity (20 points)
    image_similarity = calculate_image_similarity(
        lost_item,
        found_item
    )

    if image_similarity is not None:
        score += image_similarity * 0.20

    return round(score, 2)


def get_match_explanations(lost_item, found_item):

    explanations = []

    # 1. Item name comparison
    name_similarity = SequenceMatcher(
        None,
        lost_item.item_name.lower(),
        found_item.item_name.lower()
    ).ratio()

    if name_similarity == 1:
        name_status = "Matched"
    elif name_similarity >= 0.6:
        name_status = "Similar"
    else:
        name_status = "Different"

    explanations.append({
        'label': 'Item Name',
        'status': name_status
    })

    # 2. Category comparison
    if lost_item.category.strip().lower() == found_item.category.strip().lower():
        category_status = "Matched"
    else:
        category_status = "Different"

    explanations.append({
        'label': 'Category',
        'status': category_status
    })

    # 3. Color comparison
    if lost_item.color and found_item.color:
        lost_color = lost_item.color.strip().lower()
        found_color = found_item.color.strip().lower()

        if lost_color == found_color:
            color_status = "Matched"
        elif lost_color in found_color or found_color in lost_color:
            color_status = "Similar"
        else:
            color_status = "Different"
    else:
        color_status = "Not available"

    explanations.append({
        'label': 'Color',
        'status': color_status
    })

    # 4. Location comparison
    lost_location = lost_item.location.strip().lower()
    found_location = found_item.location.strip().lower()

    if lost_location == found_location:
        location_status = "Matched"
    elif SequenceMatcher(
        None, lost_location, found_location
    ).ratio() >= 0.6:
        location_status = "Similar"
    else:
        location_status = "Different"

    explanations.append({
        'label': 'Location',
        'status': location_status
    })

    # 5. Description comparison
    stop_words = {
        'the', 'is', 'a', 'an', 'and', 'or', 'i', 'my',
        'have', 'has', 'with', 'this', 'that', 'it',
        'was', 'were', 'of', 'to', 'in', 'on', 'for'
    }

    lost_words = set(re.findall(
        r'\w+', lost_item.description.lower()
    )) - stop_words

    found_words = set(re.findall(
        r'\w+', found_item.description.lower()
    )) - stop_words

    if lost_words and found_words:
        description_similarity = (
            len(lost_words.intersection(found_words)) /
            len(lost_words.union(found_words))
        )

        if description_similarity >= 0.2:
            description_status = "Similar"
        else:
            description_status = "Different"
    else:
        description_status = "Not available"

    explanations.append({
        'label': 'Description',
        'status': description_status
    })

    # 6. Image comparison
    image_similarity = calculate_image_similarity(
        lost_item, found_item
    )

    if image_similarity is None:
        image_status = "Not available"
    elif image_similarity >= 80:
        image_status = f"High similarity ({image_similarity}%)"
    elif image_similarity >= 60:
        image_status = f"Moderate similarity ({image_similarity}%)"
    else:
        image_status = f"Low similarity ({image_similarity}%)"

    explanations.append({
        'label': 'Images',
        'status': image_status
    })

    return explanations

#claim_items
@login_required(login_url='login')
def claim_item(request, item_id):

    student = Student.objects.get(
        roll_number=request.user.username
    )

    item = get_object_or_404(
    Item,
    id=item_id,
    item_type='Found',
    status='Active',
    verification_status='Verified'
    )

    if item.student == student:
        return redirect('dashboard')

    if Claim.objects.filter(
        student=student,
        item=item
    ).exists():

        messages.warning(
            request,
            'You have already submitted a claim for this item.'
        )

        return redirect('dashboard')

    if request.method == 'POST':

        form = ClaimForm(request.POST)

        if form.is_valid():

            claim = form.save(commit=False)
            claim.student = student
            claim.item = item
            claim.save()

            messages.success(
                request,
                'Your claim has been submitted successfully!'
            )

            return redirect('dashboard')

    else:
        form = ClaimForm()

    return render(request, 'claim_item.html', {
        'form': form,
        'item': item
    })
# edit_items

@login_required(login_url='login')
def edit_item(request, item_id):

    student = Student.objects.get(
        roll_number=request.user.username
    )

    item = get_object_or_404(
        Item,
        id=item_id,
        student=student
    )

    if item.item_type == 'Lost':
        form_class = LostItemForm
    else:
        form_class = FoundItemForm

    if request.method == 'POST':

        form = form_class(
            request.POST,
            request.FILES,
            instance=item
        )

        if form.is_valid():
            form.save()
            return redirect('dashboard')

    else:
        form = form_class(instance=item)

    return render(request, 'edit_item.html', {
        'form': form,
        'item': item
    })

    
@login_required(login_url='login')
def delete_item(request, item_id):

    student = Student.objects.get(
        roll_number=request.user.username
    )

    item = get_object_or_404(
        Item,
        id=item_id,
        student=student
    )

    if request.method == 'POST':
        item.delete()
        return redirect('dashboard')

    return render(request, 'delete_item.html', {
        'item': item
    })
    
def logout(request):
    auth_logout(request)
    return redirect('login')


# Admin Verification Dashboard


@staff_member_required(login_url='login')
def admin_verification(request):

    if request.method == 'POST':

        item_id = request.POST.get('item_id')
        action = request.POST.get('action')
        notes = request.POST.get('verification_notes', '')

        item = get_object_or_404(
            Item,
            id=item_id,
            verification_status='Pending'
        )

        if action == 'Verify':

            item.verification_status = 'Verified'
            item.verification_notes = notes
            item.verified_at = timezone.now()

            item.save()

            messages.success(
                request,
                'Item verified successfully!'
            )

        elif action == 'Reject':

            item.verification_status = 'Rejected'
            item.verification_notes = notes
            item.verified_at = None

            item.save()

            messages.warning(
                request,
                'Item rejected successfully!'
            )

        return redirect('admin_verification')

    pending_items = Item.objects.filter(
        verification_status='Pending'
    ).order_by('-created_at')

    return render(request, 'admin_verification.html', {
        'pending_items': pending_items
    })
    
    

# Admin Claim Management

@staff_member_required(login_url='login')
def admin_claims(request):

    if request.method == 'POST':

        claim_id = request.POST.get('claim_id')
        action = request.POST.get('action')

        claim = get_object_or_404(
            Claim,
            id=claim_id,
            claim_status='Pending'
        )

        if action == 'Approve':

            claim.claim_status = 'Approved'
            claim.save()

            # Update the Found item's status
            item = claim.item
            item.status = 'Returned'
            item.save()

            messages.success(
                request,
                'Claim approved and item marked as Returned!'
            )

        elif action == 'Reject':

            claim.claim_status = 'Rejected'
            claim.save()

            messages.warning(
                request,
                'Claim rejected successfully!'
            )

        return redirect('admin_claims')

    pending_claims = Claim.objects.filter(
        claim_status='Pending'
    ).select_related(
        'student',
        'item'
    ).order_by('-created_at')

    return render(request, 'admin_claims.html', {
        'pending_claims': pending_claims
    })


def get_item_image_hashes(item):

    image_hashes = []

    # Get the old single image, if available
    image_files = []

    if item.image:
        image_files.append(item.image)

    # Get all newly uploaded images
    for item_image in item.images.all():
        if item_image.image:
            image_files.append(item_image.image)

    # Calculate pHash for every image
    for image_file in image_files:

        try:
            print("Processing image:", image_file.name)
            print("Storage:", image_file.storage)

            # Get the Cloudinary image URL
            image_url = image_file.url

            # Download image content
            response = requests.get(image_url, timeout=15)
            response.raise_for_status()

            # Read image from downloaded bytes
            with Image.open(BytesIO(response.content)) as img:
                img = img.convert("RGB")

                image_hash = imagehash.phash(img)
                image_hashes.append(image_hash)

            print("Image processed successfully!")

        except Exception as e:
            import traceback
            print("Image processing error:", repr(e))
            traceback.print_exc()

    return image_hashes





@login_required
def mark_item_resolved(request, item_id):

    if request.method == 'POST':

        student = get_object_or_404(
            Student,
            roll_number=request.user.username
        )

        item = get_object_or_404(
            Item,
            id=item_id,
            student=student
        )

        if item.status == 'Active':
            item.status = 'Resolved'
            item.save()

            messages.success(
                request,
                'Your item has been marked as resolved!'
            )

        else:
            messages.warning(
                request,
                'This item is not active.'
            )

    return redirect('dashboard')
