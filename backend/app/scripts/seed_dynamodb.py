"""Seed the configured DynamoDB table with synthetic assignments and check-ins.

Run from backend/:
    .\\.venv\\Scripts\\python.exe -m app.scripts.seed_dynamodb
"""

from app.config import get_settings
from app.services.storage import DynamoDBStore


def main() -> None:
    settings = get_settings()
    print(
        f"Seeding DynamoDB table '{settings.dynamodb_table_name}' "
        f"in region '{settings.aws_region}' (profile={settings.aws_profile or 'default'})..."
    )
    store = DynamoDBStore(settings)
    assignments_count, checkins_count = store.seed_synthetic_data()
    print(
        f"Done! Wrote {assignments_count} assignments and {checkins_count} check-ins."
    )


if __name__ == "__main__":
    main()
