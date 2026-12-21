from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from erp.domain.identity.errors import (
    AccountInactive,
    InvalidCredentials,
    InvalidSession,
    PermissionDenied,
)
from erp.domain.invoicing.errors import (
    CustomerNotFound,
    DiscountExceedsLimit,
    InvalidDiscount,
    InvalidDueDate,
    InvalidQuantity,
    ServiceInactive,
    ServiceNotFound,
)
from erp.infrastructure.db.connection import check_connection
from erp.presentation.api.routers import auth, invoices, knowledge, overview

_ERROR_RESPONSES: list[tuple[type[Exception], int, str]] = [
    (InvalidCredentials, 401, "نام کاربری یا گذرواژه نادرست است."),
    (AccountInactive, 403, "حساب کاربری غیرفعال است."),
    (InvalidSession, 401, "نشست شما معتبر نیست یا منقضی شده است."),
    (PermissionDenied, 403, "شما مجوز انجام این عملیات را ندارید."),
    (CustomerNotFound, 404, "مشتری در شعبه شما یافت نشد."),
    (ServiceNotFound, 404, "خدمت یافت نشد."),
    (ServiceInactive, 422, "خدمت انتخاب‌شده فعال نیست."),
    (InvalidQuantity, 422, "تعداد باید عدد صحیح مثبت باشد."),
    (InvalidDiscount, 422, "درصد تخفیف باید بین صفر تا صد باشد."),
    (InvalidDueDate, 422, "تاریخ سررسید نمی‌تواند قبل از تاریخ صدور باشد."),
]


def _error_handler(status_code: int, message: str):
    async def handler(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": message})

    return handler


def create_app() -> FastAPI:
    app = FastAPI(title="ERP Assistant API", version="0.2.0")

    for error_type, status_code, message in _ERROR_RESPONSES:
        app.add_exception_handler(error_type, _error_handler(status_code, message))

    @app.exception_handler(DiscountExceedsLimit)
    async def discount_exceeds_limit_handler(
        request: Request, exc: DiscountExceedsLimit
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": (
                    f"حداکثر تخفیف مجاز برای این مشتری "
                    f"{exc.max_pct} درصد است."
                )
            },
        )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    @app.get("/health", response_model=None, tags=["system"])
    def health() -> JSONResponse | dict[str, str]:
        try:
            check_connection()
        except Exception:
            return JSONResponse(
                status_code=503,
                content={"status": "error", "database": "unavailable"},
            )
        return {"status": "ok", "database": "ok"}

    app.include_router(auth.router)
    app.include_router(overview.router)
    app.include_router(invoices.router)
    app.include_router(knowledge.router)
    return app


app = create_app()
