import os
import sys
import django
import json
from pathlib import Path

# Ensure project root is on sys.path so package imports work when running this script
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'errands_backend.settings')
django.setup()

from rest_framework.test import APIClient
from django.contrib.auth.models import User

u = User.objects.filter(profile__is_runner=True).first()
print('RUNNER:', repr(u))
if not u:
    print('No runner user found. Exiting.')
else:
    c = APIClient()
    c.force_authenticate(user=u)
    # Specify a host that is allowed by default to avoid DisallowedHost
    r = c.get('/api/errands/my-errands/', HTTP_HOST='127.0.0.1')
    print('STATUS', r.status_code)
    try:
        print(json.dumps(r.json(), indent=2))
    except Exception as e:
        print('Could not parse JSON:', e)
        print('RAW:', r.content)
    # Also list errands assigned to this runner directly from DB for debugging
    from errands.models import Errand
    runner_errands = Errand.objects.filter(runner__profile__user=u)
    print('ERRANDS ASSIGNED TO RUNNER (DB):', runner_errands.count())
    for e in runner_errands:
        print('-', e.id, e.title, e.status, getattr(e.runner.profile.user, 'username', None))

        # Try to accept a pending errand via the accept endpoint to reproduce the flow
        pending = Errand.objects.filter(status='pending', runner__isnull=True).first()
        if not pending:
            # create a pending errand using any client
            from django.contrib.auth.models import User as AuthUser
            client_user = AuthUser.objects.filter(profile__is_client=True).first()
            if client_user:
                from errands.models import Client
                client = Client.objects.get(profile=client_user.profile)
                pending = Errand.objects.create(client=client, title='Test accept', description='Auto-created', offered_amount=100)
                print('Created test pending errand:', pending.id)
            else:
                print('No client available to create a test errand. Skipping accept test.')
                pending = None

        if pending:
            print('Attempting to accept errand id', pending.id)
            accept_resp = c.post(f'/api/errands/accept/{pending.id}/', HTTP_HOST='127.0.0.1')
            try:
                print('ACCEPT STATUS', accept_resp.status_code)
                print(json.dumps(accept_resp.json(), indent=2))
            except Exception:
                print('ACCEPT RAW:', accept_resp.content)

            # Check DB after attempt
            pending.refresh_from_db()
            print('After accept - runner:', pending.runner, 'status:', pending.status)
