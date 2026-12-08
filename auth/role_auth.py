from functools import wraps
from flask import session, jsonify
from database.db_connection import get_db


def require_role(*allowed_roles):
    """Decorator enforcing session authentication and database-backed RBAC."""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            user_email = session.get("user_email")
            if not user_email:
                return jsonify({"error": "Authentication required"}), 401
            conn = get_db()
            row = conn.execute("SELECT role FROM users WHERE email = ?", (user_email,)).fetchone()
            conn.close()
            if not row or row["role"] not in allowed_roles:
                return jsonify({"error": "Insufficient role permissions"}), 403
            return f(*args, **kwargs)
        return wrapped
    return decorator
