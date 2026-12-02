"""Domain modules (modular monolith).

Each future bounded context (e.g. auth, places, menus, reviews, moderation,
recommendations, admin) gets its own subpackage containing models, schemas,
services (pure, testable domain logic) and a thin router. None exist yet:
Phase 1 is foundation only.
"""
