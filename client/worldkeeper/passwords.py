"""Local password hashing using Werkzeug's scrypt implementation."""
import secrets
from werkzeug.security import generate_password_hash,check_password_hash
from .common import require
METHOD='scrypt:131072:8:1'
DUMMY=generate_password_hash(secrets.token_urlsafe(32),method=METHOD)
def create(value,confirmation):
 require(isinstance(value,str) and 15<=len(value)<=128,'Use a password or passphrase of 15–128 characters.')
 require(value==confirmation,'The passwords do not match.')
 return generate_password_hash(value,method=METHOD)
def verify(stored,value):
 if not isinstance(value,str) or not 1<=len(value)<=128:return False
 try:return check_password_hash(stored or DUMMY,value) and bool(stored)
 except (ValueError,TypeError):return False
