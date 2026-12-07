"""Dashboard KPI route: tenant aggregates for the overview page (B11)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.application.use_cases.dashboard_kpis import DashboardKpis, GetDashboardKpis
from backend.domain.entities import User
from backend.interfaces.deps import get_current_user, get_dashboard_kpis
from backend.interfaces.schemas.dashboard import DashboardKpisResponse

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/kpis", response_model=DashboardKpisResponse)
async def dashboard_kpis(
    current_user: Annotated[User, Depends(get_current_user)],
    kpis: Annotated[GetDashboardKpis, Depends(get_dashboard_kpis)],
) -> DashboardKpis:
    return await kpis.execute(tenant_id=current_user.tenant_id.value)
