"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import resource
from app.routers import retired
from app.routers import sentiment_api

# retired 必须排在 resource 之前：/api/retired/* 是受控入口，
# 不能被 /api/{module} 动态路径抢先匹配。
ROUTERS = [retired, resource, sentiment_api]
