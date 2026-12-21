from erp.presentation.api.dependencies import get_reporting_repository
from datetime import date

repository = get_reporting_repository()
december = repository.get_customer_purchase_history(
        customer_name="آریا گستر",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 31),
        branch="تهران",
    )
