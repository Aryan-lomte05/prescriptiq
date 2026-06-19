import sys
sys.path.append('.')
from lib.resolver import resolve_brand, form_mismatch_penalty

print("resolve 'hhzole':")
print(resolve_brand("hhzole"))

print("\nresolve 'hhzole dusting powder':")
print(resolve_brand("hhzole dusting powder"))

print("\nresolve 'hitrazole 100mg':")
print(resolve_brand("hitrazole 100mg"))
