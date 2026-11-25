
from django.contrib import admin
from .models import Student, Item, Claim
from django.db import transaction


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('id', 'student_name', 'email', 'roll_number')


@admin.register(Item)
class ItemAdmin(admin.ModelAdmin):
    list_display = ('id', 'item_name', 'item_type', 'category', 'status')


@admin.register(Claim)
class ClaimAdmin(admin.ModelAdmin):

    list_display = (
        'id',
        'student',
        'item',
        'contact_number',
        'claim_status',
        'created_at'
    )

    list_filter = ('claim_status',)

    search_fields = (
        'student__student_name',
        'item__item_name',
        'contact_number'
    )

    actions = ['approve_claims', 'reject_claims']

    @admin.action(description='Approve selected claims')
    def approve_claims(self, request, queryset):

        approved_count = 0
        skipped_count = 0

        for claim in queryset:

            # Only pending claims can be approved
            if claim.claim_status != 'Pending':
                skipped_count += 1
                continue

            # Check whether another claim is already approved
            already_approved = Claim.objects.filter(
                item=claim.item,
                claim_status='Approved'
            ).exists()

            if already_approved:
                skipped_count += 1
                continue

            # Approve the claim
            claim.claim_status = 'Approved'
            claim.save()

            # Update item status
            claim.item.status = 'Returned'
            claim.item.save()

            approved_count += 1

        self.message_user(
            request,
            f'{approved_count} claim(s) approved. '
            f'{skipped_count} claim(s) skipped.'
        )

    @admin.action(description='Reject selected claims')
    def reject_claims(self, request, queryset):

        for claim in queryset:
            if claim.claim_status == 'Pending':
                claim.claim_status = 'Rejected'
                claim.save()

        self.message_user(
            request,
            'Selected pending claims rejected successfully.'
        )

@admin.action(description='Approve selected claims')
def approve_claims(self, request, queryset):

    approved_count = 0
    skipped_count = 0

    for selected_claim in queryset:

        with transaction.atomic():

            # Lock the item while processing its claim
            item = Item.objects.select_for_update().get(
                id=selected_claim.item_id
            )

            # Get the latest claim information
            claim = Claim.objects.get(
                id=selected_claim.id
            )

            # Only pending claims can be approved
            if claim.claim_status != 'Pending':
                skipped_count += 1
                continue

            # Check whether another claim is already approved
            already_approved = Claim.objects.filter(
                item=item,
                claim_status='Approved'
            ).exists()

            if already_approved:
                skipped_count += 1
                continue

            # Approve the claim
            claim.claim_status = 'Approved'
            claim.save()

            # Update item status
            item.status = 'Returned'
            item.save()

            approved_count += 1

    self.message_user(
        request,
        f'{approved_count} claim(s) approved. '
        f'{skipped_count} claim(s) skipped.'
    )