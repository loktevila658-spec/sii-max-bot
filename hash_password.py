"""Run locally: python hash_password.py. Never commit the password itself."""
from getpass import getpass
from werkzeug.security import generate_password_hash
password=getpass('Пароль преподавателя (не отображается): ')
if len(password)<12:raise SystemExit('Используйте пароль длиной от 12 символов.')
print(generate_password_hash(password,method='scrypt'))
