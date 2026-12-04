def check_password(pw, username=None):
    """Return a list of problems with the password; an empty list means it is valid.

    Rules:
    - at least 12 characters and at most 128
    - must contain at least one digit
    - must not contain the username (case-insensitive)
    """
    problems = []
    if len(pw) < 12:
        problems.append("too short")
    if len(pw) > 128:
        problems.append("too long")
    if not any(c.isdigit() for c in pw):
        problems.append("needs a digit")
    if username and username.lower() in pw.lower():
        problems.append("contains username")
    return problems
