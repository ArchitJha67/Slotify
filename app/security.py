import asyncio

from argon2 import PasswordHasher
from pydantic import SecretStr

hasher=PasswordHasher()

async def hash_password(password: SecretStr)->str:
    return await asyncio.to_thread(
        hasher.hash,  # calling hasher.hash() in async could bloc the event loop are current approach creates a worker thread 
        password.get_secret_value()  # that keeps the loop running
    )
        
