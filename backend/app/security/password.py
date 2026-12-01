"""Password hashing and verification utilities."""

from passlib.context import CryptContext

# Create password hashing context using bcrypt algorithm
# Bcrypt is a secure, widely-tested password hashing algorithm
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    """Hash a plain-text password securely.
    
    Args:
        password: Plain-text password to hash
        
    Returns:
        Hashed password string
        
    Note:
        - The original password is never stored or returned
        - Each hash includes a random salt for security
        - The same password will produce different hashes each time
    """
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain password against a stored hash.
    
    Args:
        plain_password: Plain-text password to check
        hashed_password: Stored password hash from database
        
    Returns:
        True if password matches the hash, False otherwise
        
    Note:
        - Always returns False if passwords don't match
        - Safe against timing attacks
    """
    return pwd_context.verify(plain_password, hashed_password)