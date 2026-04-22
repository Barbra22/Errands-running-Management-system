from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import os
os.environ.setdefault('DJANGO_SETTINGS_MODULE','errands_backend.settings')
import django
django.setup()
from django.contrib.auth.models import User as AuthUser
from errands.models import Errand, Client
from rest_framework.test import APIClient
import json

runner = AuthUser.objects.filter(profile__is_runner=True).first()
client_user = AuthUser.objects.filter(profile__is_client=True).first()
print('runner',runner)
print('client_user',client_user)
if not client_user:
    print('no client user')
else:
    client=Client.objects.get(profile=client_user.profile)
    e=Errand.objects.create(client=client,title='Auto test',description='desc',offered_amount=50)
    print('created errand',e.id)
    c=APIClient(); c.force_authenticate(user=runner)
    resp=c.post(f'/api/errands/accept/{e.id}/', HTTP_HOST='127.0.0.1')
    print('accept status',resp.status_code)
    try:
        print(json.dumps(resp.json(),indent=2))
    except Exception as ex:
        print('raw',resp.content)
    e.refresh_from_db()
    print('after',e.id,e.status,e.runner)
