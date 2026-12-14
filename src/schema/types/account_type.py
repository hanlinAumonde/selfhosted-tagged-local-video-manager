import strawberry

from src.features.accounts.models.user_model import Role, UserModel

@strawberry.type
class AuthUser:
    id: strawberry.ID
    username: str
    role: Role

    @classmethod
    def from_service(cls, user: UserModel) -> "AuthUser":
        """
        :param user: The user document the account service returned.
        :type user: UserModel
        :rtype: AuthUser
        """
        return cls(id=strawberry.ID(str(user.id)), username=user.username, role=user.role)
