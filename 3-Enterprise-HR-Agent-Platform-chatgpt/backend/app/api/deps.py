from fastapi import Header
from app.core.security import Principal, Role

def get_principal(x_user_id: str = Header(default="demo-hr"), x_tenant_id: str = Header(default="demo"),
                  x_roles: str = Header(default="hr,manager")) -> Principal:
    # Demo identity headers only. Replace with verified OIDC/JWT claims in production.
    roles=frozenset(Role(r.strip()) for r in x_roles.split(",") if r.strip() in Role._value2member_map_)
    return Principal(user_id=x_user_id,tenant_id=x_tenant_id,roles=roles)
