# Errands Running Management System

A comprehensive platform for managing errand services, connecting clients with service runners, and facilitating payments through M-Pesa integration.

## Features

- **Client Management**: Clients can post errands, track deliveries, and rate service runners
- **Runner Management**: Service runners can accept jobs, update status, and build reputation
- **Payment Integration**: Secure M-Pesa payment processing
- **Admin Dashboard**: Administrative oversight and audit logging
- **Real-time Messaging**: Communication between clients and runners
- **Rating System**: Quality assurance through user ratings
- **Audit Logging**: Track all administrative actions

## Tech Stack

### Backend
- **Django**: Web framework
- **Django REST Framework**: API development
- **Django CORS Headers**: Cross-origin resource sharing
- **SQLite**: Database (development)
- **Python 3.x**: Programming language

### Frontend
- **HTML5**: Markup
- **CSS3**: Styling
- **JavaScript**: Interactivity
- **Responsive Design**: Mobile-friendly interface

## Project Structure

```
errands_backend/
├── errands/                    # Main Django app
│   ├── models.py              # Database models
│   ├── views.py               # API views
│   ├── serializers.py         # DRF serializers
│   ├── urls.py                # URL routing
│   ├── mpesa.py               # M-Pesa integration
│   ├── middleware.py          # Custom middleware
│   ├── signals.py             # Django signals
│   ├── admin.py               # Admin configuration
│   └── migrations/            # Database migrations
├── errands_backend/           # Project settings
│   ├── settings.py            # Django settings
│   ├── urls.py                # Main URL config
│   └── wsgi.py                # WSGI configuration
├── Errands_frontend/          # Frontend files
│   ├── index.html             # Landing page
│   ├── admin-login.html       # Admin login
│   ├── admin-dashboard.html   # Admin interface
│   ├── client-dashboard.html  # Client interface
│   ├── runner-dashboard.html  # Runner interface
│   └── assets/                # Images and static files
├── scripts/                   # Test scripts
└── manage.py                  # Django management tool
```

## Installation

### Prerequisites
- Python 3.8+
- pip (Python package manager)

### Setup

1. **Clone the repository**
   ```bash
   git clone https://github.com/Barbra22/Errands-running-Management-system.git
   cd Errands-running-Management-system
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv ErrandsRunningEnv
   ```

3. **Activate the virtual environment**
   
   **On Windows:**
   ```bash
   ErrandsRunningEnv\Scripts\activate
   ```
   
   **On macOS/Linux:**
   ```bash
   source ErrandsRunningEnv/bin/activate
   ```

4. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

5. **Navigate to the backend directory**
   ```bash
   cd errands_backend
   ```

6. **Run migrations**
   ```bash
   python manage.py migrate
   ```

7. **Create a superuser (admin)**
   ```bash
   python manage.py create_admin_user
   ```
   Or use the Django command:
   ```bash
   python manage.py createsuperuser
   ```

8. **Start the development server**
   ```bash
   python manage.py runserver
   ```

The API will be available at `http://localhost:8000/`

## Usage

### Admin Dashboard
- Navigate to `http://localhost:8000/admin` to access the Django admin panel
- Use superuser credentials to log in
- Manage users, errands, payments, and view audit logs

### Frontend
- **Client**: Access `Errands_frontend/client-dashboard.html` to post errands
- **Runner**: Access `Errands_frontend/runner-dashboard.html` to find and accept jobs
- **Admin**: Access `Errands_frontend/admin-dashboard.html` for management

## API Endpoints

Key endpoints include:
- `GET/POST /api/errands/` - Errand management
- `GET/POST /api/payments/` - Payment processing
- `GET/POST /api/ratings/` - User ratings
- `GET/POST /api/messages/` - Messaging system

## Database Models

- **Errand**: Service request with pickup/dropoff locations
- **User**: Client/Runner accounts
- **Payment**: Transaction records
- **Rating**: Service quality ratings
- **ErrandMessage**: Communication between parties
- **AdminAuditLog**: Administrative action tracking

## M-Pesa Integration

Payment processing is handled through M-Pesa API integration in `errands/mpesa.py`. Ensure you have valid M-Pesa merchant credentials configured in settings.

## Environment Variables

Create a `.env` file in the project root with the following (if needed):
```
SECRET_KEY=your-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
MPESA_CONSUMER_KEY=your-key
MPESA_CONSUMER_SECRET=your-secret
```

## Testing

Run the test suite:
```bash
python manage.py test
```

Or run specific test files:
```bash
python manage.py test errands.tests
```

## Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/AmazingFeature`)
3. Commit your changes (`git commit -m 'Add AmazingFeature'`)
4. Push to the branch (`git push origin feature/AmazingFeature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the LICENSE file for details.

## Contact

For inquiries or support, please contact the development team or open an issue on GitHub.

---

**Happy errands running! 🚀**
