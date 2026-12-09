from fastapi import APIRouter

from mealmind_api.api.v1.routes import health
from mealmind_api.modules.assistant import router as assistant
from mealmind_api.modules.budget_planner import router as budget_planner
from mealmind_api.modules.canteen_demand import router as canteen_demand
from mealmind_api.modules.catalog import router as catalog
from mealmind_api.modules.crowd import router as crowd
from mealmind_api.modules.data_import import router as data_import
from mealmind_api.modules.engagement import router as engagement
from mealmind_api.modules.identity import admin_router as admin_users
from mealmind_api.modules.identity import router as auth
from mealmind_api.modules.institutions import router as institutions
from mealmind_api.modules.meal_combos import router as meal_combos
from mealmind_api.modules.meal_plans import router as meal_plans
from mealmind_api.modules.nutrition import router as nutrition
from mealmind_api.modules.organization import router as organization
from mealmind_api.modules.recommendations import router as recommendations
from mealmind_api.modules.recommendations.ml import router as ml_admin
from mealmind_api.modules.routing import router as routing
from mealmind_api.modules.survey import router as survey
from mealmind_api.modules.verification import router as verification

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(institutions.router)
api_router.include_router(auth.router)
api_router.include_router(organization.profile_router)
api_router.include_router(organization.reference_router)
api_router.include_router(verification.router)
api_router.include_router(verification.admin_router)
api_router.include_router(admin_users.router)
api_router.include_router(routing.router)
api_router.include_router(engagement.router)
api_router.include_router(engagement.moderation_router)
api_router.include_router(recommendations.router)
api_router.include_router(ml_admin.router)
api_router.include_router(catalog.public_router)
api_router.include_router(catalog.admin_router)
api_router.include_router(data_import.router)
api_router.include_router(canteen_demand.router)
api_router.include_router(meal_plans.router)
api_router.include_router(meal_combos.router)
api_router.include_router(nutrition.router)
api_router.include_router(nutrition.admin_router)
api_router.include_router(crowd.router)
api_router.include_router(budget_planner.router)
api_router.include_router(assistant.router)
api_router.include_router(survey.router)
api_router.include_router(survey.admin_router)
