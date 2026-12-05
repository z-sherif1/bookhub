# settings for running the tests without postgres
# usage: python manage.py test --settings=config.test_settings
from .settings import *  # noqa

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': ':memory:',
    }
}
