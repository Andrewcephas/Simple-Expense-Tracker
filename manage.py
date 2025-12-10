#!/usr/bin/env python
"""Django's command-line utility for administrative tasks."""
import os
import sys


def main():
    """Run administrative tasks."""
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "expense_tracker.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django. Are you sure it's installed and "
            "available on your PYTHONPATH environment variable? Did you "
            "forget to activate a virtual environment?"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()

# paste inside `python manage.py shell`
from django.contrib.auth import get_user_model
from tracker.models import Category, Expense
User = get_user_model()

u = User.objects.get(username='testuser')   # use your username
c = Category.objects.get(name='Food')       # existing category

Expense.objects.create(amount=150, date='2025-12-02', notes='groceries', category=c, user=u)
Expense.objects.create(amount=40, date='2025-12-08', notes='dinner', category=c, user=u)
print('created')
