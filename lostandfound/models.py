from django.db import models

# Create your models here.


class Student(models.Model):
    student_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    mobile_number = models.CharField(max_length=15)
    department = models.CharField(max_length=100)
    roll_number = models.CharField(max_length=20, unique=True)

    def __str__(self):
        return self.student_name
    

class Item(models.Model):

    ITEM_TYPES = [
        ('Lost', 'Lost'),
        ('Found', 'Found'),
    ]

    ITEM_STATUS = [
    ('Active', 'Active'),
    ('Returned', 'Returned'),
    ('Resolved', 'Resolved')
    ]

    VERIFICATION_STATUS = [
        ('Pending', 'Pending'),
        ('Verified', 'Verified'),
        ('Rejected', 'Rejected'),
    ]

    item_name = models.CharField(max_length=100)
    category = models.CharField(max_length=100)
    color = models.CharField(max_length=50, blank=True)
    description = models.TextField()
    location = models.CharField(max_length=200)
    item_date = models.DateField()

    image = models.ImageField(
        upload_to='item_images/',
        blank=True,
        null=True
    )

    item_type = models.CharField(
        max_length=10,
        choices=ITEM_TYPES
    )

    status = models.CharField(
        max_length=10,
        choices=ITEM_STATUS,
        default='Active'
    )

    verification_status = models.CharField(
        max_length=10,
        choices=VERIFICATION_STATUS,
        default='Pending'
    )

    verification_notes = models.TextField(blank=True)

    verified_at = models.DateTimeField(
        blank=True,
        null=True
    )

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='items'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.item_name
    

class MatchNotification(models.Model):

    lost_item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name='lost_match_notifications'
    )

    found_item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name='found_match_notifications'
    )

    match_score = models.FloatField()

    lost_owner_notified = models.BooleanField(default=False)

    found_owner_notified = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['lost_item', 'found_item'],
                name='unique_lost_found_notification'
            )
        ]

    def __str__(self):
        return (
            f"{self.lost_item.item_name} - "
            f"{self.found_item.item_name}"
        )


class ItemImage(models.Model):
    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name='images'
    )

    image = models.ImageField(
        upload_to='item_images/'
    )

    uploaded_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Image for {self.item.item_name}"


    
    
class Claim(models.Model):

    CLAIM_STATUS = [
        ('Pending', 'Pending'),
        ('Approved', 'Approved'),
        ('Rejected', 'Rejected'),
    ]

    student = models.ForeignKey(
        Student,
        on_delete=models.CASCADE,
        related_name='claims'
    )

    item = models.ForeignKey(
        Item,
        on_delete=models.CASCADE,
        related_name='claims'
    )

    claim_description = models.TextField()
    contact_number = models.CharField(max_length=15)

    claim_status = models.CharField(
        max_length=10,
        choices=CLAIM_STATUS,
        default='Pending'
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.student} - {self.item}"
    
    

class PendingStudentRegistration(models.Model):

    student_name = models.CharField(max_length=100)
    email = models.EmailField(unique=True)
    mobile_number = models.CharField(max_length=15)
    department = models.CharField(max_length=100)
    roll_number = models.CharField(max_length=20, unique=True)

    # Store the hashed password, never the original password
    password_hash = models.CharField(max_length=128)

    # Store the hashed verification token
    token_hash = models.CharField(max_length=64, unique=True)

    expires_at = models.DateTimeField()

    resend_count = models.PositiveIntegerField(default=0)

    last_sent_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.email

