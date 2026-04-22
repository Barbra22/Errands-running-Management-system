# errands/mpesa.py
# M-Pesa Daraja API Integration

import requests
import base64
from datetime import datetime
from django.conf import settings

class MPesaClient:
    """
    M-Pesa Daraja API Client
    Handles STK Push (Lipa Na M-Pesa Online)
    """
    
    def __init__(self):
        # Get from settings
        self.consumer_key = getattr(settings, 'MPESA_CONSUMER_KEY', '')
        self.consumer_secret = getattr(settings, 'MPESA_CONSUMER_SECRET', '')
        self.business_short_code = getattr(settings, 'MPESA_SHORTCODE', '')
        self.passkey = getattr(settings, 'MPESA_PASSKEY', '')
        self.callback_url = getattr(settings, 'MPESA_CALLBACK_URL', '')
        self.b2c_initiator_name = getattr(settings, 'MPESA_B2C_INITIATOR_NAME', '')
        self.b2c_security_credential = getattr(settings, 'MPESA_B2C_SECURITY_CREDENTIAL', '')
        self.b2c_command_id = getattr(settings, 'MPESA_B2C_COMMAND_ID', 'BusinessPayment')
        self.b2c_result_url = getattr(settings, 'MPESA_B2C_RESULT_URL', '')
        self.b2c_timeout_url = getattr(settings, 'MPESA_B2C_TIMEOUT_URL', '')
        self.simulate_b2c_success = getattr(settings, 'MPESA_SIMULATE_B2C_SUCCESS', False)
        
        # API URLs
        self.sandbox_mode = getattr(settings, 'MPESA_SANDBOX', True)
        if self.sandbox_mode:
            self.base_url = 'https://sandbox.safaricom.co.ke'
        else:
            self.base_url = 'https://api.safaricom.co.ke'
    
    def get_access_token(self):
        """Get OAuth access token from M-Pesa"""
        api_url = f'{self.base_url}/oauth/v1/generate?grant_type=client_credentials'
        
        try:
            response = requests.get(
                api_url,
                auth=(self.consumer_key, self.consumer_secret)
            )
            response.raise_for_status()
            return response.json()['access_token']
        except Exception as e:
            print(f"Error getting access token: {e}")
            return None
    
    def generate_password(self):
        """Generate password for STK Push"""
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        data_to_encode = f"{self.business_short_code}{self.passkey}{timestamp}"
        encoded = base64.b64encode(data_to_encode.encode())
        return encoded.decode('utf-8'), timestamp
    
    def stk_push(self, phone_number, amount, account_reference, transaction_desc):
        """
        Initiate STK Push to customer's phone
        """
        access_token = self.get_access_token()
        if not access_token:
            return {'error': 'Could not get access token'}
        
        password, timestamp = self.generate_password()
        
        api_url = f'{self.base_url}/mpesa/stkpush/v1/processrequest'
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'BusinessShortCode': self.business_short_code,
            'Password': password,
            'Timestamp': timestamp,
            'TransactionType': 'CustomerPayBillOnline',
            'Amount': int(amount),
            'PartyA': phone_number,
            'PartyB': self.business_short_code,
            'PhoneNumber': phone_number,
            'CallBackURL': self.callback_url,
            'AccountReference': account_reference[:12],
            'TransactionDesc': transaction_desc[:13]
        }
        
        try:
            response = requests.post(api_url, json=payload, headers=headers)
            return response.json()
        except Exception as e:
            print(f"STK Push error: {e}")
            return {'error': str(e)}
    
    def query_stk_status(self, checkout_request_id):
        """Query the status of an STK Push transaction"""
        access_token = self.get_access_token()
        if not access_token:
            return {'error': 'Could not get access token'}
        
        password, timestamp = self.generate_password()
        
        api_url = f'{self.base_url}/mpesa/stkpushquery/v1/query'
        
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'BusinessShortCode': self.business_short_code,
            'Password': password,
            'Timestamp': timestamp,
            'CheckoutRequestID': checkout_request_id
        }
        
        try:
            response = requests.post(api_url, json=payload, headers=headers)
            return response.json()
        except Exception as e:
            print(f"Query error: {e}")
            return {'error': str(e)}

    def b2c_payment(self, phone_number, amount, remarks='Runner payout', occasion='Runner Withdrawal'):
        """
        Send B2C disbursement from platform shortcode to runner phone.
        """
        if self.sandbox_mode and self.simulate_b2c_success and (
            not self.b2c_initiator_name
            or not self.b2c_security_credential
            or not self.b2c_result_url
            or not self.b2c_timeout_url
        ):
            now = datetime.now().strftime('%Y%m%d%H%M%S')
            return {
                'ResponseCode': '0',
                'ResponseDescription': 'Simulated B2C success in sandbox mode',
                'ConversationID': f'SIM-B2C-{now}',
                'OriginatorConversationID': f'SIM-ORIG-{now}',
                'simulated': True
            }

        access_token = self.get_access_token()
        if not access_token:
            return {'error': 'Could not get access token'}

        required = [
            self.b2c_initiator_name,
            self.b2c_security_credential,
            self.b2c_result_url,
            self.b2c_timeout_url,
            self.business_short_code,
        ]
        if not all(required):
            return {'error': 'Missing B2C configuration in settings'}

        api_url = f'{self.base_url}/mpesa/b2c/v1/paymentrequest'
        headers = {
            'Authorization': f'Bearer {access_token}',
            'Content-Type': 'application/json'
        }
        payload = {
            'InitiatorName': self.b2c_initiator_name,
            'SecurityCredential': self.b2c_security_credential,
            'CommandID': self.b2c_command_id,
            'Amount': int(amount),
            'PartyA': self.business_short_code,
            'PartyB': phone_number,
            'Remarks': remarks[:100],
            'QueueTimeOutURL': self.b2c_timeout_url,
            'ResultURL': self.b2c_result_url,
            'Occasion': occasion[:100]
        }

        try:
            response = requests.post(api_url, json=payload, headers=headers)
            return response.json()
        except Exception as e:
            print(f"B2C payout error: {e}")
            return {'error': str(e)}
