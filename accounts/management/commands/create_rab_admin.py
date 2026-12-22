"""Create a RAB administrator account through a secure administrative command.

Public registration cannot create RAB administrators. Run this command on
the server instead:

    python manage.py create_rab_admin --username rabadmin --email rab@example.org
"""
import getpass

from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User, UserProfile


class Command(BaseCommand):
    help = "Create a RAB administrator account (staff access)."

    def add_arguments(self, parser):
        parser.add_argument("--username", required=True)
        parser.add_argument("--email", required=True)
        parser.add_argument("--full-name", default="")
        parser.add_argument("--password", default=None, help="Do not use on shared machines; omit to be prompted.")

    @transaction.atomic
    def handle(self, *args, **options):
        username = options["username"].strip()
        email = options["email"].strip().lower()
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError(f"Username {username} already exists.")
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError(f"Email {email} already exists.")

        password = options["password"]
        if not password:
            password = getpass.getpass("Password: ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                raise CommandError("Passwords do not match.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages))

        user = User.objects.create_user(
            username=username,
            email=email,
            password=password,
            role=User.Role.RAB_ADMIN,
            is_staff=True,  # staff can use the Django admin for user management
            first_name=options["full_name"],
        )
        profile = UserProfile.objects.get(user=user)
        profile.full_name = options["full_name"] or username
        profile.save()
        self.stdout.write(self.style.SUCCESS(f"RAB administrator '{username}' created."))
