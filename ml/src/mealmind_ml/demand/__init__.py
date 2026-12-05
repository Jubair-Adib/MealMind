"""Next-day demand forecasting for food-service items (canteen demand prediction).

``forecasting`` holds the pure, database-free pipeline: leakage-safe features, quantile
gradient-boosting models, the newsvendor preparation rule, chronological evaluation against
simple baselines, and the method selection used when history is short. The API module
``mealmind_api.modules.canteen_demand`` loads data from PostgreSQL and calls it.
"""
