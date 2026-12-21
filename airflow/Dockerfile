FROM apache/airflow:3.4.1-python3.13

USER airflow

RUN pip install --no-cache-dir \
    --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-${AIRFLOW_VERSION}/constraints-3.13.txt" \
    "apache-airflow==${AIRFLOW_VERSION}" \
    "psycopg[binary]" \
    "SQLAlchemy>=2.0,<2.2" \
    "pydantic-settings"
