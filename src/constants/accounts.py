#: Inputs of the account script (src/scripts/accounts.py), not application settings: the
#: web and worker processes never learn who the first admin is.

#: Who ensure-admin creates when neither --username nor ADMIN_USERNAME says.
DEFAULT_ADMIN_USERNAME = "AppAdmin"
ADMIN_USERNAME_ENV = "ADMIN_USERNAME"
#: Where ensure-admin reads the first admin's password unless --password-env names another variable.
ADMIN_PASSWORD_ENV = "ADMIN_PASSWORD"

#---------------------------------------------------------------------------------------------------

#: extensions.code of each way a request can fail to be authorised. The client keys on
#: these, not on messages: UNAUTHENTICATED sends it to the login page, the others to a toast.
UNAUTHENTICATED = "UNAUTHENTICATED"
FORBIDDEN = "FORBIDDEN"
AUTH_UNAVAILABLE = "AUTH_UNAVAILABLE"