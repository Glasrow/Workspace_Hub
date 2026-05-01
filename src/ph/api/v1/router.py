from fastapi import APIRouter

from ph.api.v1.health import router as health_router
from ph.domain.routers.notes import router as notes_router
from ph.domain.routers.planner import router as planner_router
from ph.domain.routers.projects import router as projects_router
from ph.domain.routers.tags import router as tags_router
from ph.domain.routers.tasks import router as task_router
from ph.iam.router import router as auth_router

router_v1 = APIRouter()
router_v1.include_router(health_router, tags=["health"])
router_v1.include_router(auth_router)
router_v1.include_router(tags_router)
router_v1.include_router(projects_router)
router_v1.include_router(task_router)
router_v1.include_router(notes_router)
router_v1.include_router(planner_router)
