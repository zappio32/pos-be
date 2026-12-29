from pos_api.db.models import BUILT_IN_ROLES

OWNER_PERMISSIONS = frozenset(
    {
        "users.read",
        "users.manage",
        "roles.read",
        "audit.read",
        "company.read",
        "company.manage",
        "locations.read",
        "locations.manage",
        "products.read",
        "products.manage",
        "suppliers.read",
        "suppliers.manage",
        "purchases.read",
        "purchases.create",
        "purchases.update",
        "purchases.approve",
        "purchases.cancel",
        "sales.read",
        "sales.manage",
        "sales.approve",
        "sales.cancel",
        "accounting.read",
        "accounting.manage",
        "accounting.post",
        "accounting.cancel",
        "employees.read",
        "employees.manage",
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {code: frozenset() for code, _ in BUILT_IN_ROLES}
ROLE_PERMISSIONS.update(
    {
        "owner": OWNER_PERMISSIONS,
        "accountant": frozenset(
            {
                "accounting.read",
                "accounting.manage",
                "accounting.post",
            }
        ),
        "admin": frozenset(
            {
                "users.read",
                "users.manage",
                "roles.read",
                "products.read",
                "products.manage",
                "locations.read",
                "suppliers.read",
                "suppliers.manage",
                "purchases.read",
                "purchases.create",
                "purchases.update",
                "purchases.approve",
                "purchases.cancel",
                "sales.read",
                "sales.manage",
                "sales.approve",
                "sales.cancel",
                "accounting.read",
                "accounting.manage",
                "accounting.post",
                "accounting.cancel",
                "employees.read",
                "employees.manage",
            }
        ),
        "cashier": frozenset({"sales.read", "sales.manage"}),
        "store_manager": frozenset(
            {
                "products.read",
                "products.manage",
                "locations.read",
                "suppliers.read",
                "suppliers.manage",
                "purchases.read",
                "purchases.create",
                "purchases.update",
                "purchases.approve",
                "purchases.cancel",
                "sales.read",
                "sales.manage",
                "sales.approve",
                "sales.cancel",
                "accounting.read",
                "accounting.manage",
                "accounting.post",
            }
        ),
        "auditor": frozenset({"users.read", "audit.read", "accounting.read"}),
        "internal_auditor": frozenset({"users.read", "audit.read", "accounting.read"}),
        "sales_executive": frozenset({"sales.read", "sales.manage"}),
        "hr_manager": frozenset({"employees.read", "employees.manage"}),
        "hr_officer": frozenset({"employees.read", "employees.manage"}),
    }
)


def has_permission(role_code: str | None, permission: str) -> bool:
    return permission in ROLE_PERMISSIONS.get(role_code or "", frozenset())


def may_assign_role(actor_role: str | None, target_role: str) -> bool:
    if target_role not in {code for code, _ in BUILT_IN_ROLES}:
        return False
    if actor_role == "owner":
        return True
    return actor_role == "admin" and target_role != "owner"


def role_permissions(role_code: str) -> list[str]:
    return sorted(ROLE_PERMISSIONS.get(role_code, frozenset()))
