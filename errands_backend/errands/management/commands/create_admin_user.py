from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.models import User


class Command(BaseCommand):
    help = "Create or update an admin (is_staff/is_superuser) user"

    def add_arguments(self, parser):
        parser.add_argument("username", type=str, help="Admin username")
        parser.add_argument("--email", type=str, default="", help="Admin email")
        parser.add_argument("--password", type=str, required=True, help="Admin password")

    def handle(self, *args, **options):
        username = options["username"].strip()
        email = options["email"].strip()
        password = options["password"]

        if not username:
            raise CommandError("Username is required")
        if len(password) < 8:
            raise CommandError("Password must be at least 8 characters")

        user, created = User.objects.get_or_create(username=username, defaults={"email": email})
        user.email = email or user.email
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()

        action = "Created" if created else "Updated"
        self.stdout.write(self.style.SUCCESS(f"{action} admin user '{username}' successfully."))
